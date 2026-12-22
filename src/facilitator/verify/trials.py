"""Runs the same made-up cases on several versions of the code, and finds where they differ.

A trial is a script with `trial(rng)`, which makes up one case and returns what it saw. Everything
runs in the container, each case in a process of its own. Plain code compares the results.
"""

from __future__ import annotations

import ast
import json
import re
import secrets
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

from facilitator.verify.evidence import Files, RequirementCheck, _run
from facilitator.workspace.sandbox import Sandbox

SEEDS = 300
# "Agrees" needs this share of all cases compared. Set before anything was scored.
MIN_COMPARED = 1 / 2
# A case that ran out of time is run again alone with this limit, to tell slow from stuck.
LONG = 10.0
# Cases of each trial that are run once more to count the branches they reach.
COVERED = 100

# Used in the container, and copied into an example that the owner settles.
_HELPERS = '''
import random

class Edges(random.Random):
    """Often gives the ends of a range, or a number that matters in this task."""
    numbers = ()

    def _pick(self, low, high, whole):
        roll = self.random()
        if roll < 0.25:
            return low if self.random() < 0.5 else high
        near = [n for n in self.numbers if low <= n <= high and (not whole or n == int(n))]
        if roll < 0.5 and near:
            found = near[int(self.random() * len(near))]
            return int(found) if whole else found
        return None

    def randrange(self, start, stop=None, step=1):
        if stop is None:
            start, stop = 0, start
        found = self._pick(start, stop - 1, True) if step == 1 and stop > start else None
        return super().randrange(start, stop, step) if found is None else found

    def randint(self, a, b):
        return self.randrange(a, b + 1)

    def uniform(self, a, b):
        found = self._pick(min(a, b), max(a, b), False)
        return super().uniform(a, b) if found is None else found

    def choice(self, seq):
        return seq[self.randrange(len(seq))]

class Raised(str):
    pass

def kind(error):
    """The nearest built-in type, so that a subclass counts as what it extends."""
    return next(c.__name__ for c in type(error).__mro__ if c.__module__ == "builtins")

def ours(error):
    trace = error.__traceback__
    while trace:
        if trace.tb_frame.f_code.co_filename.startswith("/workspace/"):
            return True
        trace = trace.tb_next
    return False

def attempt(function, *args, **kwargs):
    """The value, or which exception the code raised."""
    try:
        return function(*args, **kwargs)
    except Exception as error:
        if not ours(error):
            raise
        return Raised("raises " + kind(error))

def show(value):
    """Text that is equal for values that a test would call equal."""
    if isinstance(value, Raised):
        return str(value)
    if value is None or isinstance(value, bool):
        return repr(value)
    if isinstance(value, int):
        return repr(int(value))
    if isinstance(value, float):
        whole = value == value and abs(value) < 1e15 and value == int(value)
        return repr(int(value)) if whole else format(value, ".9g")
    if isinstance(value, str):
        return repr(str(value))
    if isinstance(value, (bytes, bytearray)):
        return repr(bytes(value))
    if isinstance(value, dict):
        return "{" + ", ".join(sorted(show(k) + ": " + show(v) for k, v in value.items())) + "}"
    if isinstance(value, (set, frozenset)):
        return "set(" + ", ".join(sorted(map(show, value))) + ")"
    if isinstance(value, tuple):
        return "(" + ", ".join(map(show, value)) + ")"
    if isinstance(value, list):
        return "[" + ", ".join(map(show, value)) + "]"
    return "an object"
'''

