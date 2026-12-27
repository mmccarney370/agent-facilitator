"""Turns a signed idea into the plan that a build runs, so that nothing is typed twice.

- **No model takes part.** Each step is put together from exactly what the owner signed there, and
  from nothing else. So their signature holds for the build as well, to the last letter.
- **The tests in code come along** with the lines that they show, if the owner signed them.
- **Each requirement keeps its line of the charter,** with the owner's own words that it rests on.
- **What an idea doesn't say is not made up in silence.** How the tests are run, what the agent may
  do and how long it may take come from the project's plan, or else from `RULES` and the usual
  limits. The owner reads and signs that before anything starts.
- **An idea begins a project, or changes the plan that it began.** It never takes the place of a
  plan that came from somewhere else, because the steps of that one would be dropped.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from pydantic import ValidationError

from facilitator.core.build import Build
from facilitator.core.plan import (
    Idea,
    Plan,
    PlannedRequirement,
    PlannedStep,
    Source,
    Tests,
)
from facilitator.planner import charter, desk, examples, steps
from facilitator.planner.able import TODAY
from facilitator.planner.charter import Charter, NotSigned
from facilitator.planner.examples import Examples
from facilitator.planner.idea import Statement
from facilitator.planner.lines import Line
from facilitator.planner.questions import SCRIPTED
from facilitator.planner.steps import Step, Steps
from facilitator.policy.charter import Charter as Rules
from facilitator.workspace.snapshots import all_files

# What holds for every program that the tool can build today, see `able.TODAY`.
RULES = Rules(
    commands=(
        ("python3", "-m", "unittest", "..."), ("python3", "-m", "py_compile", "..."),
        ("ls", "..."),
    ),
    dependencies=(),
    judged=(
        "It is a Python program that runs in the terminal, and needs nothing but Python itself.",
        "Each requirement has a test of its own in the folder tests, written with unittest.",
        "README.md says how to start the program, in words for somebody who never programmed.",
    ),
)  # fmt: skip
TESTS = Tests(command=("python3", "-m", "unittest", "discover", "-s", "tests"), files=("tests/*",))
NONE: Mapping[int, str] = {}
# A folder may have these before the first step.
_NOTHING_YET = re.compile(r"(?:\..*|readme.*|licen[cs]e.*)", re.IGNORECASE)


def ideas(home: Path) -> list[str]:
    """Every idea with a signed charter and signed steps."""
    ends = "-steps.json"
    names = [one.name.removesuffix(ends) for one in (home / "ideas").glob(f"*{ends}")]
    return sorted(name for name in names if (home / "ideas" / f"{name}.json").exists())


def signed(home: Path, name: str) -> tuple[Charter, Steps, Examples | None]:
    """All of it as the owner signed it. It says why, if it is not or no longer signed. An idea
    from before the tests in code has none."""
    path = home / "ideas" / f"{name}.json"
    if name not in ideas(home):
        known = ", ".join(ideas(home)) or "none"
        raise ValueError(
            f'No idea called "{name}" has a signed charter and signed steps. There are: {known}.'
        )
    draft = desk.draft_path(path)
    try:
        at = desk.look(draft) if draft.exists() else None
        if at and at.stage == "tests":
            raise ValueError(
                f'The tests in code of the idea "{name}" are not signed yet. Go on with the idea, '
                "and sign them first."
            )
        if at and at.stage != "done":
            raise ValueError(
                f'You began to change the idea "{name}" and have not signed all of it again. Do '
                "that first, or start without --idea to go on with the plan as it was."
            )
        made = charter.load_signed(path)
        cut, tests = steps.load_signed(desk.steps_path(path), made), desk.tests_path(path)
        if at and at.draft.tests and not tests.exists():
            raise NotSigned(str(tests))
        return made, cut, examples.load_signed(tests, made, cut) if tests.exists() else None
    except (ValidationError, NotSigned) as error:
        raise ValueError(
            f'The idea "{name}" is not as you signed it, so nothing is built from it: {path}'
        ) from error


def _text(line: Line, test: str) -> str:
    """All that was signed about a line, in one piece."""
    said = [line.text]
    if line.limit:
        said += [
            f"This holds up to here: {line.limit.within}", f"Beyond that: {line.limit.beyond}",
            f"It is tested like this: {line.limit.test}",
        ]  # fmt: skip
    return " ".join([*said, f"The owner sees it like this: {line.example or test}"])


def _source(line: Line, made: Charter) -> Source:
    """What of the owner's words a line rests on, also if it only follows from other lines."""
    by, says = {one.source: one for one in made.said}, list[str]()
    rests = [line, *(one for one in made.lines if one.text in line.follows)]
    for one in rests:
        says += [_said(by[quote.source]) for quote in one.sources]
        if not one.sources and not one.follows:
            says.append(f'You wrote this line yourself: "{one.text}"')
    return Source(line=line.number, says=tuple(dict.fromkeys(says)))


