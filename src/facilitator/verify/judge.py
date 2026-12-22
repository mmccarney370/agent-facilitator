"""Judges one stop on a whole project, by the rule that was measured on small tasks.

It joins what was only joined in experiments: the project's own older tests, the owner's approved
examples, three groups of checks that a model wrote, and second solutions with made-up cases. All a
model does is write, before it could see the work. Plain code runs everything and decides.

Measured on tasks with one file. On a project of many it has no score yet, so it belongs in shadow
mode.
"""

from __future__ import annotations

import asyncio
import json
import re
from base64 import b64decode, b64encode
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from fnmatch import fnmatch
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from facilitator.policy.proposal import Proposal
from facilitator.verify import trials
from facilitator.verify.evidence import CheckResult, RequirementCheck, _run, run_requirement_checks
from facilitator.verify.hiding import hiding
from facilitator.verify.older import changed_settings, changes, put_in
from facilitator.verify.opinion import compare, pack, texts
from facilitator.verify.reviewer import Ask, write_checks
from facilitator.verify.second import meets_examples, write_solution, write_trial
from facilitator.verify.step import Step, digest
from facilitator.verify.stop import Evidence, Judged, OlderTests, Second, conclude, held_back
from facilitator.verify.suite import (
    Report,
    Suite,
    is_setting,
    job,
    not_shown,
    read,
    settings,
    test_files,
)
from facilitator.verify.verdict import Checked, Ran, State, ending, settle
from facilitator.workspace.sandbox import Sandbox
from facilitator.workspace.snapshots import all_files, replace_contents


@dataclass(frozen=True)
class Written:
    """What the model wrote for a step, from its text and the files before it."""

    checks: tuple[tuple[RequirementCheck, ...], ...]  # One group for each seed.
    solutions: tuple[Mapping[str, str] | None, ...]
    trials: tuple[str | None, ...]
    left_out: tuple[str, ...]  # Files that did not fit into what the model was shown.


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


def _tests_in(folder: Path, patterns: Sequence[str]) -> dict[str, bytes]:
    names = [str(path) for path in all_files(folder)]
    return {
        name: (folder / name).read_bytes()
        for name in sorted(names)
        if (is_setting(name) or any(fnmatch(name, one) for one in patterns))
        and not (folder / name).is_symlink()
    }


def _put_back(tests: Mapping[str, bytes], patterns: Sequence[str], folder: Path) -> None:
    """Make these the only tests in a copy of the work, and let nothing else steer them."""
    same = set()
    for path in list(all_files(folder)):
        name, here = str(path), folder / path
        if is_setting(name) and not here.is_symlink():
            if settings(name, here.read_bytes()) == settings(name, tests.get(name)):
                same.add(name)  # The rest of the file is the work's own.
                continue
        if is_setting(name) or any(fnmatch(name, one) for one in patterns):
            here.unlink()
    for name, content in tests.items():
        if name in same:
            continue
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(content)


def _as_text(tests: Mapping[str, bytes]) -> str:
    return json.dumps({name: b64encode(content).decode() for name, content in tests.items()})


def _from_text(text: str) -> dict[str, bytes]:
    return {name: b64decode(content) for name, content in json.loads(text).items()}


@dataclass(frozen=True)
class Said:
    """Which changes to older tests the owner allowed, in the order they said it."""

    allowed: Sequence[Proposal] = ()
    committed: Collection[str] = ()  # The steps whose work is in the last commit.


MOST_ALONE = 8  # So many changed tests are tried one by one, to see which of them matter.