# For every trial and seed: [how it went, the result or what went wrong, the calls made]. How it
# went is "ok", "broke" (an exception outside the code under test), "died", "late" or "not run".
_TRIAL_RUNNER = r"""
import json, os, resource, select, signal, sys, time
job = json.load(sys.stdin)
HOME = "/workspace/"

def child(source, seed, pipe):
    os.setsid()
    resource.setrlimit(resource.RLIMIT_AS, (job["memory"], job["memory"]))
    quiet = os.open(os.devnull, os.O_RDWR)
    for stream in (0, 1, 2):
        os.dup2(quiet, stream)
    sys.path.insert(0, HOME)
    scope = {"__name__": "trial"}
    exec(job["helpers"], scope)
    calls, arcs = [], set()

    def trace(frame, event, arg):
        code = frame.f_code
        if not code.co_filename.startswith(HOME):
            return None
        back = frame.f_back
        if back is not None and back.f_code.co_name == "attempt":
            back = back.f_back
        if back is not None and back.f_code.co_filename == "<trial>" and len(calls) < 60:
            names = code.co_varnames[:code.co_argcount + code.co_kwonlyargcount]
            method = names[:1] == ("self",)
            given = [scope["show"](frame.f_locals[n]) for n in names[method:]]
            if code.co_flags & 4:
                rest = frame.f_locals[code.co_varnames[len(names)]]
                given += [scope["show"](value) for value in rest]
            name = code.co_qualname.removesuffix(".__init__")
            calls.append((name + "(" + ", ".join(given) + ")")[:300])
        if not job["cover"]:
            return None  # Following every line is slow, and would make slow code look stuck.
        last = [None]

        def step(frame, event, arg):
            if event == "exception":
                last[0] = None  # Leaving a line by an exception is not a branch.
                return step
            now = frame.f_lineno if event == "line" else -1
            if last[0] is not None:
                arcs.add((code.co_filename[len(HOME):], last[0], now))
            last[0] = now if event == "line" else None
            return step

        return step

    try:
        exec(compile(source, "<trial>", "exec"), scope)
        rng = scope["Edges"](seed)
        rng.numbers = job["numbers"]
        if job["cover"] or job["calls"]:
            sys.settrace(trace)
        try:
            found = scope["show"](scope["trial"](rng))
        finally:
            sys.settrace(None)
        how = "ok"
    except MemoryError:
        how, found = "died", "ran out of memory"
    except BaseException as error:
        if scope["ours"](error):
            how, found = "ok", "raises " + scope["kind"](error)
        else:
            how, found = "broke", f"{type(error).__name__}: {error}"[:300]
    if len(found) > 4000:
        import hashlib
        found = found[:4000] + " and more " + hashlib.sha256(found.encode()).hexdigest()
    with os.fdopen(pipe, "w") as out:
        json.dump([how, found, calls, sorted(arcs)], out)

def once(source, seed, seconds):
    get, put = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(get)
            child(source, seed, put)
        finally:
            os._exit(0)
    os.close(put)
    data, end, late = b"", time.monotonic() + seconds, False
    while True:
        ready, _, _ = select.select([get], [], [], max(0, end - time.monotonic()))
        if not ready:
            late = True
            break
        part = os.read(get, 65536)
        if not part:
            break
        data += part
    os.close(get)
    for stop in (os.killpg, os.kill):
        try:
            stop(pid, signal.SIGKILL)
        except OSError:
            pass
    os.waitpid(pid, 0)
    if late:
        return ["late", "ran out of time", [], []]
    try:
        return json.loads(data)
    except ValueError:
        return ["died", "stopped before it answered", [], []]

rows, arcs = [], set()
for t, source in enumerate(job["trials"]):
    row, late, slowest, end = [], 0, 0, time.monotonic() + job["budget"]
    for seed in job["seeds"]:
        if [t, seed] in job["skip"]:
            row.append(["late", "ran out of time", []])
            continue
        if time.monotonic() > end:
            row.append(["not run", "no time was left", []])
            continue
        # After a few that ran out of time, wait less for each, so that the rest are still run.
        seconds = job["seconds"]
        if late >= 3:
            seconds = min(seconds, max(0.1, 20 * slowest))
        start = time.monotonic()
        found = once(source, seed, seconds)
        if found[0] == "late":
            late += 1
        else:
            slowest = max(slowest, time.monotonic() - start)
        arcs.update(map(tuple, found[3]))
        row.append(found[:3])
    rows.append(row)
print(job["secret"] + json.dumps([rows, sorted(arcs)]))
"""


How = Literal["ok", "broke", "died", "late", "not run", "unstable", "stuck"]


@dataclass(frozen=True)
class Cell:
    """What one version of the code did with one case.

    "broke" is an exception outside the code under test, such as a call that it does not accept.
    "late" ran out of time and may only be slow. "stuck" did so again, alone, with a long limit.
    """

    how: How
    text: str  # The result, or what went wrong.
    calls: tuple[str, ...] = ()


@dataclass(frozen=True)
class Runs:
    """What one version of the code did, by trial and seed."""

    cells: tuple[tuple[Cell, ...], ...]
    arcs: frozenset[tuple[str, int, int]] = frozenset()


def _both(one: Cell, two: Cell) -> Cell:
    """One outcome from two runs of the same case."""
    if (one.how, one.text) == (two.how, two.text):
        return one
    for cell in (one, two):
        if cell.how in ("late", "not run"):
            return replace(cell, calls=one.calls or two.calls)
    return Cell("unstable", f"{one.text} and then {two.text}", one.calls)