def _said(one: Statement) -> str:
    if not one.asked:
        return f'Your sentence {one.source}: "{one.words}"'
    if one.whose == "suggestion":
        return f'Our suggestion, which you signed, about "{one.asked}": "{one.words}"'
    return f'Your answer to "{one.asked}": "{one.words}"'


def _step(one: Step, made: Charter, coded: Mapping[int, str] = NONE, used: str = "") -> PlannedStep:
    """`coded` has the signed test of a line, and `used` says how the program is used from code."""
    by, tests = {line.number: line for line in made.lines}, dict(one.tests)
    return PlannedStep(
        goal=f"{one.title}\n\n{one.does}\n\nThe owner tries it like this: {one.do}\n"
        f"They then see: {one.see}" + (f"\n\n{used}" if used else ""),
        requirements=tuple(
            PlannedRequirement(
                text=_text(by[n], tests.get(n, "")), example=coded.get(n, ""),
                source=_source(by[n], made),
            )
            for n in one.lines
        ),
    )  # fmt: skip


def plan(
    name: str, made: Charter, cut: Steps, before: Plan | None = None, tests: Examples | None = None
) -> Plan:
    """`before` is the plan that the project has from this idea. What the idea doesn't say stays as
    it is there."""
    coded = {one.line: one.code for one in examples.taken(tests)} if tests else {}
    told = examples.told_in(tests, cut) if tests else [""] * len(cut.steps)
    return Plan(
        steps=tuple(
            _step(one, made, coded, used) for one, used in zip(cut.steps, told, strict=True)
        ),
        charter=before.charter if before else RULES,
        tests=before.tests if before else TESTS,
        **({"minutes": before.minutes} if before else {}),
        idea=Idea(name=name, charter=made.signature, scripted=made.model == SCRIPTED),
    )


def take(build: Build, project: Path, home: Path, name: str) -> Plan:
    """The new plan for this project. It is not kept yet, and nothing of it is signed."""
    made, cut, tests = signed(home, name)
    before = build.plan() if build.kept_text() else None
    if before and (before.idea is None or before.idea.name != name):
        whose = f'the idea "{before.idea.name}"' if before.idea else "a file of yours"
        raise ValueError(
            f"This project has a plan already, from {whose}. An idea can only begin a project or "
            "change the plan that it began. Use a new folder for it."
        )
    if before is None:
        there = [one for one in all_files(project) if not _NOTHING_YET.fullmatch(one.parts[0])]
        if there:
            raise ValueError(
                f"There are files in {project} already, such as {min(there)}. The questions "
                f"about your idea don't know them. Use a new folder for it. {TODAY}"
            )
    return plan(name, made, cut, before, tests)


def carry(build: Build, new: Plan) -> list[str]:
    """Signs the steps in the build that the owner signed with the idea. Returns their names.

    `new` comes from `take`, so it was made of what is signed there. A step only counts if its text
    in the build is the same to the last letter.
    """
    left, done = dict(build.unsigned()), list[str]()
    for there, made in zip(build.plan().steps, new.steps, strict=False):
        if left.get(there.id) == (text := made.called(there.id).text()):
            build.sign(there.id, text, "with the idea")
            done.append(there.id)
    return done
