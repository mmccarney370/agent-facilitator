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
from dataclasses import dataclass, field

from facilitator.verify.evidence import Files, RequirementCheck, _run
from facilitator.workspace.sandbox import Sandbox

SEEDS = 300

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

# For every trial and seed: [result or null, the calls made, the lines passed from and to].
_TRIAL_RUNNER = r'''
import json, os, select, signal, sys, time
job = json.load(sys.stdin)
HOME = "/workspace/"

def child(source, seed, pipe):
    os.setsid()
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
        sys.settrace(trace)
        try:
            found = scope["show"](scope["trial"](rng))
        finally:
            sys.settrace(None)
    except BaseException as error:
        found = "raises " + scope["kind"](error) if scope["ours"](error) else None
    if found is not None and len(found) > 4000:
        import hashlib
        found = found[:4000] + " and more " + hashlib.sha256(found.encode()).hexdigest()
    with os.fdopen(pipe, "w") as out:
        json.dump([found, calls, sorted(arcs)], out)

def once(source, seed):
    """Its answer, or None if it stopped early, or False if it ran out of time."""
    get, put = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(get)
            child(source, seed, put)
        finally:
            os._exit(0)
    os.close(put)
    data, end, late = b"", time.monotonic() + job["seconds"], False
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
        return False
    try:
        return json.loads(data)
    except ValueError:
        return None

rows, arcs = [], set()
for source in job["trials"]:
    row, late = [], 0
    for seed in range(job["seeds"]):
        found = once(source, seed) if late < 5 else False
        late += found is False
        if found:
            arcs.update(map(tuple, found[2]))
        row.append(found[:2] if found else [None, []])
    rows.append(row)
print(job["secret"] + json.dumps([rows, sorted(arcs)]))
'''


@dataclass(frozen=True)
class Runs:
    """What one version of the code gave, by trial and seed. None where that says nothing."""

    results: tuple[tuple[str | None, ...], ...]
    calls: tuple[tuple[tuple[str, ...], ...], ...] = ()
    arcs: frozenset[tuple[str, int, int]] = frozenset()


async def run_trials(
    files: Files,
    trials: Sequence[str],
    numbers: Sequence[float] = (),
    *,
    seeds: int = SEEDS,
    seconds: float = 2,  # For each case.
    limit: float = 300,
    base: Sandbox | None = None,
) -> Runs:
    """Run every trial twice. A result that differs between the two says nothing."""
    job: dict[str, object] = {"helpers": _HELPERS, "trials": list(trials)}
    job |= {"numbers": list(numbers)}
    job |= {"seeds": seeds, "seconds": seconds}
    both = []
    for _ in range(2):  # Each has another hash seed, so an order that rests on it shows up.
        secret = secrets.token_hex(16)
        argv = ["python3", "-I", "-c", _TRIAL_RUNNER]
        _, output = await _run(files, argv, json.dumps(job | {"secret": secret}), limit, base)
        _, ran, answer = output.rpartition(secret)
        if not ran:
            return Runs(tuple((None,) * seeds for _ in trials))
        both.append(json.loads(answer))
    (rows, arcs), (again, _) = both
    return Runs(
        tuple(
            tuple(a[0] if a[0] == b[0] else None for a, b in zip(one, two, strict=True))
            for one, two in zip(rows, again, strict=True)
        ),
        tuple(tuple(tuple(cell[1]) for cell in row) for row in rows),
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

    One whose body is on the same line cannot be told apart, and is left out.
    """
    taken = total = 0
    for name, text in files.items():
        if not name.endswith(".py"):
            continue
        for node in ast.walk(ast.parse(text)):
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


@dataclass(frozen=True)
class Case:
    """One made-up case on which the versions differ."""

    trial: int
    seed: int
    calls: tuple[str, ...]
    work: str
    others: str  # What the second solutions gave.


@dataclass(frozen=True)
class Opinion:
    """What the second solutions say about the work."""

    solutions: int  # That could be used.
    compared: int = 0  # Cases on which two of them agree and the work gave a result.
    cases: tuple[Case, ...] = ()  # Two agree and the work differs, the shortest first.
    any_one: tuple[Case, ...] = field(default=())  # At least one differs from the work.

    @property
    def state(self) -> str:
        if self.solutions < 2 or not self.compared:
            return "no second opinion"
        return "differs" if self.cases else "agrees"


def compare(work: Runs, solutions: Sequence[Runs]) -> Opinion:
    """Only a result that two second solutions share counts against the work."""
    compared = 0
    cases: list[Case] = []
    any_one: list[Case] = []
    for t, row in enumerate(work.results):
        for seed, mine in enumerate(row):
            if mine is None:
                continue
            given = [(run.results[t][seed], run.calls[t][seed]) for run in solutions]
            count = Counter(result for result, _ in given if result is not None)
            for result, votes in count.items():
                if result != mine:
                    calls = next(calls for found, calls in given if found == result)
                    case = Case(t, seed, calls, mine, result)
                    any_one.append(case)
                    if votes >= 2:
                        cases.append(case)
            compared += any(votes >= 2 for votes in count.values())

    def length(case: Case) -> tuple[int, int, int]:
        return len(" ".join(case.calls)), case.trial, case.seed

    return Opinion(
        len(solutions),
        compared,
        tuple(sorted(cases, key=length)),
        tuple(sorted(any_one, key=length)),
    )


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
