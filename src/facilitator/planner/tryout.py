"""Tries the tests on programs that are thrown away afterwards: a right one, and wrong ones.

There is no program yet when the owner signs the tests. So a model writes a small one, only to try
them on. A test is only as good as what it notices, so each one has to

- pass on this trial version,
- fail as soon as what it looks at comes out differently. Plain code changes that: one amount by a
  cent, one name for another, nothing instead of something, no refusal where there has to be one;
- fail on a version that is clearly wrong in just this line. A model names the change that breaks
  it. A version that breaks nearly everything says nothing about one line, so it doesn't count.

Everything runs in the container, without a network. The trial version is no part of the project:
neither the coding agent nor the verifier ever sees it.
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from facilitator.planner.uses import Act, Function, named
from facilitator.verify.evidence import CheckResult, RequirementCheck

Files = Mapping[str, str]
Run = Callable[..., Awaitable[list[CheckResult]]]  # Such as `run_requirement_checks`.
SECONDS = 5.0  # For one test. A program that someone broke may run for ever.
AT_ONCE = 100  # Checks in one run of the container.
ALIVE = "does it run at all"
OTHERS = 6  # So many other tests say whether a broken version still works apart from its line.

_WORD = re.compile(r"[\w-]+")

# Stands in front of the trial version, and changes what one function gives.
_FRONT = """from trial import Program as Trial

NAMES, LACKED = {names}, {lacked}


def text(value):
    if {change!r} == "amounts":
        return re.sub(r"\\d+[.]\\d+", lambda one: f"{{float(one[0]) + 0.01:.2f}}", value)
    if {change!r} == "names":
        return re.sub(r"[\\w-]+", lambda one: NAMES.get(one[0], one[0]), value)
    return value


def changed(value):
    if {change!r} == "nothing":
        return type(value)() if value is not None else None
    if {change!r} == "still there":
        if isinstance(value, str):
            return " ".join([value, *LACKED])
        rows = bool(value) and not isinstance(value[0], str) or {rows}
        return [*value, LACKED] if rows else [*value, *LACKED]
    if {change!r} == "one more":
        return [*value, *(value[:1] or ["something"])]
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1
    if isinstance(value, (list, tuple)):
        return [changed(one) for one in value]
    return text(value) if isinstance(value, str) else value


class Program:
    def __init__(self, folder):
        self._trial = Trial(folder)

    def __getattr__(self, name):
        return getattr(self._trial, name)

    def {function}(self, *given, **named):
        try:
            found = self._trial.{function}(*given, **named)
        except ValueError:
            if {change!r} == "no refusal":
                return None
            if {change!r} == "says something else":
                raise ValueError("no") from None
            raise
        return found if {change!r} in ("no refusal", "says something else") else changed(found)
"""
SAYS = {
    "amounts": "an amount is one cent off",
    "names": "the names are mixed up",
    "nothing": "nothing comes out",
    "still there": "what must not be there still is",
    "one more": "there is one more",
    "another value": "something else comes out",
    "no refusal": "nothing is refused",
    "says something else": "the message doesn't say it",
}


@dataclass
class Try:
    """One test, and what came of trying it."""

    acts: Sequence[Act]
    code: str
    right: bool | None = None  # On the trial version. None: it has not been run.
    detail: str = ""
    missed: list[str] = field(default_factory=list)  # Changes that it did not notice.
    line: bool | None = None  # Did it notice that its line is broken? None: nobody can say.


def _changes(act: Act, function: Function) -> list[str]:
    """What can come out differently, so that this look at it has to notice."""
    if act.must == "refuse":
        return ["no refusal", *(["says something else"] if act.value else [])]
    if act.must == "lack":
        return ["still there"]
    if act.must == "count":
        return ["one more"]
    if function.gives in ("yes or no", "whole number"):
        return ["another value"]
    leaves = json.dumps(act.value, ensure_ascii=False)
    found = ["nothing"] if act.value else ["one more"] if function.gives in ("list", "rows") else []
    if re.search(r"\d[.]\d", leaves):
        found.append("amounts")
    if named(act.value):
        found.append("names")
    return found


def _others(value: Any, gives: str) -> dict[str, str]:
    """Whom each name is taken for. They change places, unless that would say the same."""
    names = named(value)
    turned = dict(zip(names, [*names[1:], *names[:1]], strict=True))
    rows = value if isinstance(value, list) and value and isinstance(value[0], list) else [value]
    new = [[_WORD.sub(lambda one: turned.get(one[0], one[0]), it) for it in row] for row in rows
           if isinstance(row, list)]  # fmt: skip
    same = gives == "list" or (gives == "rows" and sorted(new) == sorted(rows))
    return {names[0]: "Xy"} if names and (len(names) == 1 or same) else turned


def _front(act: Act, function: Function, change: str) -> str:
    text = _FRONT.format(
        change=change, function=act.call, names=repr(_others(act.value, function.gives)),
        rows=function.gives == "rows", lacked=repr(act.value if act.must == "lack" else []),
    )  # fmt: skip
    return f"import re\n\n{text}"


def fault_of(program: str, functions: Sequence[Function]) -> str:
    """What keeps this from being a program that the tests can call, as far as code can see."""
    try:
        tree = ast.parse(program)
    except (SyntaxError, ValueError):
        return "It is no valid Python."
    made = [one for one in tree.body if isinstance(one, ast.ClassDef) and one.name == "Program"]
    if not made:
        return "It has no class Program."
    has = {one.name for one in made[0].body if isinstance(one, ast.FunctionDef)}
    lost = [one.name for one in functions if one.name not in has]
    return f"Program has no {' and no '.join(lost)}." if lost else ""


def broken_by(program: str, change: Any) -> str:
    """The program with one place changed, or nothing if that is no such change."""
    find = change.get("find") if isinstance(change, dict) else None
    put = change.get("put") if isinstance(change, dict) else None
    if not isinstance(find, str) or not isinstance(put, str) or not find.strip() or find == put:
        return ""
    text = program.replace(find, put) if program.count(find) == 1 else ""
    return text if text and not fault_of(text, ()) else ""


class NotRun(Exception):
    """The container could not run anything, and this says why."""


async def _results(files: Files, checks: Sequence[RequirementCheck], run: Run) -> list[CheckResult]:
    """A few at a time, because all of one run share its time. The first of each has to pass
    whatever the program does. If it doesn't, nothing was run."""
    found = list[CheckResult]()
    for n in range(0, len(checks), AT_ONCE):
        some = [RequirementCheck(ALIVE, "pass"), *checks[n : n + AT_ONCE]]
        canary, *more = await run(files, some, 60 + SECONDS * len(some), seconds=SECONDS)
        if canary.outcome != "passed":
            raise NotRun(canary.detail)
        found.extend(more)
    return found