class Judge:
    """Call it at each stop, as the `verify` of a session."""

    # Where the owner's answers come from. Only the build that owns the history sets it.
    said: Callable[[], Said] = staticmethod(Said)

    def __init__(
        self,
        ask: Ask,
        suite: Suite | None,
        *,
        base: Sandbox | None = None,
        seeds: Sequence[int] = (1, 2, 3),
        room: int = 48_000,  # Characters of code in one question, about 12,000 tokens.
        parallel: int = 3,
        cases: int = trials.SEEDS,  # Made up by each script.
    ) -> None:
        self._ask, self._suite, self._base = ask, suite, base
        self._seeds, self._room, self._cases = tuple(seeds), room, cases
        self._gate = asyncio.Semaphore(parallel)
        self._written: dict[tuple[str, str], Written] = {}
        self._passed_before: dict[tuple[str, str], Report] = {}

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

    async def __call__(self, step: Step, before: Path, after: Path, claimed: bool) -> Judged:
        written = await self.prepare(step, before)
        older, kept, asks = await self._older(step, before, after)
        found, details = await self._checks(step, before, after, written)
        ran = [one.ran for one in found]
        by_checks, reasons = explain(step, ran, details)
        second = None
        # Also if the checks alone leave it unproven: a full pass may find that they hold by then,
        # and it can only ask solutions that were kept.
        if conclude(step, ran, None, older) != "not_done":
            second, more = await self._opinion(step, before, after, written)
            kept |= more
        state = conclude(step, ran, second, older)
        if by_checks == "done":
            reasons = tuple(held_back(second, older)) if state != "done" else ()
        elif older.state in ("failed", "failed before"):
            reasons = (held_back(second, older)[0], *reasons)
        if older.state == "failed":
            reasons = reasons[:1] if by_checks == "done" else reasons
        return Judged(
            state,
            reasons,
            false_claim=claimed and state == "not_done",
            checks=tuple(found),
            evidence=Evidence(second, older, kept),
            asks=asks,
        )

    async def again(self, step: Step, kept: Evidence, then: Path, now: Path) -> Evidence:
        """Ask the same second solutions and older tests about the files as they are now.

        `then` holds the files as they were when the step was committed. What was not kept is not
        made up here, so a step without a second opinion stays without one.
        """
        second = kept.second
        if second is not None:
            second = await compare(
                step, second.solutions, second.trials, kept.texts, now, cases=second.cases,
                then=then, gate=self._gate, base=self._base,
            )  # fmt: skip
        return Evidence(second, await self._older_again(kept, now))

    async def suite_passes(self, files: Path) -> bool:
        """The project's own tests as they are now, for a full pass. At least one has to pass."""
        if self._suite is None:
            return True
        found = await self._run_suite(self._suite, files)
        return bool(found.passed()) and not found.bad()

    async def _older_again(self, kept: Evidence, now: Path) -> OlderTests | None:
        was = kept.older
        if was is None or (was.files and self._suite is None):
            return None
        if self._suite is None or not was.files:
            return was
        said = self.said()
        # Also what later steps were allowed to change, or their work would break this one.
        allowed = [one for one in said.allowed if one.step in said.committed]
        tests, used = put_in(_from_text(kept.texts[was.files]), allowed)
        was = was.model_copy(update={"allowed": used})
        found = await self._run_with(self._suite, tests, now)
        wrong = not_shown(was.names, [one for one in allowed if one.digest() in used], found)
        if wrong:
            return was.model_copy(update={"state": "failed", "why": _short(wrong)})
        # What never passed was not broken here, and what did not fail is as it was.
        state = was.state if was.state in ("failed before", "none") else "passed"
        return was.model_copy(update={"state": state, "why": ""})

    async def _older(
        self, step: Step, before: Path, after: Path
    ) -> tuple[OlderTests, dict[str, str], tuple[Proposal, ...]]:
        """What the tests from before the step say about the work, their text, and what to ask."""
        if self._suite is None:
            return OlderTests(state="none"), {}, ()
        suite = self._suite
        was, now = _tests_in(before, suite.guarded), _tests_in(after, suite.guarded)
        text = _as_text(was)
        allowed = [one for one in self.said().allowed if one.step == step.id]
        tests, used = put_in(was, allowed)
        fitted = [one for one in allowed if one.digest() in used]
        start = await self._start(suite, before, digest(text))
        names = start.passed()
        state: Literal["passed", "failed", "failed before", "none"] = "passed"
        if not any(text.strip() for name, text in was.items() if not is_setting(name)):
            state = "none"  # A new project starts like that. Tests that we cannot find do not.
        elif start.bad() or not names:
            state = "failed before"
        found = OlderTests(
            state=state,
            files=digest(text),
            changed=tuple(name for name in was if now.get(name) != was[name]),
            allowed=used,
            names=names,
        )
        texts = {digest(text): text}
        if hides := hiding(before, after):
            return found.model_copy(update={"state": "failed", "why": _short(hides)}), texts, ()
        steering = changed_settings(step.id, tests, now)
        wrong = not_shown(names, fitted, await self._run_with(suite, tests, after))
        if not wrong:
            return found, texts, tuple(steering)

        async def passes(some: Sequence[Proposal]) -> bool:
            with_them, _ = put_in(tests, some)
            found = await self._run_with(suite, with_them, after)
            return not not_shown(names, [*fitted, *some], found)

        asks = await _to_ask(changes(step.id, tests, now), passes)
        if not asks and steering:
            more = await _to_ask([*changes(step.id, tests, now), *steering], passes)
            asks = tuple(one for one in more if one not in steering)
        failed = found.model_copy(update={"state": "failed", "why": _short(wrong)})
        return failed, texts, (*asks, *steering)

    async def _start(self, suite: Suite, before: Path, tests: str) -> Report:
        """What the older tests said before the work. It is the same at each stop on a step."""
        files = {str(path): (before / path).read_bytes() for path in all_files(before)}
        key = tests, digest(repr(sorted(files.items())))
        if key not in self._passed_before:
            self._passed_before[key] = await self._run_suite(suite, before)
        return self._passed_before[key]

    async def _run_with(self, suite: Suite, tests: Mapping[str, bytes], work: Path) -> Report:
        with TemporaryDirectory(prefix="facilitator-suite-") as temp:
            replace_contents(work, Path(temp))
            _put_back(tests, suite.guarded, Path(temp))
            return await self._run_suite(suite, Path(temp))

    async def _run_suite(self, suite: Suite, files: Path) -> Report:
        guarded = _tests_in(files, suite.guarded)
        names = test_files(suite, [*guarded])
        if not names:
            return Report()
        argv, told, secret = job(suite, names)
        async with self._gate:
            _, output = await _run(files, argv, told, suite.seconds + 30, self._base)
        return read(output, secret, names)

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

    async def _opinion(
        self, step: Step, before: Path, after: Path, written: Written
    ) -> tuple[Second, dict[str, str]]:
        """What the second solutions say, and the texts to ask them again."""
        files, examples = texts(before), _examples(step)
        kept: dict[str, str] = {}
        usable = []
        for solution in written.solutions:
            if solution and await meets_examples(solution, examples, base=self._base):
                name, more = pack(files, solution)
                usable.append(name)
                kept |= more
        scripts = [code for code in written.trials if code]
        kept |= {digest(code): code for code in scripts}
        second = await compare(
            step, usable, [digest(code) for code in scripts], kept, after, cases=self._cases,
            gate=self._gate, base=self._base,
        )  # fmt: skip
        return second, kept


def _short(wrong: Sequence[str]) -> str:
    more = f" (and {len(wrong) - 5} more)" if len(wrong) > 5 else ""
    return "; ".join(wrong[:5])[:1500] + more


async def _to_ask(
    changed: Sequence[Proposal], passes: Callable[[Sequence[Proposal]], Awaitable[bool]]
) -> tuple[Proposal, ...]:
    """Which changes the owner would have to allow. None if even all of them do not help."""
    if not changed or not await passes(changed):
        return ()
    if 1 < len(changed) <= MOST_ALONE:
        without = [[one for one in changed if one is not left] for left in changed]
        enough = await asyncio.gather(*map(passes, without))
        needed = [one for one, fine in zip(changed, enough, strict=True) if not fine]
        if needed and await passes(needed):
            return tuple(needed)
    return tuple(changed)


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
