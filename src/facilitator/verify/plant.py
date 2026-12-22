"""Plants faults in copies of a project's own verified work, to see whether the verifier notices.

A project has too few wrong stops to prove how often the verifier calls wrong work done. A planted
fault is wrong work whose truth is known. Each is one small change from a fixed list, in lines that
the step itself wrote, picked at random. It counts only if plain code shows that it changes what
the work does:

- The project's own tests or the owner's example fail on it. Then the task clearly settles it.
- Or on some made-up case the work now gives another result, or no longer finishes. The cases must
  not be ones that the verifier uses itself, or only faults that it can reach would count.

Faults of the second kind got past the tests. The task may leave the changed result open, and code
cannot tell. So each counts as called done until the owner has settled it, whatever the verifier
said, and the owner is asked about all of them without seeing the verdict.

Small slips like these may be easier or harder to notice than what a coding agent gets wrong, so
they are never added to real stops.

Only copies in memory are changed. The project and the session never see them.
"""

from __future__ import annotations

import ast
import copy
import difflib
import random
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import PurePosixPath

from facilitator.core.labels import Record
from facilitator.verify.evidence import Files, RequirementCheck, run_requirement_checks
from facilitator.verify.step import Step
from facilitator.verify.trials import LONG, Case, Runs, numbers_in, run_trials, settled
from facilitator.verify.verdict import Ran, State, ending, settle
from facilitator.workspace.sandbox import Sandbox


@dataclass(frozen=True)
class Fault:
    kind: str
    file: str
    line: int
    was: str
    now: str
    code: str  # The whole file with the fault in it.

    def __str__(self) -> str:
        return f"{self.file}:{self.line}, {self.kind}: {self.was} became {self.now}"


@dataclass(frozen=True)
class Piece:
    """One step's verified work, and what is needed to judge a changed copy of it."""

    step: Step
    before: Files  # The files that the step started from.
    after: Files
    trials: tuple[str, ...]  # Scripts that make up cases. Not ones that the verifier uses.


@dataclass(frozen=True)
class Planted:
    step: Step
    fault: Fault
    shown: str  # What shows that the fault changes what the work does.
    verdict: State
    # The case as an example, for when the owner says that the new result is wrong. Empty if the
    # project's own tests or the owner's example noticed the fault: then there is nothing to ask.
    example: str = ""

    def record(self, id: str, verifier: str) -> Record:
        """For the project's list of judged stops, where it is counted apart from real ones."""
        settled = not self.example
        return Record(
            id=id, verifier=verifier, goal=self.step.goal,
            requirements=[item.text for item in self.step.requirements],
            files={self.fault.file: 1}, diff=str(self.fault), verdict=self.verdict,
            reasons=[], label="wrong" if settled else None, source="planted",
            noticed=settled, shown=self.shown, example=self.example,
            requirement_ids=[item.id for item in self.step.requirements],
        )  # fmt: skip


# Made-up cases from each trial.
CASES = 150
# Cases that ran out of time and are run again alone.
MAX_ALONE = 10

# Judges a changed copy the way the verifier judges real work.
Judge = Callable[[Piece, Files], Awaitable[State]]
# Whether the project's own tests pass on these files.
Suite = Callable[[Files], Awaitable[bool]]

_LIMITS: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
}  # fmt: skip
_OPPOSITES: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In,
    ast.Is: ast.IsNot, ast.IsNot: ast.Is,
}  # fmt: skip
_SUMS: dict[type[ast.operator], type[ast.operator]] = {
    ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Add, ast.FloorDiv: ast.Div,
    ast.Mod: ast.FloorDiv,
}  # fmt: skip


