"""Keeps the evidence of one project, and runs a full pass over its last commit."""

from __future__ import annotations

import fcntl
import json
import os
import time
from collections.abc import Awaitable, Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import BaseModel, ConfigDict

from facilitator.core.history import Broken, History
from facilitator.core.message import read
from facilitator.core.record import (
    Decision,
    FullPass,
    Recheck,
    Record,
    Result,
    Sources,
    check,
    derive,
    in_order,
    read_commits,
)
from facilitator.policy.charter import Charter
from facilitator.policy.proposal import ABOUT_TESTS, Answered
from facilitator.verify.evidence import CheckResult, Files, RequirementCheck
from facilitator.verify.opinion import base_of
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.stop import Again, Evidence, checked
from facilitator.verify.verdict import Checked, Ran, ending
from facilitator.workspace.snapshots import Snapshots

RunChecks = Callable[[Path, Sequence[RequirementCheck]], Awaitable[Sequence[CheckResult]]]
# Whether the project's own tests pass on these files.
Suite = Callable[[Path], Awaitable[bool]]
Prove = Callable[[Path, Path], Awaitable[tuple[tuple[str, ...], tuple[str, ...]]]]


def charter_text(charter: Charter | None) -> str:
    return charter.model_dump_json() if charter else "no charter"


def changed_tests(answered: Sequence[Answered]) -> frozenset[str]:
    """Every change to an older test that the owner ever allowed, by its digest.

    Also one that they took back later: work that was committed before that was in order then.
    """
    return frozenset(
        one.proposal.digest()
        for one in answered
        if one.says == "allow" and one.proposal.about in ABOUT_TESTS
    )


