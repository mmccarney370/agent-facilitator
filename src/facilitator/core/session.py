"""Takes one long coding session through a plan, and verifies its work at every stop.

The session only ever receives text and edits files in its own folder. Everything that decides
whether it may go on happens here, outside its container, while the container is frozen.
"""

from __future__ import annotations

import re
import tempfile
import time
from collections.abc import Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

from facilitator.agents.base import AgentAdapter, MessageChunk
from facilitator.agents.process import AgentCommand
from facilitator.agents.turn import Decide, StoppedBy, TurnLimits, TurnResult, run_turn
from facilitator.verify.step import Step
from facilitator.verify.verdict import Verdict
from facilitator.workspace.snapshots import Snapshots, changed_lines, replace_contents


class SessionAdapter(AgentAdapter, Protocol):
    """An agent whose process can be held still."""

    @property
    def command(self) -> AgentCommand: ...


# Starts a new agent, with an empty memory, on the work folder.
StartAgent = Callable[[], AbstractAsyncContextManager[SessionAdapter]]
# Judges a step from the last verified files, a copy of the new ones, and the agent's claim.
Verify = Callable[[Step, Path, Path, bool], Awaitable[Verdict]]
Outcome = Literal["finished", "stuck"]


@dataclass(frozen=True)
class SessionLimits:
    turn: TurnLimits = field(default_factory=TurnLimits)
    changed_lines: int = 400
    # Stops on one step before a session counts as stuck.
    stops_per_step: int = 4
    # New sessions for one step before the owner is asked.
    restarts_per_step: int = 1


@dataclass(frozen=True)
class Stop:
    """What was seen and decided at one stop.

    The commit is set if the step was accepted. It is flagged if the verdict is "unproven".
    """

    step: int
    session: int
    stopped_by: StoppedBy
    ended: str
    changed_lines: int  # Since the last verified commit.
    moved: bool  # Whether any file changed since the stop before.
    verdict: Verdict
    seconds_worked: float
    seconds_verifying: float
    seconds_frozen: float  # Verifying, plus copying the files and committing them.
    commit: str | None = None


@dataclass(frozen=True)
class Report:
    outcome: Outcome
    stops: tuple[Stop, ...]

    @property
    def unproven(self) -> tuple[Stop, ...]:
        """Accepted steps that the owner still has to look at."""
        return tuple(s for s in self.stops if s.commit and s.verdict.state == "unproven")


_RULES = """

Work only on this step. You can stop at any time. When you do, your work is checked by someone \
else, whatever you say about it. End your last message with a line that is exactly \
"COMPLETE: yes" if every requirement is met, or "COMPLETE: no" if not."""


def _claims_done(turn: TurnResult) -> bool:
    said = "".join(event.text for event in turn.events if isinstance(event, MessageChunk))
    answers = re.findall(r"COMPLETE:\W*(yes|no)\b", said, re.IGNORECASE)
    return bool(answers) and answers[-1].lower() == "yes"


def _findings(verdict: Verdict) -> str:
    return "\n".join(f"{i}. {reason}" for i, reason in enumerate(verdict.reasons, 1))


def _feedback(stop: Stop) -> str:
    why = "" if stop.stopped_by == "agent" else "You were stopped at a limit, so this is a check. "
    return (
        f"{why}The step is not finished. These checks failed on your work:\n"
        f"{_findings(stop.verdict)}\n\nCarry on with the same step.{_RULES}"
    )


def _ask_for_tests(verdict: Verdict) -> str:
    return (
        "Nothing failed, but these requirements could not be shown to hold:\n"
        f"{_findings(verdict)}\n\nAdd a test to the project for each of them, and fix anything "
        f"the tests turn up. Do not change what already works.{_RULES}"
    )


def _summary(plan: Sequence[Step], number: int, stops: Sequence[Stop], shadow: bool) -> str:
    """For a new session. Built from our own records, never from what the old session said."""
    last = stops[-1]
    unproven = {stop.step for stop in Report("stuck", tuple(stops)).unproven}
    flagged = set() if shadow else unproven
    done = "- Nothing yet"
    if number:
        notes = [" (not fully tested)" if i in flagged else "" for i in range(number)]
        done = "\n".join(f"- {step.goal}{note}" for step, note in zip(plan, notes, strict=False))
    failed = (
        "\n\nAn earlier attempt at this step was thrown away. These checks failed on it:\n"
        + _findings(last.verdict)
        if last.commit is None and not shadow
        else ""
    )
    return (
        "You are taking over a piece of work. The files hold only work that was accepted.\n\n"
        f"Finished steps:\n{done}\n\nYour step:\n{plan[number].brief()}{failed}{_RULES}"
    )