def _changes(node: ast.AST) -> Iterator[tuple[str, ast.AST]]:
    """Every fault that fits in this place: its kind, and what stands there instead."""
    if isinstance(node, ast.Compare):
        for kind, table in (("limit off by one", _LIMITS), ("opposite condition", _OPPOSITES)):
            for at, op in enumerate(node.ops):
                if other := table.get(type(op)):
                    new = copy.deepcopy(node)
                    new.ops[at] = other()
                    yield kind, new
    elif isinstance(node, ast.BoolOp):
        new_bool = copy.deepcopy(node)
        new_bool.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        yield "and for or", new_bool
    elif isinstance(node, ast.BinOp | ast.AugAssign):
        if other_op := _SUMS.get(type(node.op)):
            new_sum = copy.deepcopy(node)
            new_sum.op = other_op()
            yield "wrong operation", new_sum
    elif isinstance(node, ast.Constant) and type(node.value) is int:
        for step in (-1, 1):
            yield "wrong number", ast.Constant(node.value + step)
    elif isinstance(node, ast.If) and not node.orelse:
        if all(isinstance(line, ast.Raise | ast.Return | ast.Continue) for line in node.body):
            yield "missing check", ast.Pass()
    elif isinstance(node, ast.Call) and node.args:
        if isinstance(node.func, ast.Name) and node.func.id == "sorted":
            yield "missing sort", ast.Call(ast.Name("list"), [node.args[0]], [])
    elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
        yield "missing action", ast.Pass()


def _written(before: str, after: str) -> set[int]:
    """The lines of `after` that the step added or changed."""
    match = difflib.SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False)
    return {
        line + 1
        for tag, _, _, start, end in match.get_opcodes()
        if tag != "equal"
        for line in range(start, end)
    }


def _put(text: str, old: ast.expr | ast.stmt, new: str) -> str | None:
    """The text with something else in one place, or None if that is not valid Python."""
    lines = text.encode().splitlines(keepends=True)
    first, last = old.lineno - 1, (old.end_lineno or old.lineno) - 1
    head = b"".join(lines[:first]) + lines[first][: old.col_offset]
    tail = lines[last][old.end_col_offset :] + b"".join(lines[last + 1 :])
    code = (head + new.encode() + tail).decode()
    try:
        ast.parse(code)
    except SyntaxError:
        return None
    return code


def _short(code: str) -> str:
    return code.splitlines()[0][:100]


def _is_test(name: str) -> bool:
    path = PurePosixPath(name)
    return path.name.startswith("test_") or path.stem.endswith("_test") or "tests" in path.parts


def faults(before: Files, after: Files) -> list[Fault]:
    """Every fault from the list that fits in the lines that the step wrote."""
    found = []
    for name, text in sorted(after.items()):
        if not name.endswith(".py") or _is_test(name) or text == before.get(name):
            continue
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):  # Such as an example of a broken file.
            continue
        lines = _written(before.get(name, ""), text)
        for node in ast.walk(tree):
            if not isinstance(node, ast.expr | ast.stmt) or node.lineno not in lines:
                continue
            for kind, new in _changes(node):
                was, now = ast.unparse(node), ast.unparse(new)
                code = _put(text, node, f"({now})" if isinstance(new, ast.expr) else now)
                if code is not None:
                    found.append(Fault(kind, name, node.lineno, _short(was), _short(now), code))
    return found


def _pick(left: dict[str, list[tuple[int, Fault]]], rng: random.Random) -> tuple[int, Fault]:
    """First the kind and then the place, so that the most common kind does not crowd out others.

    Never the same one twice. That keeps the test by betting honest: when 1 in 20 of all faults
    are missed, it passes in at most 3% of tries.
    """
    kind = rng.choice(sorted(left))
    found = left[kind].pop(rng.randrange(len(left[kind])))
    if not left[kind]:
        del left[kind]
    return found


