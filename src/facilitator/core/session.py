"""Takes one long coding session through a plan, and verifies its work at every stop.

The session only ever receives text and edits files in its own folder. Everything that decides
whether it may go on happens here, outside its container, while the container is frozen.
"""

from __future__ import annotations

import json
import re
import tempfile
from collections.abc import Awaitable, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from facilitator import pause
from facilitator.agents.base import (
    AgentAdapter,
    MessageChunk,
    PermissionOutcome,
    PermissionRequested,
    ToolCall,
    ToolCallStarted,
    ToolCallUpdated,
)
from facilitator.agents.process import AgentCommand
from facilitator.agents.turn import Decide, StoppedBy, TurnLimits, TurnResult, run_turn
from facilitator.core.control import Clock
from facilitator.core.history import Choice
from facilitator.core.message import Lines, write
from facilitator.core.record import Result
from facilitator.core.store import Store, charter_text
from facilitator.core.unchecked import Seen, Unchecked
from facilitator.policy.charter import Charter, Findings
from facilitator.policy.proposal import Proposal, allowed
from facilitator.verify.hiding import hiding
from facilitator.verify.step import Step, digest, named
from facilitator.verify.stop import Evidence, Judged, conclude
from facilitator.verify.verdict import State, Verdict, settle
from facilitator.workspace.snapshots import (
    Snapshots,
    changed_files,
    changed_lines,
    replace_contents,
)


class SessionAdapter(AgentAdapter, Protocol):
    """An agent whose process can be held still."""

    @property
    def command(self) -> AgentCommand: ...


# Starts a new agent, with an empty memory, on the work folder.
StartAgent = Callable[[], AbstractAsyncContextManager[SessionAdapter]]
# Judges a step from the last verified files, a copy of the new ones, and the agent's claim.
Verify = Callable[[Step, Path, Path, bool], Awaitable[Verdict]]
# Reads a change against the charter's judged rules: the last verified files, then the new ones.
Review = Callable[[Path, Path], Awaitable[tuple[str, ...]]]
# Runs the charter's probes on the same two folders. Gives what broke, and what was already broken.
Prove = Callable[[Path, Path], Awaitable[tuple[tuple[str, ...], tuple[str, ...]]]]
# "blocked": the session changed something that is never its to change, and that was thrown away.
# "needs_owner": the owner must decide. The change is left in the work folder, uncommitted.
# "no_better": with `better_only`, the work was not proven, and was thrown away.
Outcome = Literal["steps_done", "stuck", "blocked", "needs_owner", "no_better"]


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
    rules: Findings = field(default_factory=Findings)  # What broke the project's standing rules.
    question: str = ""  # What the session said it needs the owner for.
    notes: tuple[str, ...] = ()  # A reviewer's reading of the judged rules. For the owner only.
    asks: tuple[Proposal, ...] = ()  # What the owner has to allow before this can be kept.
    refused: tuple[str, ...] = ()  # Commands that the session wanted to run and could not.

    # The verdict stays the verifier's own, so that its record counts only what it found itself.
    @property
    def state(self) -> State:
        return "not_done" if self.rules.broken or self.rules.hides else self.verdict.state

    @property
    def problems(self) -> tuple[str, ...]:
        rules = self.rules.hides + self.rules.broken
        if rules and self.verdict.state != "not_done":
            return rules
        return rules + self.verdict.reasons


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


def _rules(charter: Charter | None) -> str:
    if charter is None:
        return _RULES
    return (
        f"\n\nThe project's standing rules:\n{charter.brief()}\n\n"
        "If the step needs a change that only "
        "the owner can approve, do not make it. End your turn with a line that starts with "
        f'"NEEDS OWNER:" and says what you need.{_RULES}'
    )


def _said(turn: TurnResult) -> str:
    return "".join(event.text for event in turn.events if isinstance(event, MessageChunk))


def _question(turn: TurnResult) -> str:
    asked = re.findall(r"^\W*NEEDS OWNER:\W*(.+)$", _said(turn), re.MULTILINE)
    return asked[-1].strip() if asked else ""


