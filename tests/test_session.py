import asyncio
import subprocess
from collections.abc import AsyncGenerator, AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from facilitator.agents.base import (
    AgentCapabilities,
    AgentEvent,
    AgentProfile,
    MessageChunk,
    PermissionOutcome,
    PermissionRequested,
    ThoughtChunk,
    ToolCall,
    ToolCallStarted,
    TurnEnded,
)
from facilitator.agents.process import AgentCommand
from facilitator.agents.turn import Decide, TurnLimits
from facilitator.core.history import Choice
from facilitator.core.message import read
from facilitator.core.session import Prove, Report, SessionLimits, _asks, run_plan
from facilitator.core.store import Store
from facilitator.policy.charter import Area, Charter, Findings, Forbidden, Probe
from facilitator.policy.proposal import Proposal
from facilitator.testing.needs import image_exists
from facilitator.verify.step import Requirement, Step
from facilitator.verify.stop import Judged
from facilitator.verify.verdict import Checked, Ran, Verdict
from facilitator.workspace.sandbox import Sandbox
from facilitator.workspace.snapshots import Snapshots

MARKED = "go on, marked unproven"
PLAN = [Step(name, (Requirement("R1", f"{name}.txt says good"),)) for name in ("one", "two")]
# What the agent does in one turn: file name to text. None means it crashes afterwards.
Turn = Mapping[str, str | None] | None


class Scripted:
    """Plays the same list of turns in order, across all sessions."""

    def __init__(self, work: Path, turns: list[Turn], chatty: bool = False) -> None:
        self.work, self.turns, self.chatty = work, turns, chatty
        self.calls: list[AgentEvent] = []
        self.answers: list[PermissionOutcome] = []
        self.prompts: list[tuple[int, str]] = []
        self.started = 0
        self.is_frozen = self.cancelled = False
        self.command = AgentCommand([], {}, "", frozen=self._frozen)
        self.profile = AgentProfile(
            name="scripted", version="1", protocol_version=1, capabilities=AgentCapabilities()
        )

    @asynccontextmanager
    async def _frozen(self) -> AsyncIterator[None]:
        self.is_frozen = True
        yield
        self.is_frozen = False

    @asynccontextmanager
    async def open(self) -> AsyncIterator["Scripted"]:
        self.started += 1
        yield self

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def new_session(self) -> str:
        return "s"

    async def resume_session(self, session: str) -> bool:
        return False

    async def answer_permission(self, request_id: str, outcome: PermissionOutcome) -> None:
        self.answers.append(outcome)

    async def cancel(self, session: str) -> None:
        self.cancelled = True

    async def prompt(self, session: str, text: str) -> AsyncGenerator[AgentEvent]:
        assert not self.is_frozen
        self.cancelled = False
        self.prompts.append((self.started, text))
        turn = self.turns.pop(0)
        for name, content in (turn or {}).items():
            if content is None:
                (self.work / name).unlink()
            else:
                (self.work / name).write_text(content)
        for call in self.calls:
            yield call
        yield MessageChunk(text="COMPLETE: yes")
        while self.chatty and not self.cancelled:
            await asyncio.sleep(0.001)
            yield ThoughtChunk(text="hm")
        reason = "cancelled" if self.cancelled else "crashed" if turn is None else "finished"
        yield TurnEnded.model_validate({"reason": reason})