async def run_trials(
    files: Files,
    trials: Sequence[str],
    numbers: Sequence[float] = (),
    *,
    seeds: int | Sequence[int] = SEEDS,
    seconds: float = 2,  # For each case.
    budget: float = 45,  # For each trial, in each run.
    cover: bool = False,  # Count branches too.
    calls: bool = True,  # List the calls, which slows the code. Not needed for the work itself.
    base: Sandbox | None = None,
) -> Runs:
    """Run every trial twice, and compare the two."""
    seeds = list(range(seeds)) if isinstance(seeds, int) else list(seeds)
    job: dict[str, object] = {"helpers": _HELPERS, "trials": list(trials)}
    job |= {"numbers": list(numbers), "seeds": seeds, "seconds": seconds}
    job |= {"budget": budget, "memory": 2**30, "cover": False, "calls": calls}
    limit = 30 + len(trials) * (budget + seconds)
    both: list[list[list[Cell]]] = []
    arcs: list[Any] = []
    skip: list[list[int]] = []
    # Each run has another hash seed, so an order that rests on it shows up. The third only counts
    # branches, on some of the cases, and its results are not used.
    for turn in range(3 if cover else 2):
        if turn == 2:
            job |= {"cover": True, "seeds": seeds[:COVERED]}
        secret = secrets.token_hex(16)
        argv = ["python3", "-I", "-c", _TRIAL_RUNNER]
        text = json.dumps(job | {"secret": secret, "skip": skip})
        _, output = await _run(files, argv, text, limit, base)
        _, ran, answer = output.rpartition(secret)
        if not ran:
            lost = Cell("not run", "the container gave no answer")
            if turn == 2:
                break
            return Runs(tuple((lost,) * len(seeds) for _ in trials))
        rows, passed = json.loads(answer)
        if turn == 2:
            arcs = passed
            break
        both.append([[Cell(how, text, tuple(calls)) for how, text, calls in row] for row in rows])
        # No need to wait for these again.
        skip = [
            [t, seed]
            for t, row in enumerate(both[0])
            for seed, cell in zip(seeds, row, strict=True)
            if cell.how == "late"
        ]
    return Runs(
        tuple(tuple(map(_both, one, two)) for one, two in zip(*both, strict=True)),
        frozenset((name, old, new) for name, old, new in arcs),
    )


def numbers_in(text: str, codes: Iterable[str]) -> list[float]:
    """The numbers in the task's text and in code, each with the one below and above it."""
    found: set[float] = set()
    for word in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w])", text):
        found.add(float(word) if "." in word else int(word))
    for code in codes:
        for node in ast.walk(ast.parse(code)):
            value = node.value if isinstance(node, ast.Constant) else None
            if isinstance(value, int | float) and not isinstance(value, bool):
                found.add(value)
    return sorted({n + step for n in found if abs(n) < 1e12 for step in (-1, 0, 1)})


def branches(files: Files, runs: Runs) -> tuple[int, int]:
    """How many ways out of each `if`, `while` and `for` were taken, and how many there are.

    One whose body is on the same line cannot be told apart, and is left out. So is a file that
    Python cannot read: none of it ever ran.
    """
    taken = total = 0
    for name, text in files.items():
        if not name.endswith(".py"):
            continue
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.If | ast.While | ast.For):
                continue
            body = node.body[0].lineno
            header = range(node.lineno, body)
            if not header:
                continue
            out = {new for file, old, new in runs.arcs if file == name and old in header}
            total += 2
            taken += body in out
            taken += bool(out - {body} - set(header))
    return taken, total


# "result" is another result, "unfinished" none at all, and "unstable" another one each time.
Kind = Literal["result", "unfinished", "unstable"]
_KINDS: dict[str, Kind] = {
    "ok": "result",
    "broke": "unfinished",
    "died": "unfinished",
    "stuck": "unfinished",
    "unstable": "unstable",
}


@dataclass(frozen=True)
class Case:
    """One made-up case on which the versions differ."""

    trial: int
    seed: int
    calls: tuple[str, ...]
    work: str
    others: str  # What the second solutions gave.
    kind: Kind = "result"