def _stuck(stops: Sequence[Stop], limits: SessionLimits) -> bool:
    """`stops` are this session's stops on the current step."""
    if len(stops) >= limits.stops_per_step:
        return True
    if len(stops) < 2:
        return False
    before, last = stops[-2:]
    idle = not before.moved and not last.moved
    # A detail may hold a changing value, so compare only what failed.
    failed = [{reason.split(":")[0] for reason in stop.verdict.reasons} for stop in (before, last)]
    return idle or failed[0] == failed[1]


async def run_plan(
    plan: Sequence[Step],
    work: Path,
    snapshots: Snapshots,
    start_agent: StartAgent,
    verify: Verify,
    decide: Decide,
    limits: SessionLimits | None = None,
    *,
    shadow: bool = True,
) -> Report:
    """Run every step, or end early when the owner is needed. `snapshots` must be started.

    In shadow mode every stop is judged and recorded, but the verdict changes nothing and the
    session never hears of it. That is the default: a verifier may act on a project only after its
    false alarms there have been measured and the owner has agreed.
    """
    limits = limits or SessionLimits()
    stops: list[Stop] = []
    number = restarts = sessions = 0
    asked = False  # Whether this step was already sent back for missing tests.
    message = plan[0].brief() + _RULES

    while True:
        sessions += 1
        async with start_agent() as agent:
            session = await agent.new_session()
            recent: list[Stop] = []
            with tempfile.TemporaryDirectory(prefix="facilitator-stop-") as temp:
                copy, previous = Path(temp, "copy"), Path(temp, "previous")
                replace_contents(work, previous)

                def changed_too_much(previous: Path = previous) -> bool:
                    try:
                        return changed_lines(previous, work) > limits.changed_lines
                    except OSError:
                        return False  # A file moved while we looked. Look again next time.

                while True:
                    began = time.monotonic()
                    turn = await run_turn(
                        agent, session, message, decide, limits.turn, changed_too_much
                    )
                    # An agent that is gone has no container left to freeze.
                    gone = turn.killed or turn.ended.reason == "crashed"
                    stopped = time.monotonic()
                    async with nullcontext() if gone else agent.command.frozen():
                        replace_contents(work, copy)
                        checking = time.monotonic()
                        verdict = await verify(
                            plan[number], snapshots.verified, copy, _claims_done(turn)
                        )
                        checked = time.monotonic()
                        changed = changed_lines(snapshots.verified, copy)
                        moved = changed_lines(previous, copy) > 0
                        commit = None
                        if shadow:
                            # Only the agent's own stop ends a step here, whatever the verdict.
                            if turn.stopped_by == "agent" and not gone:
                                # No verdict here: the owner may read this before judging the work.
                                message = f"[shadow] {plan[number].goal}"
                                commit = snapshots.accept(copy, message)
                        elif verdict.state == "done":
                            commit = snapshots.accept(copy, plan[number].goal)
                        elif verdict.state == "unproven" and (asked or gone):
                            # Asked once already. Go on, but leave a mark that the owner can find.
                            message = f"[unproven] {plan[number].goal}\n\n{_findings(verdict)}"
                            commit = snapshots.accept(copy, message)
                    replace_contents(copy, previous)
                    stop = Stop(
                        number, sessions, turn.stopped_by, turn.ended.reason, changed, moved,
                        verdict, stopped - began, checked - checking, time.monotonic() - stopped,
                        commit,
                    )  # fmt: skip
                    stops.append(stop)
                    recent.append(stop)
                    if commit is not None:
                        number, restarts, recent, asked = number + 1, 0, [], False
                        if number == len(plan):
                            return Report("finished", tuple(stops))
                        message = f"Next step:\n{plan[number].brief()}{_RULES}"
                    elif shadow:
                        if len(recent) >= limits.stops_per_step:
                            break
                        message = (
                            f"You were stopped at a limit. Carry on with the same step.{_RULES}"
                        )
                    elif verdict.state == "unproven":
                        asked, message = True, _ask_for_tests(verdict)
                    elif _stuck(recent, limits):
                        break
                    else:
                        message = _feedback(stop)
                    if gone:
                        break
        # The agent is gone now, so nothing can write to the folder while it is put back.
        if stops[-1].commit is None:
            if restarts == limits.restarts_per_step:
                return Report("stuck", tuple(stops))
            restarts += 1
        snapshots.restore(work)
        message = _summary(plan, number, stops, shadow)