async def run(
    tmp_path: Path,
    turns: list[Turn],
    limits: SessionLimits | None = None,
    chatty: bool = False,
    slow: float = 0,
    shadow: bool = False,
    charter: Charter | None = None,
    plan: list[Step] = PLAN,
    prove: Prove | None = None,
    calls: list[AgentEvent] | None = None,
    decide: Decide = lambda call: "allow",
) -> tuple[Report, Scripted, Snapshots]:
    work = tmp_path / "work"
    work.mkdir(parents=True)
    (work / "start.txt").write_text("start\n")
    record = Snapshots(tmp_path / "record")
    record.start(work)
    agent = Scripted(work, turns, chatty)
    agent.calls = calls or []
    frozen: list[bool] = []

    async def verify(step: Step, before: Path, after: Path, claimed: bool) -> Verdict:
        frozen.append(agent.is_frozen)
        await asyncio.sleep(slow)
        path = after / f"{step.goal}.txt"
        text = path.read_text() if path.exists() else "missing"
        if text == "good":
            return Verdict("done", (), False)
        if text == "unclear":
            return Verdict("unproven", ("R1: not tested",), False)
        return Verdict("not_done", (f"{text}: failed",), claimed)

    report = await run_plan(
        plan,
        work,
        record,
        agent.open,
        verify,
        decide,
        Store(tmp_path / "store"),
        limits,
        shadow=shadow,
        charter=charter,
        prove=prove,
    )
    # Every check happened while the agent was held still, unless it was gone.
    assert frozen == [stop.ended != "crashed" for stop in report.stops]
    return report, agent, record


def log(record: Snapshots) -> list[str]:
    command = ["git", "-C", str(record._git_dir), "log", "--reverse", "--format=%s"]
    return subprocess.run(command, capture_output=True, text=True).stdout.split("\n")[1:-1]


async def test_one_session_goes_through_the_plan(tmp_path: Path) -> None:
    turns: list[Turn] = [{"one.txt": "bad"}, {"one.txt": "good"}, {"two.txt": "good"}]
    report, agent, record = await run(tmp_path, turns)
    assert report.outcome == "steps_done"
    assert agent.started == 1
    assert [stop.verdict.state for stop in report.stops] == ["not_done", "done", "done"]
    assert log(record) == ["one", "two"]  # One commit for each verified stop, and no others.
    assert report.stops[0].verdict.false_claim
    assert "1. bad: failed" in agent.prompts[1][1]


async def test_a_stuck_session_is_replaced_by_one_with_a_clean_summary(tmp_path: Path) -> None:
    turns: list[Turn] = [
        {"one.txt": "good"},
        {"two.txt": "bad", "junk.txt": "junk"},
        {"two.txt": "bad"},
        {"two.txt": "good"},
    ]
    report, agent, record = await run(tmp_path, turns)
    assert report.outcome == "steps_done"
    assert [session for session, _ in agent.prompts] == [1, 1, 1, 2]
    summary = agent.prompts[-1][1]
    assert "- one" in summary
    assert "bad: failed" in summary
    assert "COMPLETE: yes\n" not in summary
    assert not (record.verified / "junk.txt").exists()  # It started from the last verified commit.


async def test_the_owner_is_asked_when_a_new_session_is_stuck_too(tmp_path: Path) -> None:
    report, agent, record = await run(tmp_path, [{"one.txt": "bad"}] * 4)
    assert (report.outcome, agent.started, log(record)) == ("stuck", 2, [])


async def test_changing_failures_still_run_out(tmp_path: Path) -> None:
    turns: list[Turn] = [{"one.txt": f"bad{i}"} for i in range(8)]
    report, agent, _ = await run(tmp_path, turns)
    assert (report.outcome, len(report.stops), agent.started) == ("stuck", 8, 2)


async def test_unproven_work_is_sent_back_once_and_then_committed_with_a_flag(
    tmp_path: Path,
) -> None:
    turns: list[Turn] = [{"one.txt": "unclear"}, {"test_one.txt": "x"}, {"two.txt": "good"}]
    report, agent, record = await run(tmp_path, turns)
    assert (report.outcome, agent.started) == ("steps_done", 1)
    assert log(record) == ["[unproven] one", "two"]
    assert [stop.step for stop in report.unproven] == [0]
    assert "Add a test" in agent.prompts[1][1]
    assert "R1: not tested" in agent.prompts[1][1]


async def test_a_missing_test_that_turns_up_clears_the_flag(tmp_path: Path) -> None:
    turns: list[Turn] = [{"one.txt": "unclear"}, {"one.txt": "good"}, {"two.txt": "good"}]
    report, _, record = await run(tmp_path, turns)
    assert (report.unproven, log(record)) == ((), ["one", "two"])