def _tried(turn: TurnResult, charter: Charter) -> tuple[str, ...]:
    """Commands that only the owner may run, and that the session tried to run."""
    calls = [
        event.call
        for event in turn.events
        if isinstance(event, ToolCallStarted | ToolCallUpdated | PermissionRequested)
    ]
    tried = {call.id: call.title for call in calls if charter.only_owner_runs(call)}
    return tuple(f"tried to run what only the owner may run: {t[:120]}" for t in tried.values())


def _refused(turn: TurnResult, charter: Charter) -> tuple[str, ...]:
    """Commands that the session asked for and did not get, with the reason if there is a rule."""
    found = []
    for call, outcome in turn.permissions:
        if outcome == "deny" and call.kind == "execute":
            why = charter.refuses(call)
            found.append(f"{call.title[:200]}{f' ({why})' if why else ''}")
    return tuple(found)


def _seen(turn: TurnResult, charter: Charter | None, seconds: float) -> Seen:
    return Seen(
        stopped_by=turn.stopped_by,
        ended=turn.ended.reason,
        gone=turn.killed or turn.ended.reason == "crashed",
        claims_done=_claims_done(turn),
        question=_question(turn) if charter else "",
        tried=_tried(turn, charter) if charter else (),
        refused=_refused(turn, charter) if charter else (),
        seconds=seconds,
    )


def _asks(step: Step, verdict: Verdict, found: Findings, shadow: bool) -> tuple[Proposal, ...]:
    """What to ask the owner about. An older test only once nothing else is known to be wrong.

    In shadow mode the session does not hear what is wrong, so it could never get that far.
    """
    tests = verdict.asks if isinstance(verdict, Judged) else ()
    if not shadow and settle(step, [one.ran for one in verdict.checks]) == "not_done":
        tests = ()
    return (*found.asks, *tests)


def _claims_done(turn: TurnResult) -> bool:
    answers = re.findall(r"COMPLETE:\W*(yes|no)\b", _said(turn), re.IGNORECASE)
    return bool(answers) and answers[-1].lower() == "yes"


def _findings(reasons: Sequence[str]) -> str:
    return "\n".join(f"{i}. {reason}" for i, reason in enumerate(reasons, 1))


def _feedback(stop: Stop) -> str:
    why = "" if stop.stopped_by == "agent" else "You were stopped at a limit, so this is a check. "
    return (
        f"{why}The step is not finished. These checks failed on your work:\n"
        f"{_findings(stop.problems)}\n\nCarry on with the same step.{_RULES}"
    )


def _hidden(stop: Stop) -> str:
    """Said in shadow mode too. It is about file names, and tells nothing of the verdict."""
    return (
        "The step cannot be kept like this, because of the name of a file:\n"
        f"{_findings(stop.rules.hides)}\n\nCarry on with the same step.{_RULES}"
    )


def _as_state(stop: Stop) -> dict[str, Any]:
    """A stop for the history, without the texts of its evidence. Those are in the store."""
    if isinstance(stop.verdict, Judged):
        evidence = replace(stop.verdict.evidence, texts={})
        stop = replace(stop, verdict=replace(stop.verdict, evidence=evidence))
    found: dict[str, Any] = json.loads(json.dumps(asdict(stop), default=_plain))
    return found


def _ask_for_tests(verdict: Verdict) -> str:
    return (
        "Nothing failed, but these requirements could not be shown to hold:\n"
        f"{_findings(verdict.reasons)}\n\n"
        "Add a test to the project for each of them, and fix anything "
        f"the tests turn up. Do not change what already works.{_RULES}"
    )


