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
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from facilitator.agents.turn import Decide
from facilitator.core.history import Choice, TryEnded
from facilitator.core.message import read
from facilitator.core.record import (
    CHECK_ALL,
    MAX_TRIES,
    Record,
    Sources,
    Tried,
    answers,
    derive,
    next_action,
    retries,
    tree_before,
)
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
from facilitator.policy.proposal import Proposal
from facilitator.verify.step import Step
from facilitator.verify.stop import Again, held_back
from facilitator.verify.verdict import settle
from facilitator.workspace.snapshots import Snapshots

ASK = "stop and ask the owner"


@dataclass(frozen=True)
class Ended:
    """How a run ended.

    "needs_owner" comes with the question. "stuck" and "blocked" are about the last step. In shadow
    mode the plan is followed in its own order, and the end is "steps_done" and never "finished".
    """

    outcome: Literal["finished", "needs_owner", "stuck", "blocked", "steps_done", "no_better"]
    question: str = ""
    reports: tuple[Report, ...] = ()


def _broken(sources: Sources, id: str) -> str:
    """For the session: which requirements of a finished step the last full pass found broken."""
    last = sources.commits[-1].name
    step = sources.plan[id]
    seen = [
        again
        for one in sources.passes.values()
        if one.commit == last
        for again in one.steps
        if again.step == id
    ]
    failed = {
        ran.requirement for one in seen for ran in one.ran if ran.after in ("failed", "crashed")
    }
    lines = [f"- {item.id}: {item.text}" for item in step.requirements if item.id in failed]
    # The tests from before the step, even if a session has changed them since.
    lines += [
        f"- {held_back(one.second, one.older)[0]}"
        for one in seen
        if one.older and one.older.state == "failed"
    ]
    return (
        "\n\nThis step was finished before, and something later broke it. Mend it without breaking "
        "the later work. These no longer hold:\n" + "\n".join(lines)
    )


def _again(sources: Sources, record: Record, id: str) -> tuple[Tried, str]:
    """The try that the owner asked for, and what the session is told about it."""
    said = answers(sources, id, record.full_pass)
    step = sources.plan[id]
    seen = next(one for one in sources.passes[record.full_pass].steps if one.step == id)
    open_ = [
        f"- {item.id}: {item.text}"
        for item in step.requirements
        if settle(replace(step, requirements=(item,)), seen.ran) != "done"
    ]
    open_ += [f"- {why}" for why in held_back(seen.second, seen.older)]
    note = f"\n\nThe owner adds:\n{said[-1].note}" if said[-1].note else ""
    return Tried(step=id, digest=record.full_pass, answer=retries(said)), (
        "\n\nThis step was done before, and the files hold that work. Nothing showed it to be "
        "wrong, but these could not be shown to hold:\n"
        + "\n".join(open_)
        + "\nMend what is wrong, and "
        f"add a test to the project for each of them.{note}"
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
        ways = [f"{do} {id}" for id in self._plan for do in ("work on", "fix", "try again on")]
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
    again: Again | None,
    shadow: bool = True,
    charter: Charter | None = None,
    review: Review | None = None,
    prove: Prove | None = None,
    note: str = "",
) -> Ended:
    """Go on with a project until it is finished or needs the owner. `snapshots` must be started.

    `suite` runs the project's own tests in a full pass. Pass None only if it has none. `again` asks
    the second solutions and older tests of each step in a full pass. Without it nothing is done.
    `note` is for the first session: what the owner answered since the last run.

    In shadow mode the steps are done in the plan's order, whatever the record says. What it would
    have chosen after each one goes into the history, marked as not acted on.
    """
    with store.only_run():
        snapshots.recover()
        follow = _Follow(charter, plan, snapshots, store)
        reports: list[Report] = []

        async def session(
            steps: Sequence[Step], note: str = "", better: bool = False, start: Path | None = None
        ) -> Report:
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
                goes_on=goes_on, better_only=better, judged_from=start,
            )  # fmt: skip
            reports.append(report)
            return report

        async def mend(id: str, note: str, sources: Sources, better: bool = False) -> Report:
            with TemporaryDirectory(prefix="facilitator-before-") as temp:
                start = Path(temp)
                snapshots.write_tree(tree_before(sources, id), start)
                return await session([plan[id]], note, better, start)

        if shadow:
            follow.choose(acted=False)
            # Verdicts change nothing here, so a step that was committed is not done again.
            built = {read(message).step for _, _, message in snapshots.commits()}
            left = [step for id, step in plan.items() if id not in built]
            if not left:
                return Ended("steps_done")
            report = await session(left, note)
            follow.choose(acted=False)
            # Without what the verifier found: the owner may still judge this work unseen.
            return Ended(report.outcome, _why(report, verdict=False), tuple(reports))

        tries: Counter[str] = Counter()  # Of mending each step, in this run.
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
                        charter,
                        plan,
                        snapshots,
                        Path(temp, "start"),
                        run,
                        prove,
                        suite=suite,
                        again=again,
                    )
            elif do == "work on":
                # One long session takes as many steps as the record allows, one after the other.
                status = {step.id: step.status for step in record.steps}
                ids = list(plan)
                steps = [plan[one] for one in ids[ids.index(id) :] if status[one] == "approved"]
                report = await session(steps, note)
                note = ""
                if report.outcome != "steps_done":
                    return Ended(report.outcome, _why(report), tuple(reports))
            elif do == "fix":
                if tries[id] == MAX_TRIES:
                    why = f"{id} was fixed {MAX_TRIES} times and is broken again"
                    return Ended("needs_owner", why, tuple(reports))
                tries[id] += 1
                report = await mend(id, _broken(sources, id), sources)
                if report.outcome != "steps_done":
                    return Ended(report.outcome, _why(report), tuple(reports))
            elif do == "try again on":
                if tries[id] == MAX_TRIES:
                    why = f"{id} was mended {MAX_TRIES} times in this run and is still unproven"
                    return Ended("needs_owner", why, tuple(reports))
                tries[id] += 1
                tried, told = _again(sources, record, id)
                report = await mend(id, told, sources, better=True)
                if report.outcome != "steps_done":
                    # The unproven commit stays, and the record knows that this try was used.
                    store.history.add(TryEnded(tried=tried, ended=report.outcome))
                    if report.outcome in ("blocked", "needs_owner"):
                        return Ended(report.outcome, _why(report), tuple(reports))
                    snapshots.restore(work)
            else:
                more = ", or to try again" if action.endswith(" unproven") else ""
                return Ended("needs_owner", action + more, tuple(reports))
            follow.keep()


def needs(one: Proposal) -> str:
    return f"{one.step} needs your answer about this {one.about}: {one.name}"


def _why(report: Report, verdict: bool = True) -> str:
    if report.outcome == "steps_done":
        return ""
    last = report.stops[-1]
    asks = [needs(one) for one in last.asks]
    found = [*filter(None, [last.question]), *last.rules.blocked, *last.rules.owner, *asks]
    return "\n".join([*found, *last.problems] if verdict else found)