def _check(name: str, folder: str, test: Try) -> RequirementCheck:
    begin = f'import sys\nsys.path.insert(0, "/workspace/{folder}")\n'
    return RequirementCheck(name, begin + test.code)


async def on_the_trial(tests: Mapping[int, Try], program: str, run: Run) -> None:
    """Does each test pass on the trial version?"""
    checks = [_check(f"{number} on right", "right", one) for number, one in tests.items()]
    results = await _results({"right/program.py": program}, checks, run)
    for one, result in zip(tests.values(), results, strict=True):
        one.right, one.detail = result.outcome == "passed", result.detail


async def on_changed_results(
    tests: Mapping[int, Try], program: str, functions: Sequence[Function], run: Run
) -> None:
    """Does each test notice if what it looks at comes out differently?"""
    by = {one.name: one for one in functions}
    files, checks, jobs = dict[str, str](), list[RequirementCheck](), list[tuple[Try, str]]()
    for number, one in tests.items():
        one.missed = []
        for place, act in enumerate(one.acts):
            for change in _changes(act, by[act.call]) if act.must else ():
                folder = f"changed-{number}-{place}-{change.replace(' ', '-')}"
                files[f"{folder}/trial.py"] = program
                files[f"{folder}/program.py"] = _front(act, by[act.call], change)
                checks.append(_check(f"{number} on {folder}", folder, one))
                jobs.append((one, change))
    for (one, change), result in zip(jobs, await _results(files, checks, run), strict=True):
        if result.outcome == "passed":
            one.missed.append(change)


async def on_a_broken_line(tests: Mapping[int, Try], broken: Mapping[int, str], run: Run) -> None:
    """Does each test notice if just its line is broken? `tests` are only those that pass on the
    trial version, because the others could say nothing about a broken one."""
    files, checks, jobs = dict[str, str](), list[RequirementCheck](), list[tuple[int, bool]]()
    for number, program in broken.items():
        folder = f"broken-{number}"
        files[f"{folder}/program.py"] = program
        beside = [other for other in tests if other != number][:OTHERS]
        for one in (number, *beside):
            checks.append(_check(f"{one} on {folder}", folder, tests[one]))
            jobs.append((number, one == number))
    found = dict[int, tuple[bool, list[bool]]]()
    for (number, own), result in zip(jobs, await _results(files, checks, run), strict=True):
        passed = result.outcome == "passed"
        if own:
            found[number] = (not passed, [])
        else:
            found[number][1].append(passed)
    for number, (noticed, others) in found.items():
        # If nearly everything is broken there, it says nothing about this line.
        tests[number].line = noticed if sum(others) * 2 >= len(others) else None


def doubts(one: Try) -> list[str]:
    """What the owner has to know about it. Nothing, if it does all that it should."""
    if one.right is None:
        return ["It has not been run."]
    if not one.right:
        told = one.detail.strip(" :")
        why = f" It said: {told}" if told not in ("", "AssertionError") else ""
        return [f"On our own trial version of the program, something else comes out.{why}"]
    found = [f"It doesn't notice if {SAYS[change]}." for change in dict.fromkeys(one.missed)]
    if one.line is None:
        found.append(
            "We have no version that is clearly wrong in just this line. So we can't say whether "
            "it would notice."
        )
    elif not one.line:
        found.append("It also passes on a program that gets just this line wrong.")
    return found
