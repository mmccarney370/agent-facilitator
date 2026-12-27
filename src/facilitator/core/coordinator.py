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

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from facilitator.agents.turn import Decide
from facilitator.core.control import Clock
from facilitator.core.history import Choice, TryEnded
from facilitator.core.record import (
    CHECK_ALL,
    MAX_TRIES,
    Recheck,
    Record,
    Sources,
    Tried,
    answers,
    derive,
    next_action,
    retries,
    state_of,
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
from facilitator.core.standing import Standing, look_of, rows_of, stands
from facilitator.core.store import RunChecks, Store, Suite
from facilitator.core.unchecked import Unchecked
from facilitator.policy.charter import Charter
from facilitator.policy.proposal import Proposal
from facilitator.verify.step import Step, digest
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


def _changed(old: str | None) -> str:
    """For the session: the files hold work on another version of its step. `old` is that text."""
    was = ""
    if old:
        then = json.loads(old)
        needs = "".join(f"\n- {one['text']}" for one in then["requirements"])
        was = f" It asked for this then:\n{then['goal']}{needs}"
    return (
        "\n\nThis step was built before, and the owner has changed it since. The files hold the "
        "work on its earlier version. Only what it says now counts, so change that work to fit "
        f"it.{was}"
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

    def standing(self) -> Standing:
        looks = [
            look
            for entry in self._store.history.read()
            if isinstance(entry.body, Choice) and (look := look_of(entry.body.state))
        ]
        return stands(self._plan, rows_of(self._snapshots.commits(), self._store.results()), looks)

    def looked(self, id: str, recheck: Recheck, since: Sequence[str]) -> None:
        """Write down what the verifier says about a step that was built before others changed.

        It takes the place of the verdict that the step had, and the owner judges it once more.
        """
        step, last = self._plan[id], self._snapshots.commits()[-1][0]
        older = recheck.older.model_dump(mode="json") if recheck.older else None
        state = {
            "id": id, "text": digest(step.text()), "brief": step.brief(), "commit": last,
            "again": list(since), "recheck": recheck.model_dump(mode="json"),
            "verdict": {"state": state_of(step, recheck), "evidence": {"older": older}},
        }  # fmt: skip
        chose = f"look at {id} again"
        self._store.history.add(
            Choice(state=state, options=(chose,), chose=chose, by="rules", acted=False)
        )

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
    clock: Clock | None = None,
    unchecked: Unchecked | None = None,
) -> Ended:
    """Go on with a project until it is finished or needs the owner. `snapshots` must be started.

    `suite` runs the project's own tests in a full pass. Pass None only if it has none. `again` asks
    the second solutions and older tests of each step in a full pass. Without it nothing is done.
    `note` is for the first session: what the owner answered since the last run. `clock` counts the
    agent's time and ours apart. `unchecked` keeps finished work through a cut-off.

    In shadow mode the steps are done in the plan's order, whatever the record says. What it would
    have chosen after each one goes into the history, marked as not acted on. A step whose present
    version is not built is done, also if an older version is. Steps that were built before one in
    front of them changed are looked at again at the end, with their own checks.
    """
    with store.only_run():
        snapshots.recover()
        follow = _Follow(charter, plan, snapshots, store)
        reports: list[Report] = []

        async def session(
            steps: Sequence[Step], note: str = "", better: bool = False, start: Path | None = None,
            more: Mapping[str, str] | None = None,
        ) -> Report:  # fmt: skip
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
                goes_on=goes_on, better_only=better, judged_from=start, more=more,
                clock=clock, unchecked=unchecked,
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
            # Verdicts change nothing here, so a step that was committed is not done again, unless
            # it says something else by now.
            now = follow.standing()
            if left := [step for id, step in plan.items() if id not in now.built]:
                changed = {
                    id: _changed(store.signed(row.result.text)) for id, row in now.older.items()
                }
                report = await session(left, note, more=changed)
                follow.choose(acted=False)
                if report.outcome != "steps_done":
                    # Without what the verifier found: the owner may still judge this work unseen.
                    return Ended(report.outcome, _why(report, verdict=False), tuple(reports))
                now = follow.standing()
            for id, since in now.again.items():
                if clock:
                    clock.next_step()  # Nothing is committed here, so nothing else would say so.
                result = now.built[id].result
                seen = await store.look_again(plan[id], result, snapshots, run, again)
                follow.looked(id, seen, since)
            return Ended("steps_done", "", tuple(reports))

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
