"""Runs a project by its record: at every point the record says what comes next.

The record is worked out again from its sources each time. The one that was kept is compared with
the sources as they were at that point, so an answer by the owner or a run that was cut off is no
difference. From there it moves on through whatever came later.
Plain code carries out what it can: work on a step, fix one that later work broke, and check
everything on the last commit. Everything else ends the run with a question for the owner. So does
any problem with the record, and it is never repaired in silence.

"Finished" is only ever said here, after a full pass over the last commit.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from facilitator.agents.turn import Decide
from facilitator.core.history import Choice
from facilitator.core.record import CHECK_ALL, Record, Sources, derive, next_action
from facilitator.core.session import (
    Prove,
    Report,
    Review,
    SessionLimits,
    StartAgent,
    Verify,
    run_plan,
)
from facilitator.core.store import RunChecks, Store, Suite
from facilitator.policy.charter import Charter
from facilitator.verify.step import Step
from facilitator.workspace.snapshots import Snapshots

# Fixes of one step before the owner is asked. Two steps can break each other forever.
MAX_FIXES = 2
ASK = "stop and ask the owner"


@dataclass(frozen=True)
class Ended:
    """How a run ended.

    "needs_owner" comes with the question. "stuck" and "blocked" are about the last step. In shadow
    mode the plan is followed in its own order, and the end is "steps_done" and never "finished".
    """

    outcome: Literal["finished", "needs_owner", "stuck", "blocked", "steps_done"]
    question: str = ""
    reports: tuple[Report, ...] = ()


def _broken(sources: Sources, id: str) -> str:
    """For the session: which requirements of a finished step the last full pass found broken."""
    last = sources.commits[-1].name
    step = sources.plan[id]
    failed = {
        ran.requirement
        for one in sources.passes.values()
        if one.commit == last
        for again in one.steps
        if again.step == id
        for ran in again.ran
        if ran.after in ("failed", "crashed")
    }
    lines = [f"- {item.id}: {item.text}" for item in step.requirements if item.id in failed]
    return (
        "\n\nThis step was finished before, and something later broke it. Mend it without breaking "
        "the later work. These no longer hold:\n" + "\n".join(lines)
    )


class _Follow:
    """What the record says at each point, with a trace in the history."""

    def __init__(
        self, charter: Charter | None, plan: Mapping[str, Step], snapshots: Snapshots, store: Store
    ) -> None:
        self._charter, self._plan, self._snapshots, self._store = charter, plan, snapshots, store

    def look(self) -> tuple[Sources, Record, str, list[str]]:
        """The sources, the record, the next action, and where the sources contradict each other."""
        sources, self._point = self._store.sources_and_point(
            self._charter, self._plan, self._snapshots
        )
        record, problems = derive(sources)
        return sources, record, next_action(record), problems

    def choose(self, *, acted: bool) -> tuple[Sources, Record, str, list[str]]:
        """Look, compare with the kept record, and write down what comes next."""
        sources, record, action, problems = self.look()
        problems = [*self._store.compare(sources), *problems]
        chose = ASK if problems else action
        ways = [f"{do} {id}" for id in self._plan for do in ("work on", "fix")]
        self._store.history.add(
            Choice(
                state={"record": record.model_dump(mode="json")},
                options=tuple(dict.fromkeys([*ways, CHECK_ALL, "finished", ASK, chose])),
                chose=chose,
                by="rules",
                reasons=tuple(problems),
                acted=acted,
            )
        )
        return sources, record, action, problems

    def keep(self) -> None:
        """Keep the record as it is now. Only once nothing was found wrong with it."""
        sources, record, _, problems = self.look()
        if not problems:
            self._store.keep_record(record, sources, self._point)


async def run_project(
    plan: Mapping[str, Step],
    work: Path,
    snapshots: Snapshots,
    start_agent: StartAgent,
    verify: Verify,
    decide: Decide,
    store: Store,
    run: RunChecks,
    limits: SessionLimits | None = None,
    *,
    suite: Suite | None,
    shadow: bool = True,
    charter: Charter | None = None,
    review: Review | None = None,
    prove: Prove | None = None,
) -> Ended:
    """Go on with a project until it is finished or needs the owner. `snapshots` must be started.

    `suite` runs the project's own tests in a full pass. Pass None only if it has none.

    In shadow mode the steps are done in the plan's order, whatever the record says. What it would
    have chosen after each one goes into the history, marked as not acted on.
    """
    with store.only_run():
        snapshots.recover()
        follow = _Follow(charter, plan, snapshots, store)
        reports: list[Report] = []

        async def session(steps: Sequence[Step], note: str = "") -> Report:
            def goes_on(step: Step) -> bool:
                """After each commit: whether the record agrees with the next step."""
                if shadow:
                    follow.choose(acted=False)
                    return True
                _, _, action, problems = follow.look()
                return not problems and action == f"work on {step.id}"

            report = await run_plan(
                steps, work, snapshots, start_agent, verify, decide, store, limits,
                shadow=shadow, charter=charter, review=review, prove=prove, note=note,
                goes_on=goes_on,
            )  # fmt: skip
            reports.append(report)
            return report

        if shadow:
            follow.choose(acted=False)
            report = await session(list(plan.values()))
            follow.choose(acted=False)
            return Ended(report.outcome, "", tuple(reports))

        fixes: Counter[str] = Counter()
        checked = ""  # The commit that the last full pass here was about.
        while True:
            sources, record, action, problems = follow.choose(acted=True)
            if problems:
                return Ended("needs_owner", "\n".join(problems), tuple(reports))
            follow.keep()
            do, _, id = action.rpartition(" ")
            if action == "finished":
                return Ended("finished", "", tuple(reports))
            if action == CHECK_ALL:
                if checked == record.last_commit:
                    why = "a full pass over the last commit did not settle what comes next"
                    return Ended("needs_owner", why, tuple(reports))
                checked = record.last_commit
                with TemporaryDirectory(prefix="facilitator-start-") as temp:
                    await store.check_everything(
                        charter, plan, snapshots, Path(temp, "start"), run, prove, suite=suite
                    )
            elif do == "work on":
                # One long session takes as many steps as the record allows, one after the other.
                status = {step.id: step.status for step in record.steps}
                ids = list(plan)
                steps = [plan[one] for one in ids[ids.index(id) :] if status[one] == "approved"]
                report = await session(steps)
                if report.outcome != "steps_done":
                    return Ended(report.outcome, _why(report), tuple(reports))
            elif do == "fix":
                if fixes[id] == MAX_FIXES:
                    why = f"{id} was fixed {MAX_FIXES} times and is broken again"
                    return Ended("needs_owner", why, tuple(reports))
                fixes[id] += 1
                report = await session([plan[id]], _broken(sources, id))
                if report.outcome != "steps_done":
                    return Ended(report.outcome, _why(report), tuple(reports))
            else:
                return Ended("needs_owner", action, tuple(reports))
            follow.keep()


def _why(report: Report) -> str:
    last = report.stops[-1]
    return "\n".join(
        [*filter(None, [last.question]), *last.rules.blocked, *last.rules.owner, *last.problems]
    )