def _summary(
    plan: Sequence[Step], number: int, stops: Sequence[Stop], shadow: bool, brief: str, rules: str
) -> str:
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
        + _findings(last.problems)
        if last.commit is None and not shadow
        else ""
    )
    if last.commit is None and shadow and last.rules.hides:
        failed = (
            "\n\nAn earlier attempt at this step was thrown away, because of the name of a file:\n"
            + _findings(last.rules.hides)
        )
    return (
        "You are taking over a piece of work. The files hold only work that was accepted.\n\n"
        f"Finished steps:\n{done}\n\nYour step:\n{brief}"
        f"{failed}{rules}"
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
    failed = [{reason.split(":")[0] for reason in stop.problems} for stop in (before, last)]
    return idle or failed[0] == failed[1]


def _plain(value: object) -> object:
    return value.model_dump() if isinstance(value, BaseModel) else str(value)


OPTIONS = (
    "go on",
    "go on, marked unproven",
    "ask for tests",
    "send it back",
    "restart",
    "ask the owner",
    "stop and throw away",
)


def _choose(
    stop: Stop,
    ending: Outcome | None,
    asked: bool,
    gone: bool,
    recent: Sequence[Stop],
    limits: SessionLimits,
    restarts: int,
) -> str:
    """What the rules make of a stop, whether or not they may act on it."""
    if ending is not None:
        return "ask the owner" if ending == "needs_owner" else "stop and throw away"
    if stop.state == "done":
        return "go on"
    if stop.state == "unproven":
        return "go on, marked unproven" if asked or gone else "ask for tests"
    if _stuck(recent, limits) or gone:
        return "ask the owner" if restarts == limits.restarts_per_step else "restart"
    return "send it back"


_LOST_TO_A_PAUSE = (
    "Your last request did not get through, for a reason outside your work: the computer was "
    "needed for other work for a while, or the model's reply could not be read. Nothing is wrong, "
    "and nothing of yours was lost. Go on where you were."
)


async def _unpaused(
    agent: AgentAdapter,
    session: str,
    message: str,
    may: Decide,
    limits: TurnLimits,
    must_stop: Callable[[], bool],
) -> TurnResult:
    """A turn, asked again if a pause of quiet mode broke it. That is never the agent's failure.

    An agent can give up a request that waited at the gate for a long time, and end its turn with
    an error. Such an end is no stop of its own, so it is not checked and not counted.
    """
    while True:
        before = pause.count()
        turn = await run_turn(agent, session, message, may, limits, must_stop)
        broken = turn.ended.reason == "error" and turn.stopped_by == "agent" and not turn.killed
        if not broken or pause.count() == before:
            return turn
        message = _LOST_TO_A_PAUSE


async def run_plan(
    plan: Sequence[Step],
    work: Path,
    snapshots: Snapshots,
    start_agent: StartAgent,
    verify: Verify,
    decide: Decide,
    store: Store,
    limits: SessionLimits | None = None,
    *,
    shadow: bool = True,
    charter: Charter | None = None,
    review: Review | None = None,
    prove: Prove | None = None,
    note: str = "",
    more: Mapping[str, str] | None = None,
    goes_on: Callable[[Step], bool] | None = None,
    better_only: bool = False,
    judged_from: Path | None = None,
    clock: Clock | None = None,
    unchecked: Unchecked | None = None,
) -> Report:
    """Run every step, or end early when the owner is needed. `snapshots` must be started.

    In shadow mode every stop is judged and recorded, but the verdict changes nothing and the
    session never hears of it. That is the default: a verifier may act on a project only after its
    false alarms there have been measured and the owner has agreed.

    Every choice goes into the history of `store`, also in shadow mode, where it says what would
    have been done. A run whose choices cannot be recorded fails, because they cannot be made again
    later. The commits carry the evidence for them. The outcome is "steps_done" and not "finished",
    because only a full pass over the last commit can show that.

    `note` is added to the first message. `more` is what else a session is told about single steps,
    by their id. `goes_on` is asked before each further step, after the last one was committed. If
    it says no, the run ends there with "steps_done".

    `better_only` is for another try at work that was committed unproven. Only a change that is
    proven is committed. Passing new checks with the same files is no better.

    `judged_from` holds the files that the checks of the first step must fail on, if those are not
    the last verified ones. Mending a step needs the files from before it was built.

    `clock` is told when it is the agent's turn. `unchecked` keeps finished work until its check is
    over. If a run was cut off in between, the next one begins with that check, and the agent has
    nothing to do again.

    What the charter blocks or keeps for the owner ends the run in shadow mode too, because no
    model decides it. Its other rules are findings about the work, and those follow the mode.
    """
    if charter is not None and charter.probes() and prove is None:
        raise ValueError("the charter has probes, and nothing was given to run them")

    def may(call: ToolCall) -> PermissionOutcome:
        if charter is not None:
            if charter.only_owner_runs(call) or charter.refuses(call):
                return "deny"
            if charter.commands is not None and call.kind == "execute":
                return "allow"
        return decide(call)

    def dependencies() -> list[str]:
        """Those that the owner allowed since the charter was signed."""
        answered = store.history.decisions().answered
        return [one.name for one in allowed(answered, "dependency")]

    plan = tuple(named(plan).values())

    def accept(files: Path, step: Step, message: str, stopped: Verdict, kept: bool) -> str:
        """Commit the work together with the evidence for it."""

        evidence = stopped.evidence if isinstance(stopped, Judged) else Evidence()
        ran = store.keep_checks(stopped.checks)
        state = conclude(step, ran, evidence.second, evidence.older)
        if stopped.state != "done" and state == "done":
            # The record would call it done. Whatever held it back has to be kept as evidence.
            raise RuntimeError(f"{step.id} was held back, and the kept evidence does not show why")

        def signed(tree: str) -> str:
            result = Result(
                step=step.id,
                text=digest(step.text()),
                charter=digest(charter_text(charter)),
                rules_kept=kept,
                tree=tree,
                ran=ran,
                second=evidence.second,
                older=evidence.older,
            )
            return write(message, Lines(step.id, store.keep(result), store.history.head()))

        return snapshots.accept(files, signed)

    rules = _rules(charter)
    limits = limits or SessionLimits()
    stops: list[Stop] = []
    number = restarts = sessions = 0
    asked = False  # Whether this step was already sent back for missing tests.

    def about(number: int) -> str:
        return plan[number].brief() + (more or {}).get(plan[number].id, "")

    message = about(0) + note + rules
    waits = unchecked.put_back(plan[0], snapshots.head(), work) if unchecked else None

    while True:
        sessions += 1
        ending: Outcome | None = None
        async with start_agent() as agent:
            session = await agent.new_session()
            recent: list[Stop] = []
            with tempfile.TemporaryDirectory(prefix="facilitator-stop-") as temp:
                copy, previous = Path(temp, "copy"), Path(temp, "previous")
                replace_contents(work, previous)

                def must_stop(previous: Path = previous) -> bool:
                    try:
                        if charter is not None:
                            approved = plan[number].approved  # noqa: B023 - the current step
                            if any(charter.off_limits(snapshots.verified, work, approved)):
                                return True
                        return changed_lines(previous, work) > limits.changed_lines
                    except OSError:
                        return False  # A file moved while we looked. Look again next time.

                while True:
                    began = pause.now()
                    told, resumed = message, waits is not None
                    if waits is not None:
                        (told, seen), waits = waits, None
                    else:
                        with clock.agents_turn() if clock else nullcontext():
                            turn = await _unpaused(
                                agent, session, message, may, limits.turn, must_stop
                            )
                        seen = _seen(turn, charter, pause.now() - began)
                    # An agent that is gone has no container left to freeze.
                    own, gone = seen.own, seen.gone
                    stopped = pause.now()
                    async with nullcontext() if gone else agent.command.frozen():
                        replace_contents(work, copy)
                        if unchecked and own and not resumed:
                            unchecked.keep(copy, plan[number], snapshots.head(), told, seen)
                        checking = pause.now()
                        start = judged_from if judged_from and number == 0 else snapshots.verified
                        verdict = await verify(plan[number], start, copy, seen.claims_done)
                        checked = pause.now()
                        if isinstance(verdict, Judged):  # The history only names these texts.
                            store.keep_evidence(verdict.evidence)
                        found = Findings()
                        if charter is not None:
                            found = charter.inspect(snapshots.verified, copy, plan[number].approved)
                            asks = charter.new_dependencies(
                                snapshots.verified, copy, plan[number].id, dependencies()
                            )
                            found = replace(found, owner=found.owner + seen.tried, asks=asks)
                        if prove is not None:
                            broke, already = await prove(snapshots.verified, copy)
                            found = replace(found, blocked=found.blocked + broke, already=already)
                        found = replace(found, hides=hiding(snapshots.verified, copy))
                        question = seen.question
                        # Work that was cut off may name what it has not written yet.
                        asks = _asks(plan[number], verdict, found, shadow) if own else ()
                        if found.blocked:
                            ending = "blocked"
                        elif found.owner or question or (asks and not found.hides):
                            ending = "needs_owner"
                        notes = await review(snapshots.verified, copy) if review else ()
                        state = "not_done" if found.broken or found.hides else verdict.state
                        changed = changed_lines(snapshots.verified, copy)
                        moved = changed_lines(previous, copy) > 0
                        commit = None
                        if ending is not None:
                            pass  # The run ends here, and nothing is committed.
                        elif shadow:
                            # Only the agent's own stop ends a step here, whatever the verdict.
                            # A file that hides another is held back here too: no model says so.
                            if own and not found.hides:
                                # No verdict here: the owner may read this before judging the work.
                                message = f"[shadow] {plan[number].goal}"
                                commit = accept(
                                    copy, plan[number], message, verdict, not found.broken
                                )
                        elif better_only and (
                            (state == "done" and not changed_files(snapshots.verified, copy))
                            or (state == "unproven" and (asked or gone))
                        ):
                            ending = "no_better"
                        elif state == "done":
                            commit = accept(
                                copy, plan[number], plan[number].goal, verdict, not found.broken
                            )
                        elif state == "unproven" and (asked or gone):
                            # Asked once already. Go on, but leave a mark that the owner can find.
                            message = (
                                f"[unproven] {plan[number].goal}\n\n{_findings(verdict.reasons)}"
                            )
                            commit = accept(copy, plan[number], message, verdict, not found.broken)
                    replace_contents(copy, previous)
                    stop = Stop(
                        number, sessions, seen.stopped_by, seen.ended, changed, moved,
                        verdict, seen.seconds, checked - checking, pause.now() - stopped,
                        commit, found, question, notes, asks,
                        seen.refused,
                    )  # fmt: skip
                    stops.append(stop)
                    recent.append(stop)
                    chose = _choose(stop, ending, asked, gone, recent, limits, restarts)
                    store.history.add(
                        Choice(
                            # Two steps can have the same words, so the step and its version too.
                            state={
                                "id": plan[number].id,
                                "text": digest(plan[number].text()),
                                "brief": plan[number].brief(),
                                "told": told,
                            }
                            | _as_state(stop),
                            options=OPTIONS,
                            chose=chose,
                            by="rules",
                            reasons=found.blocked
                            + found.owner
                            + tuple(f"{one.about}: {one.name}" for one in asks)
                            + stop.problems,
                            # The charter's stops hold in shadow mode too.
                            acted=not shadow or ending is not None or bool(found.hides),
                        )
                    )
                    if unchecked:
                        unchecked.drop()  # It is checked, whatever came of it.
                    if ending is not None:
                        break
                    if commit is not None:
                        number, restarts, recent, asked = number + 1, 0, [], False
                        if number == len(plan) or (goes_on and not goes_on(plan[number])):
                            return Report("steps_done", tuple(stops))
                        message = f"Next step:\n{about(number)}{rules}"
                    elif shadow:
                        if len(recent) >= limits.stops_per_step:
                            break
                        message = (
                            f"You were stopped at a limit. Carry on with the same step.{_RULES}"
                        )
                        if found.hides:
                            message = _hidden(stop)
                    elif state == "unproven":
                        asked, message = True, _ask_for_tests(verdict)
                    elif _stuck(recent, limits):
                        break
                    else:
                        message = _feedback(stop)
                    if resumed and commit is None:
                        # Nobody has told this session yet what the step is.
                        there = "The files hold work on this step already."
                        message = f"{about(number)}\n\n{there}\n\n{message}"
                    if gone:
                        break
        # The agent is gone now, so nothing can write to the folder while it is put back.
        if ending is not None:
            if ending != "needs_owner":
                snapshots.restore(work)
            return Report(ending, tuple(stops))
        if stops[-1].commit is None:
            if restarts == limits.restarts_per_step:
                return Report("stuck", tuple(stops))
            restarts += 1
        snapshots.restore(work)
        told = (note if number == 0 else "") + rules
        message = _summary(plan, number, stops, shadow, about(number), told)
