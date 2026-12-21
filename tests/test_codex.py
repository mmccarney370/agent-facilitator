"""The real Codex agent, in the sandbox, with a scripted model."""

import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from facilitator.agents.base import PermissionOutcome
from facilitator.agents.sandboxed import sandboxed_codex
from facilitator.agents.turn import TurnLimits, TurnResult, run_turn
from facilitator.testing.fake_responses import FakeResponses
from facilitator.workspace.credential_proxy import OPENAI
from facilitator.workspace.sandbox import IMAGE

PATCH = {
    "cmd": "apply_patch <<'EOF'\n*** Begin Patch\n*** Add File: made.txt\n+hi\n*** End Patch\nEOF"
}
TOUCH = {"cmd": "touch made.txt"}
TOUCH_ASKING = {**TOUCH, "sandbox_permissions": "require_escalated", "justification": "test"}


def _image_has_codex() -> bool:
    if shutil.which("docker") is None:
        return False
    check = ["docker", "run", "--rm", "--network=none", "--entrypoint=which", IMAGE, "codex-acp"]
    return subprocess.run(check, capture_output=True).returncode == 0


pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not _image_has_codex(), reason="needs Docker and a current sandbox image"),
]


async def _run(
    workspace: Path, model: FakeResponses, answer: PermissionOutcome = "deny", ask: bool = True
) -> TurnResult:
    upstream = replace(OPENAI, base_url=await model.start())
    limits = TurnLimits(wall=60, idle=3 if model.stall else 45, cancel_grace=10)
    try:
        async with sandboxed_codex(workspace, upstream, SecretStr("real-key"), "m", ask=ask) as (
            agent,
            _,
        ):
            assert "real-key" not in json.dumps(dict(agent.command.env)) + str(agent.command.argv)
            session = await agent.new_session()
            return await run_turn(agent, session, "go", lambda call: answer, limits)
    finally:
        await model.close()


@pytest.mark.parametrize(("arguments", "kind"), [(PATCH, "edit"), (TOUCH_ASKING, "execute")])
@pytest.mark.parametrize("answer", ["allow", "deny"])
async def test_asks_and_obeys(
    arguments: dict[str, Any], kind: str, answer: PermissionOutcome, tmp_path: Path
) -> None:
    model = FakeResponses(arguments)
    turn = await _run(tmp_path, model, answer)
    assert [(call.kind, given) for call, given in turn.permissions] == [(kind, answer)]
    assert (tmp_path / "made.txt").exists() == (answer == "allow")
    # Unlike Claude, Codex gives up the whole turn when it is refused.
    assert turn.ended.reason == ("finished" if answer == "allow" else "cancelled")
    assert set(model.keys_seen) == {"Bearer real-key"}


async def test_a_command_that_does_not_ask_cannot_run(tmp_path: Path) -> None:
    model = FakeResponses(TOUCH)
    turn = await _run(tmp_path, model, "allow")
    assert turn.permissions == []
    assert "bwrap" in model.command_output
    assert not (tmp_path / "made.txt").exists()


async def test_cancel(tmp_path: Path) -> None:
    turn = await _run(tmp_path, FakeResponses(TOUCH, stall=True))
    assert (turn.ended.reason, turn.stopped_by, turn.killed) == ("cancelled", "idle_timeout", False)


async def test_without_asking_only_the_container_limits_it(tmp_path: Path) -> None:
    turn = await _run(tmp_path, FakeResponses(TOUCH), "deny", ask=False)
    assert turn.permissions == []
    assert (tmp_path / "made.txt").exists()