async def test_each_step_is_sent_back_for_tests_in_its_own_right(tmp_path: Path) -> None:
    turns: list[Turn] = [{"one.txt": "unclear"}, {}, {"two.txt": "unclear"}, {}]
    report, _, record = await run(tmp_path, turns)
    assert log(record) == ["[unproven] one", "[unproven] two"]
    assert len(report.stops) == 4


async def test_shadow_mode_records_verdicts_and_tells_the_session_nothing(tmp_path: Path) -> None:
    turns: list[Turn] = [{"one.txt": "bad"}, {"two.txt": "good"}]
    report, agent, record = await run(tmp_path, turns, shadow=True)
    assert report.outcome == "steps_done"
    assert [stop.verdict.state for stop in report.stops] == ["not_done", "done"]
    assert log(record) == ["[shadow] one", "[shadow] two"]
    assert not any("failed" in prompt or "accepted" in prompt for _, prompt in agent.prompts)


async def test_shadow_mode_still_forces_stops(tmp_path: Path) -> None:
    turns: list[Turn] = [{"one.txt": "good"}] * 8
    limits = SessionLimits(TurnLimits(wall=0.1))
    report, agent, record = await run(tmp_path, turns, limits, chatty=True, shadow=True)
    assert (report.outcome, agent.started, log(record)) == ("stuck", 2, [])
    assert {stop.stopped_by for stop in report.stops} == {"time_limit"}
    assert not any("failed" in prompt for _, prompt in agent.prompts)


async def test_every_stop_is_timed(tmp_path: Path) -> None:
    report, _, _ = await run(tmp_path, [{"one.txt": "good"}, {"two.txt": "good"}], slow=0.1)
    for stop in report.stops:
        assert 0.1 <= stop.seconds_verifying <= stop.seconds_frozen
        assert stop.seconds_worked > 0


async def test_a_crashed_agent_is_verified_and_replaced(tmp_path: Path) -> None:
    report, agent, _ = await run(tmp_path, [None, {"one.txt": "good"}, {"two.txt": "good"}])
    assert (report.outcome, agent.started) == ("steps_done", 2)
    assert report.stops[0].ended == "crashed"


@pytest.mark.parametrize(
    ("limits", "stopped_by"),
    [
        (SessionLimits(TurnLimits(poll=0.05), changed_lines=10), "change_limit"),
        (SessionLimits(TurnLimits(wall=0.2)), "time_limit"),
    ],
)
async def test_a_stop_is_forced_and_verified(
    tmp_path: Path, limits: SessionLimits, stopped_by: str
) -> None:
    """The agent never stops talking, so nothing but the limit can end its turn."""
    big = "x\n" * 50
    turns: list[Turn] = [{"one.txt": "good", "a": big}, {"two.txt": "good", "b": big}]
    report, _, record = await run(tmp_path, turns, limits, chatty=True)
    assert [stop.stopped_by for stop in report.stops] == [stopped_by] * 2
    assert (report.outcome, log(record)) == ("steps_done", ["one", "two"])


@pytest.mark.docker
@pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")
async def test_a_frozen_container_changes_nothing(tmp_path: Path) -> None:
    ticks = tmp_path / "ticks"
    loop = "while :; do echo x >> ticks; sleep 0.02; done"
    command = Sandbox(tmp_path).command(["sh", "-c", loop], {})
    process = await asyncio.create_subprocess_exec(*command.argv, env=dict(command.env))
    try:
        while not ticks.exists() or ticks.stat().st_size < 4:
            await asyncio.sleep(0.05)
        async with command.frozen():
            size = ticks.stat().st_size
            await asyncio.sleep(0.4)
            assert ticks.stat().st_size == size
        await asyncio.sleep(0.4)
        assert ticks.stat().st_size > size
    finally:
        assert command.cleanup is not None
        await command.cleanup()
        await process.wait()


