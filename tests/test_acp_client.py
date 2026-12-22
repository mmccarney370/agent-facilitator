import asyncio
import json
import os
import sys
import time
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest

from facilitator.agents.acp_client import AcpAgentAdapter
from facilitator.agents.base import (
    AgentError,
    MessageChunk,
    PermissionRequested,
    ToolCallUpdated,
    TurnEnded,
    UsageReported,
)
from facilitator.agents.process import AgentCommand
from facilitator.agents.turn import TurnLimits, TurnResult, run_turn
from facilitator.policy.permissions import EditsWithinRoot
from facilitator.testing import fake_agent

Start = Callable[..., AcpAgentAdapter]


@pytest.fixture
async def make(tmp_path: Path) -> AsyncIterator[Start]:
    made: list[AcpAgentAdapter] = []

    def build(behaviour: str, session_mode: str | None = None) -> AcpAgentAdapter:
        argv = [sys.executable, str(fake_agent.__file__), behaviour]
        env = {"ONLY": "this"}
        command = AgentCommand(argv=argv, env=env, session_cwd=str(tmp_path))
        made.append(AcpAgentAdapter(command, session_mode=session_mode, start_timeout=10))
        return made[-1]

    yield build
    for adapter in made:
        await adapter.stop()


async def turn(
    adapter: AcpAgentAdapter, root: Path, limits: TurnLimits | None = None
) -> TurnResult:
    await adapter.start()
    session = await adapter.new_session()
    return await run_turn(adapter, session, "go", EditsWithinRoot(str(root)), limits)


def text(result: TurnResult) -> str:
    return "".join(event.text for event in result.events if isinstance(event, MessageChunk))


async def test_allowed_edit(make: Start, tmp_path: Path) -> None:
    adapter = make("edit")
    result = await turn(adapter, tmp_path)
    assert result.ended == TurnEnded(reason="finished")
    assert (tmp_path / "hello.txt").exists()
    assert adapter.profile.name == "fake-edit"
    assert [outcome for _, outcome in result.permissions] == ["allow"]
    assert UsageReported(input_tokens=10, output_tokens=5) in result.events
    # The update carried only a status, so the rest must come from the first report.
    last = [event for event in result.events if isinstance(event, ToolCallUpdated)][-1]
    assert (last.call.kind, last.call.status) == ("edit", "completed")
    # "allow_always" was offered first and must not be picked.
    assert text(result) == "picked allow_once"


async def test_edit_outside_the_root_is_denied(make: Start, tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    result = await turn(make("outside"), root)
    assert [outcome for _, outcome in result.permissions] == ["deny"]
    assert text(result) == "picked reject_once"
    assert not (tmp_path.parent / "escaped.txt").exists()


async def test_never_grants_a_standing_permission(make: Start, tmp_path: Path) -> None:
    result = await turn(make("always-only"), tmp_path)
    assert text(result) == "picked None"
    assert not (tmp_path / "hello.txt").exists()


async def test_agent_environment_is_exact(make: Start, tmp_path: Path) -> None:
    env = json.loads(text(await turn(make("env"), tmp_path)))
    env.pop("LC_CTYPE", None)  # Python sets this for itself.
    assert env == {"ONLY": "this"}


async def test_hanging_agent_is_cancelled(make: Start, tmp_path: Path) -> None:
    result = await turn(make("hang"), tmp_path, TurnLimits(idle=0.3))
    assert (result.ended.reason, result.stopped_by, result.killed) == (
        "cancelled", "idle_timeout", False,
    )  # fmt: skip


async def test_time_limit(make: Start, tmp_path: Path) -> None:
    result = await turn(make("hang"), tmp_path, TurnLimits(wall=0.3))
    assert (result.ended.reason, result.stopped_by) == ("cancelled", "time_limit")


async def test_agent_that_ignores_cancel_is_killed_with_its_children(
    make: Start, tmp_path: Path
) -> None:
    result = await turn(make("stubborn"), tmp_path, TurnLimits(idle=0.5, cancel_grace=0.3))
    assert result.killed
    child = int(text(result))
    # A busy machine can take long to clear it away. One that was missed would sleep for 300 s.
    deadline = time.monotonic() + 30
    while _running(child) and time.monotonic() < deadline:
        await asyncio.sleep(0.05)
    assert not _running(child), _status(child)


def _status(pid: int) -> str:
    return Path(f"/proc/{pid}/status").read_text()


def _running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")")[1].split()[0] != "Z"
    except (ProcessLookupError, FileNotFoundError):
        return False


async def test_cancel_answers_an_open_permission_request(make: Start, tmp_path: Path) -> None:
    adapter = make("edit")
    await adapter.start()
    session = await adapter.new_session()
    events = []
    async for event in adapter.prompt(session, "go"):
        events.append(event)
        if isinstance(event, PermissionRequested):
            await adapter.cancel(session)
            with pytest.raises(KeyError):
                await adapter.answer_permission(event.request_id, "allow")
    assert not (tmp_path / "hello.txt").exists()
    assert isinstance(events[-1], TurnEnded)


async def test_crash_is_reported_with_its_output(make: Start, tmp_path: Path) -> None:
    result = await turn(make("crash"), tmp_path)
    assert result.ended.reason == "crashed"
    assert "exit status 3" in result.ended.detail
    assert "simulated crash" in result.ended.detail
    assert text(result) == "about to crash"


async def test_large_messages_and_noisy_stderr(make: Start, tmp_path: Path) -> None:
    result = await turn(make("big"), tmp_path)
    assert result.ended.reason == "finished"
    assert len(text(result)) == 1_000_000


async def test_non_json_output_is_survived(make: Start, tmp_path: Path) -> None:
    result = await turn(make("garbage"), tmp_path)
    assert (result.ended.reason, text(result)) == ("finished", "still here")


async def test_agent_error_ends_the_turn(make: Start, tmp_path: Path) -> None:
    result = await turn(make("error"), tmp_path)
    assert result.ended.reason == "error"
    assert "model unavailable" in result.ended.detail


async def test_a_session_can_take_a_second_turn(make: Start, tmp_path: Path) -> None:
    adapter = make("lazy")
    await adapter.start()
    session = await adapter.new_session()
    for _ in range(2):
        result = await run_turn(adapter, session, "go", EditsWithinRoot(str(tmp_path)))
        assert result.ended.reason == "finished"


async def test_puts_the_agent_in_the_mode_that_asks(make: Start, tmp_path: Path) -> None:
    assert text(await turn(make("modes"), tmp_path)) == "auto"
    assert text(await turn(make("modes", "ask"), tmp_path)) == "ask"


@pytest.mark.parametrize("behaviour", ["modes", "lazy"])
async def test_refuses_a_session_without_the_required_mode(make: Start, behaviour: str) -> None:
    adapter = make(behaviour, "no-such-mode")
    await adapter.start()
    with pytest.raises(AgentError, match="no-such-mode"):
        await adapter.new_session()


async def test_resume_reports_missing_support(make: Start) -> None:
    adapter = make("lazy")
    await adapter.start()
    assert await adapter.resume_session("old") is False


async def test_start_failures(make: Start, tmp_path: Path) -> None:
    with pytest.raises(AgentError, match="ACP version 99"):
        await make("bad-version").start()
    with pytest.raises(AgentError, match="behaviour must be one of"):
        await make("no-such-behaviour").start()
    missing = AgentCommand(argv=["/no/such/agent"], env={}, session_cwd=str(tmp_path))
    with pytest.raises(AgentError, match="could not start"):
        await AcpAgentAdapter(missing).start()
