"""Keeps the evidence of one project, and runs a full pass over its last commit."""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from facilitator.core.history import Broken, History
from facilitator.core.message import read
from facilitator.core.record import FullPass, Recheck, Record, Result, Sources, derive, read_commits
from facilitator.policy.charter import Charter
from facilitator.verify.evidence import CheckResult, Files, RequirementCheck
from facilitator.verify.step import Step, digest
from facilitator.verify.verdict import Checked, Ran, ending
from facilitator.workspace.snapshots import Snapshots

RunChecks = Callable[[Path, Sequence[RequirementCheck]], Awaitable[Sequence[CheckResult]]]
# Whether the project's own tests pass on these files.
Suite = Callable[[Path], Awaitable[bool]]
Prove = Callable[[Path, Path], Awaitable[tuple[tuple[str, ...], tuple[str, ...]]]]


def charter_text(charter: Charter | None) -> str:
    return charter.model_dump_json() if charter else "no charter"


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

    def keep(self, one: Result | FullPass) -> str:
        kind = "results" if isinstance(one, Result) else "passes"
        return self._keep(kind, one.name(), one.model_dump_json())

    def keep_record(self, record: Record) -> None:
        self._keep("record", "record.json", record.model_dump_json())

    def record(self) -> str | None:
        """The record as it was kept, or None if there is none yet."""
        return self._all("record").get("record.json")

    def sources(
        self, charter: Charter | None, plan: Mapping[str, Step], snapshots: Snapshots
    ) -> Sources:
        """Everything the record is worked out from. It fails if entries of the history are gone."""
        results = {
            name: Result.model_validate_json(text) for name, text in self._all("results").items()
        }
        passes = {
            name: FullPass.model_validate_json(text) for name, text in self._all("passes").items()
        }
        commits = read_commits(snapshots, results)
        seen = {read(commit.message).history for commit in commits} - {""}
        decisions = self.history.decisions(seen)
        return Sources(charter_text(charter), plan, decisions, commits, results, passes)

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
    ) -> FullPass:
        """Run every finished step's checks, the charter's rules and the project's own tests on the
        last commit, and keep it. Without a `suite` it says that the project has no tests.

        `start` is an empty folder, for the files as they were before any step.
        """
        if charter is not None and charter.probes() and prove is None:
            raise ValueError("the charter has probes, and nothing was given to run them")
        sources = self.sources(charter, plan, snapshots)
        record, _ = derive(sources)
        codes = self._all("checks")
        steps = []
        for step in record.steps:
            if step.status not in ("done", "unproven", "outdated", "failing"):
                continue
            before = sources.results[step.result].ran
            for one in before:
                if digest(codes.get(one.check, "")) != one.check:
                    raise Broken(f"the code of a check of {step.id} is gone or was changed")
            checks = [RequirementCheck(one.requirement, codes[one.check]) for one in before]
            found = await run(snapshots.verified, checks) if checks else ()
            ran = tuple(
                one.model_copy(update={"after": ending(result)})
                for one, result in zip(before, found, strict=True)
            )
            steps.append(Recheck(step=step.id, text=step.text, ran=ran))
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
        )
        self.keep(whole)
        return whole