class Kept(BaseModel):
    """The record as it was kept, and what it was worked out from at that point."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    record: str
    charter: str
    plan: str
    history: str  # The digest of the last entry that it takes in.
    commit: str  # The last one.
    results: tuple[str, ...]
    passes: tuple[str, ...]


@dataclass(frozen=True)
class Verified:
    """One step that is done: the files before and after it, and the checks that it passed."""

    step: Step
    before: Files
    after: Files
    ran: tuple[Ran, ...]
    codes: Mapping[str, str]  # The code of each check, by its digest.


def _texts(folder: Path) -> dict[str, str]:
    found = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and not path.is_symlink():
            try:
                found[str(path.relative_to(folder))] = path.read_text()
            except UnicodeDecodeError:
                continue  # Not text, so no fault can be put there.
    return found


class Store:
    """A folder that only the owner can read. Everything but the history is named by its digest."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self.history = History(folder / "history.jsonl")

    def _keep(self, kind: str, name: str, text: str) -> str:
        folder = self._folder / kind
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        part = folder / f"{name}.part"
        with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        part.replace(folder / name)
        return name

    def _all(self, kind: str) -> dict[str, str]:
        found = sorted((self._folder / kind).glob("*"))
        return {path.name: path.read_text() for path in found if path.suffix != ".part"}

    def keep_checks(self, checks: Sequence[Checked]) -> tuple[Ran, ...]:
        """Keep the code of each check too, so that a full pass can run the very same one."""
        for one in checks:
            if digest(one.code) != one.ran.check:
                raise ValueError("a check does not have the code that it names")
            self._keep("checks", one.ran.check, one.code)
        return tuple(one.ran for one in checks)

    def keep_evidence(self, evidence: Evidence) -> Evidence:
        """Keep the second solutions, their scripts and the older tests, for the full pass."""
        if missing := evidence.named() - {*evidence.texts}:
            raise ValueError(f"the evidence names a text that it does not have: {min(missing)}")
        for name, text in checked(evidence.texts).items():
            self._keep("evidence", name, text)
        return evidence

    def evidence(self, id: str, result: Result) -> Evidence:
        """What was kept for a commit. It fails if a text is gone or was changed."""
        found = Evidence(result.second, result.older)
        texts: dict[str, str] = {}

        def read_in(name: str) -> str:
            path = self._folder / "evidence" / name
            text = path.read_text() if path.is_file() else ""
            if digest(text) != name:
                raise Broken(f"a second solution or older test of {id} is gone or was changed")
            texts[name] = text
            return text

        for name in found.named():
            read_in(name)
        for name in result.second.solutions if result.second else ():
            read_in(base_of(texts[name]))
        return Evidence(result.second, result.older, texts)

    def keep_signed(self, text: str) -> str:
        """Keep a text that the owner signed, so that a later change can be shown against it."""
        return self._keep("signed", digest(text), text)

    def signed(self, name: str) -> str | None:
        """The signed text with this digest. None if it was signed before such texts were kept."""
        path = self._folder / "signed" / name
        text = path.read_text() if path.is_file() else None
        if text is not None and digest(text) != name:
            raise Broken("a text that the owner signed was changed")
        return text

    def left_out(self, decisions: Sequence[Decision]) -> frozenset[str]:
        """The steps that the plan as it was last signed names as no longer in it."""
        last = next((one for one in reversed(decisions) if one.about == "plan"), None)
        text = self.signed(last.digest) if last and last.says == "approve" else None
        return frozenset(json.loads(text)["left out"]) if text else frozenset()

    def results(self) -> dict[str, Result]:
        return {
            name: Result.model_validate_json(text) for name, text in self._all("results").items()
        }

    def keep(self, one: Result | FullPass) -> str:
        kind = "results" if isinstance(one, Result) else "passes"
        return self._keep(kind, one.name(), one.model_dump_json(exclude_none=True))

    @contextmanager
    def only_run(self, patience: float = 0.3) -> Iterator[None]:
        """Refuses a second run on the same project. The lock goes away with the process.

        Whoever only looks whether a build runs holds it for a moment too. A build that starts just
        then waits for those `patience` seconds, and isn't refused.
        """
        self._folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self._folder / "run.lock").open("w") as file:
            until = time.monotonic() + patience
            while True:
                try:
                    fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError as error:
                    if time.monotonic() >= until:
                        raise RuntimeError("another run is working on this project") from error
                    time.sleep(0.02)
            yield

    def keep_record(self, record: Record, sources: Sources, history: str) -> None:
        """Keep the record with the point it is about: everything it was worked out from."""
        kept = Kept(
            record=record.model_dump_json(),
            charter=sources.charter,
            plan=json.dumps({id: asdict(step) for id, step in sources.plan.items()}),
            history=history,
            commit=sources.commits[-1].name,
            results=tuple(sources.results),
            passes=tuple(sources.passes),
        )
        self._keep("record", "record.json", kept.model_dump_json())

    def compare(self, sources: Sources) -> list[str]:
        """What is wrong with the kept record, worked out again as of the point it is about.

        What came after that point is not a difference: the owner may have answered, or a run may
        have been cut off between its last commit and keeping the record. A commit's name covers
        every commit before it, and a digest of the history every entry before it, so the past is
        the same if both are still there.
        """
        text = self._all("record").get("record.json")
        if text is None:
            return []
        try:
            kept = Kept.model_validate_json(text)
            plan = {
                id: Step(**step | {
                    "requirements": tuple(Requirement(**item) for item in step["requirements"]),
                    "approved": tuple(step["approved"]),
                })
                for id, step in json.loads(kept.plan).items()
            }  # fmt: skip
        except (ValueError, TypeError, KeyError, AttributeError):
            return ["the kept record cannot be read"]
        at = next((i for i, one in enumerate(sources.commits) if one.name == kept.commit), None)
        if at is None:
            return ["the last commit that the kept record knows is gone"]
        if gone := {*kept.results, *kept.passes} - {*sources.results, *sources.passes}:
            return [f"the kept record knows a check result that is gone: {min(gone)}"]
        try:
            decisions, tries, _, answered = self.history.decisions(until=kept.history)
        except Broken as error:
            return [str(error)]
        then = Sources(
            kept.charter,
            plan,
            decisions,
            sources.commits[: at + 1],
            {name: sources.results[name] for name in kept.results},
            {name: sources.passes[name] for name in kept.passes},
            tries,
            changed_tests(answered),
            self.left_out(decisions),
        )
        return [f"the kept record: {problem}" for problem in check(kept.record, then)]

    def sources(
        self, charter: Charter | None, plan: Mapping[str, Step], snapshots: Snapshots
    ) -> Sources:
        """Everything the record is worked out from. It fails if entries of the history are gone."""
        return self.sources_and_point(charter, plan, snapshots)[0]

    def sources_and_point(
        self, charter: Charter | None, plan: Mapping[str, Step], snapshots: Snapshots
    ) -> tuple[Sources, str]:
        """The same, and the digest of the last entry of the history that went into it."""
        results = self.results()
        passes = {
            name: FullPass.model_validate_json(text) for name, text in self._all("passes").items()
        }
        commits = read_commits(snapshots, results)
        seen = {read(commit.message).history for commit in commits} - {""}
        decisions, tries, point, answered = self.history.decisions(seen)
        text = charter_text(charter)
        tests, gone = changed_tests(answered), self.left_out(decisions)
        return Sources(text, plan, decisions, commits, results, passes, tries, tests, gone), point

    def verified(
        self, charter: Charter | None, plan: Mapping[str, Step], snapshots: Snapshots
    ) -> list[Verified]:
        """The steps that are done, each with its files and checks, to plant faults in copies."""
        sources = self.sources(charter, plan, snapshots)
        record, problems = derive(sources)
        if problems:
            raise Broken("; ".join(problems))
        codes = self._all("checks")
        found = []
        for step in record.steps:
            if step.status != "done":
                continue
            at = next(i for i, one in enumerate(sources.commits) if one.name == step.commit)
            with TemporaryDirectory(prefix="facilitator-plant-") as temp:
                texts = []
                for name in ("before", "after"):
                    folder = Path(temp, name)
                    folder.mkdir()
                    snapshots.write_tree(sources.commits[at - (name == "before")].tree, folder)
                    texts.append(_texts(folder))
            ran = sources.results[step.result].ran
            wanted = {one.check: codes.get(one.check, "") for one in ran}
            if any(digest(code) != name for name, code in wanted.items()):
                raise Broken(f"the code of a check of {step.id} is gone or was changed")
            found.append(Verified(plan[step.id], texts[0], texts[1], ran, wanted))
        return found

    async def look_again(
        self, step: Step, result: Result, snapshots: Snapshots, run: RunChecks, again: Again | None
    ) -> Recheck:
        """The very same checks as when the step was committed, on the files of the last commit."""
        codes = self._all("checks")
        for one in result.ran:
            if digest(codes.get(one.check, "")) != one.check:
                raise Broken(f"the code of a check of {step.id} is gone or was changed")
        checks = [RequirementCheck(one.requirement, codes[one.check]) for one in result.ran]
        found = await run(snapshots.verified, checks) if checks else ()
        ran = tuple(
            one.model_copy(update={"after": ending(now)})
            for one, now in zip(result.ran, found, strict=True)
        )
        new, evidence = Evidence(), self.evidence(step.id, result)
        if again is not None:
            with TemporaryDirectory(prefix="facilitator-then-") as temp:
                snapshots.write_tree(result.tree, Path(temp))
                new = await again(step, evidence, Path(temp), snapshots.verified)
        return Recheck(step=step.id, text=result.text, ran=ran, second=new.second, older=new.older)

    async def check_everything(
        self,
        charter: Charter | None,
        plan: Mapping[str, Step],
        snapshots: Snapshots,
        start: Path,
        run: RunChecks,
        prove: Prove | None = None,
        *,
        suite: Suite | None,
        again: Again | None,
    ) -> FullPass:
        """Run every finished step's checks, the charter's rules and the project's own tests on the
        last commit, and keep it. Without a `suite` it says that the project has no tests.

        `again` asks each step's second solutions and older tests once more. Without it no step can
        be done.

        `start` is an empty folder, for the files as they were before any step.
        """
        if charter is not None and charter.probes() and prove is None:
            raise ValueError("the charter has probes, and nothing was given to run them")
        sources = self.sources(charter, plan, snapshots)
        record, _ = derive(sources)
        steps = []
        for step in record.steps:
            if step.status in ("done", "unproven", "outdated", "failing"):
                made = sources.results[step.result]
                steps.append(await self.look_again(plan[step.id], made, snapshots, run, again))
        kept = True
        if charter is not None:
            snapshots.write_tree(sources.commits[0].tree, start)
            approved = tuple(area for step in plan.values() for area in step.approved)
            rules = charter.inspect(start, snapshots.verified, approved)
            kept = not rules.broken and not rules.blocked
            if prove is not None:
                broke, already = await prove(start, snapshots.verified)
                kept = kept and not broke and not already
        tests: Literal["passed", "failed", "none"] = "none"
        if suite is not None:
            tests = "passed" if await suite(snapshots.verified) else "failed"
        last = sources.commits[-1]
        whole = FullPass(
            start=sources.commits[0].tree,
            commit=last.name,
            tree=last.tree,
            charter=digest(sources.charter),
            rules_kept=kept,
            tests=tests,
            steps=tuple(steps),
            after=(in_order(sources.passes, last.name)[0] or [""])[-1],
        )
        self.keep(whole)
        return whole