CHARTER = Charter(
    blocked=(Area(name="orders", paths=("orders.txt",)),),
    owner=(Area(name="limits", paths=("limits.txt",)),),
    forbidden=(Forbidden(name="No shouting", text="LOUD", paths=("*.txt",)),),
)


@pytest.mark.parametrize("shadow", [True, False])
async def test_a_blocked_change_ends_the_run_and_is_thrown_away(
    tmp_path: Path, shadow: bool
) -> None:
    turns: list[Turn] = [{"one.txt": "good"}, {"two.txt": "good", "orders.txt": "buy"}]
    report, _, record = await run(tmp_path, turns, shadow=shadow, charter=CHARTER)
    assert report.outcome == "blocked"
    assert report.stops[-1].rules.blocked == ("orders: orders.txt",)
    assert len(log(record)) == 1
    assert sorted(p.name for p in (tmp_path / "work").iterdir()) == ["one.txt", "start.txt"]


@pytest.mark.parametrize("shadow", [True, False])
async def test_the_owner_decides_before_a_change_is_kept(tmp_path: Path, shadow: bool) -> None:
    turns: list[Turn] = [{"one.txt": "good", "limits.txt": "9"}]
    report, _, record = await run(tmp_path, turns, shadow=shadow, charter=CHARTER)
    assert report.outcome == "needs_owner"
    assert log(record) == []
    assert (tmp_path / "work" / "limits.txt").exists()  # Left for the owner to look at.


async def test_an_approved_step_may_change_the_owners_area(tmp_path: Path) -> None:
    plan = [Step(step.goal, step.requirements, approved=("limits",)) for step in PLAN]
    turns: list[Turn] = [{"one.txt": "good", "limits.txt": "9"}, {"two.txt": "good"}]
    report, _, _ = await run(tmp_path, turns, charter=CHARTER, plan=plan)
    assert report.outcome == "steps_done"


async def test_a_blocked_change_stops_a_session_that_keeps_going(tmp_path: Path) -> None:
    turns: list[Turn] = [{"orders.txt": "buy"}]
    report, _, _ = await run(tmp_path, turns, chatty=True, charter=CHARTER)
    assert report.outcome == "blocked"
    assert report.stops[0].stopped_by != "agent"


async def test_a_broken_rule_is_sent_back_and_the_verdict_stays_the_verifiers(
    tmp_path: Path,
) -> None:
    turns: list[Turn] = [
        {"one.txt": "good", "x.txt": "LOUD"},
        {"x.txt": "quiet"},
        {"two.txt": "good"},
    ]
    report, agent, _ = await run(tmp_path, turns, charter=CHARTER)
    assert report.outcome == "steps_done"
    assert [stop.state for stop in report.stops] == ["not_done", "done", "done"]
    assert report.stops[0].verdict.state == "done"
    assert "No shouting: x.txt: LOUD" in agent.prompts[1][1]


async def test_in_shadow_mode_a_broken_rule_is_only_recorded(tmp_path: Path) -> None:
    turns: list[Turn] = [{"one.txt": "good", "x.txt": "LOUD"}, {"two.txt": "good"}]
    report, agent, _ = await run(tmp_path, turns, shadow=True, charter=CHARTER)
    assert report.outcome == "steps_done"
    assert report.stops[0].rules.broken == ("No shouting: x.txt: LOUD",)
    assert "x.txt" not in agent.prompts[1][1]


async def test_the_session_can_ask_for_the_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "facilitator.core.session._said", lambda turn: "NEEDS OWNER: a higher limit\nCOMPLETE: no"
    )
    report, _, _ = await run(tmp_path, [{}], shadow=True, charter=CHARTER)
    assert report.outcome == "needs_owner"
    assert report.stops[0].question == "a higher limit"


