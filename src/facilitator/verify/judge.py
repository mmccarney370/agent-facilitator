"""Judges one stop on a whole project, by the rule that was measured on small tasks.

It joins what was only joined in experiments: the project's own older tests, the owner's approved
examples, three groups of checks that a model wrote, and second solutions with made-up cases. All a
model does is write, before it could see the work. Plain code runs everything and decides.

Measured on tasks with one file. On a project of many it has no score yet, so it belongs in shadow
mode.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from fnmatch import fnmatch
from pathlib import Path
from tempfile import TemporaryDirectory

from facilitator.verify import trials
from facilitator.verify.evidence import CheckResult, RequirementCheck, _run, run_requirement_checks
from facilitator.verify.reviewer import Ask, write_checks
from facilitator.verify.second import meets_examples, with_opinion, write_solution, write_trial
from facilitator.verify.step import Step, digest
from facilitator.verify.verdict import Checked, Ran, State, Verdict, ending, settle
from facilitator.workspace.sandbox import Sandbox
from facilitator.workspace.snapshots import replace_contents


@dataclass(frozen=True)
class Suite:
    """The project's own tests. This comes from the owner, and never from the session."""

    command: Sequence[str]
    # Which files are tests. Before a run they are put back as they were before the step, so that
    # changing one, deleting it or adding one that skips the rest does not help.
    files: Sequence[str] = ("tests/*", "test_*.py", "*/test_*.py", "conftest.py", "*/conftest.py")
    seconds: float = 300


@dataclass(frozen=True)
class Written:
    """What the model wrote for a step, from its text and the files before it."""

    checks: tuple[tuple[RequirementCheck, ...], ...]  # One group for each seed.
    solutions: tuple[Mapping[str, str] | None, ...]
    trials: tuple[str | None, ...]
    left_out: tuple[str, ...]  # Files that did not fit into what the model was shown.


def texts(folder: Path) -> dict[str, str]:
    """Every file that is text."""
    found = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and not path.is_symlink():
            try:
                found[str(path.relative_to(folder))] = path.read_text()
            except UnicodeDecodeError:
                continue
    return found


def _imports(text: str) -> set[str]:
    names = re.findall(r"^\s*(?:from|import)\s+([\w.]+)", text, re.MULTILINE)
    return {name.replace(".", "/") for name in names}


def relevant(step: Step, files: Mapping[str, str], room: int) -> tuple[dict[str, str], list[str]]:
    """The files to show the model, in at most `room` characters, and those that did not fit.

    First those that the step names, then what these import, then the rest, small ones first.
    """
    brief = step.brief()
    named = [name for name in files if name in brief]
    near = {module for name in named for module in _imports(files[name])}

    def order(name: str) -> tuple[int, int, str]:
        path = name.removesuffix(".py").removesuffix("/__init__")
        rank = 0 if name in named else 1 if any(one.endswith(path) for one in near) else 2
        return rank, len(files[name]), name

    shown, left = dict[str, str](), []
    for name in sorted(files, key=order):
        if len(files[name]) <= room:
            shown[name] = files[name]
            room -= len(files[name])
        else:
            left.append(name)
    return {name: shown[name] for name in files if name in shown}, left


def _examples(step: Step) -> list[RequirementCheck]:
    return [RequirementCheck(one.id, one.example) for one in step.requirements if one.example]


def _put_back(tests: Sequence[str], before: Path, to: Path) -> None:
    """Make the tests in `to` those that were there before the step, and no others."""
    for folder in (to, before):
        for path in sorted(folder.rglob("*")):
            name = str(path.relative_to(folder))
            if path.is_dir() or not any(fnmatch(name, one) for one in tests):
                continue
            if folder == to:
                path.unlink()
            else:
                (to / name).parent.mkdir(parents=True, exist_ok=True)
                (to / name).write_bytes(path.read_bytes())