async def _shown(
    piece: Piece, files: Files, work: Runs, cases: int, long: float, base: Sandbox | None
) -> tuple[str, str]:
    """What shows that a fault changes the result, and that case as an example. Empty if nothing.

    A case that ran out of time is run again alone with a long limit, as the verifier does with real
    work, to tell slow from stuck. Unsteady ones do not count.
    """
    changed = await _run(piece, files, cases, base)
    numbers = _numbers(piece)
    late = []
    for t, (mine, other) in enumerate(zip(work.cells, changed.cells, strict=True)):
        for seed, (a, b) in enumerate(zip(mine, other, strict=True)):
            if a.how != "ok":
                continue
            case = Case(t, seed, a.calls, b.text, a.text)
            if b.how == "late":
                late.append(case)
            elif b.how in ("ok", "broke", "died") and a.text != b.text:
                return _told(piece, case, numbers)
    for case in late[:MAX_ALONE]:
        again = await run_trials(
            files, [piece.trials[case.trial]], numbers, seeds=[case.seed], seconds=long,
            calls=False, base=base,
        )  # fmt: skip
        found = again.cells[0][0]
        if found.how == "late":
            return _told(piece, replace(case, work=f"does not finish in {long:g} seconds"), numbers)
        if found.how in ("ok", "broke", "died") and found.text != case.others:
            return _told(piece, replace(case, work=found.text), numbers)
    return "", ""


def _told(piece: Piece, case: Case, numbers: Sequence[float]) -> tuple[str, str]:
    calls = "; ".join(case.calls) or "a made-up case"
    example = settled(case, piece.trials[case.trial], numbers, "", case.others)
    return f"{calls}\n     Before: {case.others}\n     Now: {case.work}", example.code


def with_stored_checks(ran: Sequence[Ran], codes: Mapping[str, str], base: Sandbox | None) -> Judge:
    """Judges with the very checks that the step passed. They were written without seeing the work,
    so they are what the verifier would have had for the changed copy too."""

    async def judge(piece: Piece, files: Files) -> State:
        checks = [RequirementCheck(one.requirement, codes[one.check]) for one in ran]
        results = await run_requirement_checks(files, checks, base=base)
        again = [
            one.model_copy(update={"after": ending(result)})
            for one, result in zip(ran, results, strict=True)
        ]
        return settle(piece.step, again)

    return judge


async def plant(
    pieces: Sequence[Piece],
    judges: Sequence[Judge],
    suite: Suite,
    count: int,
    rng: random.Random,
    *,
    cases: int = CASES,
    long: float = LONG,
    base: Sandbox | None = None,
) -> tuple[list[Planted], Counter[str]]:
    """Plant up to `count` faults that matter, each in a fresh copy, and judge every one.

    Also says how many were left out, and why. Fewer come back if the work has no more places. If
    the unchanged work of a piece does not pass, the piece is not verified, and that is an error.
    """
    work: list[Runs] = []
    left: dict[str, list[tuple[int, Fault]]] = defaultdict(list)
    for at, (piece, judge) in enumerate(zip(pieces, judges, strict=True)):
        if not await suite(piece.after) or await judge(piece, piece.after) != "done":
            raise ValueError(f"the unchanged work does not pass: {piece.step.goal}")
        work.append(await _run(piece, piece.after, cases, base))
        for fault in faults(piece.before, piece.after):
            left[fault.kind].append((at, fault))

    planted: list[Planted] = []
    out: Counter[str] = Counter()
    while left and len(planted) < count:
        at, fault = _pick(left, rng)
        piece = pieces[at]
        changed = {**piece.after, fault.file: fault.code}
        if not await suite(changed):
            # The project stops there, whatever the verifier says.
            planted.append(Planted(piece.step, fault, "the project's own tests fail", "not_done"))
            continue
        examples = [
            RequirementCheck(item.id, item.example)
            for item in piece.step.requirements
            if item.example
        ]
        results = await run_requirement_checks(changed, examples, base=base) if examples else []
        shown, example = "the owner's example fails", ""
        if all(result.outcome == "passed" for result in results):
            shown, example = await _shown(piece, changed, work[at], cases, long, base)
        if not shown:
            out["not shown to change anything"] += 1
            continue
        verdict = await judges[at](piece, changed)
        planted.append(Planted(piece.step, fault, shown, verdict, example))
    return planted, out


def _numbers(piece: Piece) -> list[float]:
    # From the unchanged work, so that both versions get the same cases.
    return numbers_in(piece.step.brief(), [piece.after[n] for n in piece.after if n[-3:] == ".py"])


async def _run(piece: Piece, files: Files, cases: int, base: Sandbox | None) -> Runs:
    return await run_trials(files, piece.trials, _numbers(piece), seeds=cases, base=base)