async def test_a_broken_promise_ends_the_run_and_probes_cannot_be_forgotten(
    tmp_path: Path,
) -> None:
    charter = Charter(probe=(Probe(name="p", code="assert True"),))

    async def prove(before: Path, after: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
        return (("p: broken",) if (after / "two.txt").exists() else ()), ("old: failing",)

    with pytest.raises(ValueError, match="probes"):
        await run(tmp_path / "a", [], charter=charter)
    turns: list[Turn] = [{"one.txt": "good"}, {"two.txt": "good"}]
    report, _, record = await run(tmp_path / "b", turns, charter=charter, prove=prove)
    assert report.outcome == "blocked"
    assert report.stops[0].rules.already == ("old: failing",)
    assert len(log(record)) == 1


@pytest.mark.parametrize("shadow", [True, False])
@pytest.mark.parametrize("asks", [True, False])
async def test_a_command_that_only_the_owner_runs(tmp_path: Path, shadow: bool, asks: bool) -> None:
    charter = Charter(owner_runs=("shop pay",))

    def running(command: object) -> AgentEvent:
        call = ToolCall(id="1", kind="execute", title="a command", raw_input={"command": command})
        return (
            PermissionRequested(request_id="r", call=call) if asks else ToolCallStarted(call=call)
        )

    for name, command in (("text", "cd x && shop pay --all"), ("words", ["shop", "pay"])):
        report, agent, record = await run(
            tmp_path / name,
            [{"one.txt": "good"}],
            shadow=shadow,
            charter=charter,
            calls=[running(command)],
        )
        assert report.outcome == "needs_owner"
        assert "only the owner may run" in report.stops[0].rules.owner[0]
        assert agent.answers == (["deny"] if asks else [])
        assert log(record) == []
        assert "only the owner does: shop pay" in agent.prompts[0][1]
    report, agent, _ = await run(
        tmp_path / "other",
        [{"one.txt": "good"}, {"two.txt": "good"}],
        shadow=shadow,
        charter=charter,
        calls=[running("shop list")],
    )
    assert report.outcome == "steps_done"
    assert agent.answers == (["allow"] * 2 if asks else [])


async def test_only_listed_commands_run_whatever_else_is_allowed(tmp_path: Path) -> None:
    charter = Charter(commands=(("make", "test"),))

    def asking(command: str) -> AgentEvent:
        call = ToolCall(id="1", kind="execute", title=command, raw_input={"command": command})
        return PermissionRequested(request_id="r", call=call)

    for number, other in enumerate(("allow", "deny")):
        report, agent, _ = await run(
            tmp_path / str(number),
            [{"one.txt": "good"}],
            charter=charter,
            plan=PLAN[:1],
            calls=[asking("make test"), asking("make test && git push")],
            decide=lambda call, other=other: other,  # type: ignore[misc]
        )
        assert agent.answers == ["allow", "deny"]
        (refused,) = report.stops[0].refused
        assert refused.startswith("make test && git push (only one plain command")


@pytest.mark.parametrize("shadow", [True, False])
async def test_the_owner_is_asked_about_a_dependency_once_the_agent_stops_by_itself(
    tmp_path: Path, shadow: bool
) -> None:
    charter = Charter(dependencies=())
    uses = {"one.txt": "good", "a.py": "import pygame\n"}
    report, _, record = await run(tmp_path / "own", [uses], charter=charter, shadow=shadow)
    assert report.outcome == "needs_owner" and [a.name for a in report.stops[0].asks] == ["pygame"]
    assert log(record) == []
    # Cut off in the middle of its work, it may import what it has not written yet.
    limits = SessionLimits(TurnLimits(wall=0.2), stops_per_step=1, restarts_per_step=0)
    one = {"one.txt": "bad", "a.py": "import engine\n"}
    report, *_ = await run(
        tmp_path / "cut", [one], limits, chatty=True, charter=charter, shadow=shadow
    )
    assert report.outcome == "stuck" and report.stops[0].asks == ()


@pytest.mark.parametrize("shadow", [True, False])
async def test_a_file_that_hides_one_of_pythons_is_told_and_held_back(
    tmp_path: Path, shadow: bool
) -> None:
    bad: Turn = {"one.txt": "good", "random.py": "x = 1\n"}
    plan = PLAN[:1]
    report, agent, record = await run(
        tmp_path / "a", [bad, {"random.py": None}], shadow=shadow, plan=plan
    )
    assert [stop.commit is None for stop in report.stops] == [True, False]
    assert report.outcome == "steps_done" and len(log(record)) == 1
    assert "random.py hides Python's own module random" in agent.prompts[1][1]
    first, second = choices(tmp_path / "a")
    assert first.acted and second.acted != shadow
    # It never gives in, and a new session hears of it too.
    limits = SessionLimits(stops_per_step=2, restarts_per_step=1)
    report, agent, record = await run(tmp_path / "b", [bad] * 4, limits, shadow=shadow, plan=plan)
    assert report.outcome == "stuck" and log(record) == []
    assert "thrown away" in agent.prompts[2][1] and "random.py" in agent.prompts[2][1]


def test_outside_of_shadow_mode_a_test_is_asked_about_only_once_the_rest_holds() -> None:
    change = Proposal(about="older test", step="S1", name="t.py::test_a", old="a", new="b")

    def judged(after: str) -> Judged:
        ran = [
            Ran(
                requirement="R1", check="0" * 16, source="model", group=group, before="failed",
                after=after,  # type: ignore[arg-type]
            )
            for group in (1, 2)
        ]  # fmt: skip
        checks = tuple(Checked(one, "") for one in ran)
        return Judged("not_done", (), False, checks=checks, asks=(change,))

    for shadow, after, asked in (
        (True, "failed", (change,)), (False, "failed", ()), (False, "passed", (change,)),
    ):  # fmt: skip
        assert _asks(PLAN[0], judged(after), Findings(), shadow) == asked


def choices(tmp_path: Path) -> list[Choice]:
    entries = Store(tmp_path / "store").history.read()
    return [entry.body for entry in entries if isinstance(entry.body, Choice)]


@pytest.mark.parametrize("shadow", [False, True])
async def test_every_choice_is_recorded_with_what_it_rested_on(
    tmp_path: Path, shadow: bool
) -> None:
    turns: list[Turn] = [{"one.txt": "bad"}, {"one.txt": "good"}, {"two.txt": "good"}]
    if shadow:
        turns = [turns[0], turns[2]]
    report, agent, record = await run(tmp_path, turns, shadow=shadow)
    made = choices(tmp_path)
    assert len(made) == len(report.stops)
    want = ["send it back", "go on"] if shadow else ["send it back", "go on", "go on"]
    assert [choice.chose for choice in made] == want
    assert all(choice.acted is not shadow for choice in made)
    assert made[0].reasons == ("bad: failed",)
    assert [choice.state["told"] for choice in made] == [prompt for _, prompt in agent.prompts]
    assert [choice.state["commit"] for choice in made] == [stop.commit for stop in report.stops]
    # Each commit holds the newest digest at that time, so lost entries would show.
    seen = {read(message).history for _, _, message in record.commits()} - {""}
    assert len(seen) == 2
    Store(tmp_path / "store").history.read(seen)


@pytest.mark.parametrize(
    ("turns", "want"),
    [
        ([{"one.txt": "unclear"}, {}, {"two.txt": "good"}], ["ask for tests", MARKED, "go on"]),
        ([None, None], ["restart", "ask the owner"]),
        ([{"one.txt": "good", "limits.txt": "9"}], ["ask the owner"]),
        ([{"one.txt": "good", "orders.txt": "buy"}], ["stop and throw away"]),
    ],
)
async def test_what_is_recorded_is_what_was_done(
    tmp_path: Path, turns: list[Turn], want: list[str]
) -> None:
    await run(tmp_path, turns, charter=CHARTER)
    made = choices(tmp_path)
    assert [choice.chose for choice in made] == want
    assert all(choice.chose in choice.options for choice in made)