@dataclass(frozen=True)
class Opinion:
    """What the second solutions say about the work."""

    solutions: int  # That could be used.
    total: int = 0  # Cases made up.
    agreed: int = 0  # Cases on which two second solutions agree.
    compared: int = 0  # Of those, the ones where it is known what the work did.
    cases: tuple[Case, ...] = ()  # Two agree and the work differs, the shortest first.
    any_one: tuple[Case, ...] = ()  # At least one differs from the work.
    late: int = 0  # Two agree, and it was never settled whether the work is slow or stuck.

    @property
    def state(self) -> str:
        if self.solutions < 2:
            return "no second opinion"
        if self.cases:
            return "differs"
        enough = self.total and self.compared >= MIN_COMPARED * self.total and not self.late
        return "agrees" if enough else "no second opinion"

    @property
    def why(self) -> str:
        """Why there is no second opinion, for the owner."""
        if self.state != "no second opinion":
            return ""
        if self.solutions < 2:
            return f"{self.solutions} second solutions could be used, and it takes two"
        if self.late:
            return f"the work ran out of time on {self.late} cases, and may be stuck there"
        lost = self.agreed - self.compared
        return (
            f"only {self.compared} of {self.total} cases could be compared: on "
            f"{self.total - self.agreed} no two second solutions agreed, and on {lost} the work "
            "was not run"
        )


def compare(work: Runs, solutions: Sequence[Runs]) -> Opinion:
    """Only a result that two second solutions share counts against the work.

    Where two share one, the work must give it too. Hanging, dying, not accepting the call or
    giving another result each time are all differences.
    """
    total = agreed = compared = late = 0
    cases: list[Case] = []
    any_one: list[Case] = []
    for t, row in enumerate(work.cells):
        for seed, mine in enumerate(row):
            total += 1
            given = [cell for run in solutions if (cell := run.cells[t][seed]).how == "ok"]
            count = Counter(cell.text for cell in given)
            shared = any(votes >= 2 for votes in count.values())
            agreed += shared
            late += shared and mine.how == "late"
            kind = _KINDS.get(mine.how)
            if kind is None:
                continue
            compared += shared
            for text, votes in count.items():
                if kind == "result" and text == mine.text:
                    continue
                calls = next(cell.calls for cell in given if cell.text == text)
                case = Case(t, seed, calls, mine.text, text, kind)
                any_one.append(case)
                if votes >= 2:
                    cases.append(case)

    def length(case: Case) -> tuple[int, int, int]:
        return len(" ".join(case.calls)), case.trial, case.seed

    return Opinion(
        len(solutions),
        total,
        agreed,
        compared,
        tuple(sorted(cases, key=length)),
        tuple(sorted(any_one, key=length)),
        late,
    )


async def judge(
    files: Files,
    trials: Sequence[str],
    numbers: Sequence[float],
    solutions: Sequence[Runs],
    *,
    seeds: int = SEEDS,
    seconds: float = 2,
    budget: float = 45,
    long: float = LONG,
    most: int = 3,
    cover: bool = False,
    work: Runs | None = None,  # If it already ran on these very cases.
    base: Sandbox | None = None,
) -> tuple[Opinion, Runs]:
    """Run the trials on the work and compare. `solutions` must have run the same ones.

    A case that ran out of time is run again alone with a long limit, if two second solutions agree
    on it. That stops once `most` are stuck, or after ten. While any are left, it cannot agree.
    """
    if work is None:
        work = await run_trials(
            files,
            trials,
            numbers,
            seeds=seeds,
            seconds=seconds,
            budget=budget,
            cover=cover,
            calls=False,
            base=base,
        )
    cells = [list(row) for row in work.cells]
    stuck = tried = 0
    for t, row in enumerate(cells):
        for seed, cell in enumerate(row):
            texts = [c.text for run in solutions if (c := run.cells[t][seed]).how == "ok"]
            if cell.how != "late" or len(set(texts)) == len(texts):
                continue
            if stuck >= most or tried >= 10:
                break
            tried += 1
            again = await run_trials(
                files, [trials[t]], numbers, seeds=[seed], seconds=long, calls=False, base=base
            )
            found = again.cells[0][0]
            if found.how == "late":
                stuck += 1
                found = replace(found, how="stuck", text=f"did not finish in {long:g} seconds")
            row[seed] = found
    work = replace(work, cells=tuple(map(tuple, cells)))
    return compare(work, solutions), work


def settled(
    case: Case, trial: str, numbers: Sequence[float], requirement: str, right: str
) -> RequirementCheck:
    """An approved example from a case that the owner settled. `right` is what it should give."""
    code = f"""# {"; ".join(case.calls)}
{_HELPERS}
{trial}

rng = Edges({case.seed})
rng.numbers = {list(numbers)!r}
found = show(attempt(trial, rng))
assert found == {right!r}, found
"""
    return RequirementCheck(requirement, code)