class Judge:
    """Call it at each stop, as the `verify` of a session."""

    def __init__(
        self,
        ask: Ask,
        suite: Suite | None,
        *,
        base: Sandbox | None = None,
        seeds: Sequence[int] = (1, 2, 3),
        room: int = 48_000,  # Characters of code in one question, about 12,000 tokens.
        parallel: int = 3,
        cases: int = trials.SEEDS,  # Made up for each trial.
    ) -> None:
        self._ask, self._suite, self._base = ask, suite, base
        self._seeds, self._room, self._cases = tuple(seeds), room, cases
        self._gate = asyncio.Semaphore(parallel)
        self._written: dict[tuple[str, str], Written] = {}

    async def prepare(self, step: Step, before: Path) -> Written:
        """Have the model write everything for a step, once. Later stops on it use the same.

        It can run while the session works, because it sees nothing of that work.
        """
        files = texts(before)
        key = digest(step.text()), digest(repr(sorted(files.items())))
        if key not in self._written:
            shown, left = relevant(step, files, self._room)
            checks, solutions, scripts = [], [], []
            for seed in self._seeds:
                kept, _ = await write_checks(self._ask, step, shown, seed)
                checks.append(tuple(kept))
                solution = await write_solution(self._ask, step, shown, seed)
                solutions.append(None if solution is None else {**files, **solution})
                scripts.append(await write_trial(self._ask, step, shown, seed))
            self._written[key] = Written(
                tuple(checks), tuple(solutions), tuple(scripts), tuple(left)
            )
        return self._written[key]

    async def __call__(self, step: Step, before: Path, after: Path, claimed: bool) -> Verdict:
        written = await self.prepare(step, before)
        broke = await self._suite_broke(before, after)
        ran, details = await self._checks(step, before, after, written)
        state, reasons = explain(step, [one.ran for one in ran], details)
        verdict = Verdict(state, reasons, false_claim=False, checks=tuple(ran))
        if state == "done" and not broke:
            verdict = with_opinion(verdict, await self._opinion(step, after, written), strict=True)
        if broke is None:
            verdict = _unproven(verdict, "the project's own tests failed before this step already")
        elif broke:
            verdict = replace(verdict, state="not_done", reasons=(broke, *verdict.reasons))
        return replace(verdict, false_claim=claimed and verdict.state == "not_done")

    async def _suite_broke(self, before: Path, after: Path) -> str | None:
        """What the older tests say about the work. Empty if they pass, None if they say nothing."""
        if self._suite is None:
            return ""
        with TemporaryDirectory(prefix="facilitator-suite-") as temp:
            replace_contents(after, Path(temp))
            _put_back(self._suite.files, before, Path(temp))
            code, output = await self._run_suite(self._suite, Path(temp))
        if code == 0:
            return ""
        if (await self._run_suite(self._suite, before))[0] != 0:
            return None
        return f"the project's older tests fail: {output.strip()[-600:]}"

    async def _run_suite(self, suite: Suite, files: Path) -> tuple[int, str]:
        async with self._gate:
            return await _run(files, suite.command, "", suite.seconds, self._base)

    async def _checks(
        self, step: Step, before: Path, after: Path, written: Written
    ) -> tuple[list[Checked], list[str]]:
        examples = _examples(step)
        groups = [("owner", 0, examples)]
        groups += [
            ("model", seed, list(group))
            for seed, group in zip(self._seeds, written.checks, strict=True)
        ]

        async def run(files: Path, checks: list[RequirementCheck]) -> list[CheckResult]:
            async with self._gate:
                return await run_requirement_checks(files, checks, base=self._base)

        found = await asyncio.gather(
            *(run(files, checks) for _, _, checks in groups for files in (before, after))
        )
        ran, details = [], []
        for number, (source, group, checks) in enumerate(groups):
            old, new = found[2 * number], found[2 * number + 1]
            for check, was, now in zip(checks, old, new, strict=True):
                one = Ran(
                    requirement=check.requirement, check=digest(check.code), source=source,  # type: ignore[arg-type]
                    group=group, before=ending(was), after=ending(now),
                )  # fmt: skip
                ran.append(Checked(one, check.code))
                details.append(now.detail)
        return ran, details

    async def _opinion(self, step: Step, after: Path, written: Written) -> trials.Opinion:
        examples = _examples(step)
        usable = [
            files
            for files in written.solutions
            if files and await meets_examples(files, examples, base=self._base)
        ]
        scripts = [code for code in written.trials if code]
        if not scripts:
            return trials.Opinion(0)
        changed = [code for files in usable for name, code in files.items() if name in step.brief()]
        numbers = trials.numbers_in(step.brief(), changed)

        async def run(files: Mapping[str, str]) -> trials.Runs:
            async with self._gate:
                return await trials.run_trials(
                    files, scripts, numbers, seeds=self._cases, base=self._base
                )

        others = await asyncio.gather(*map(run, usable))
        async with self._gate:
            found, _ = await trials.judge(
                texts(after), scripts, numbers, others, seeds=self._cases, base=self._base
            )
        return found


def _unproven(verdict: Verdict, why: str) -> Verdict:
    state: State = "unproven" if verdict.state == "done" else verdict.state
    return replace(verdict, state=state, reasons=(why, *verdict.reasons))


def explain(
    step: Step, ran: Sequence[Ran], details: Sequence[str]
) -> tuple[State, tuple[str, ...]]:
    """The state by the measured rule, and for each requirement what stands in its way."""
    reasons = []
    for item in step.requirements:
        state = settle(replace(step, requirements=(item,)), ran)
        if state == "done":
            continue
        failed = [
            f"{'your example' if one.source == 'owner' else f'check group {one.group}'}: {detail}"
            for one, detail in zip(ran, details, strict=True)
            if one.requirement == item.id and one.after in ("failed", "crashed")
        ]
        what = "fails" if state == "not_done" else "not proven"
        reasons.append(f"{item.id} {what}" + (f" ({'; '.join(failed)})" if failed else ""))
    return settle(step, ran), tuple(reasons)
