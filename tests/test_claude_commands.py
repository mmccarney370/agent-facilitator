"""Which shell commands the real Claude agent runs without asking the facilitator."""

import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import SecretStr

from facilitator.agents.base import ToolCallUpdated
from facilitator.agents.sandboxed import sandboxed_claude
from facilitator.agents.turn import run_turn
from facilitator.policy.permissions import EditsWithinRoot
from facilitator.testing.fake_model import FakeModel
from facilitator.workspace.credential_proxy import ANTHROPIC
from facilitator.workspace.sandbox import IMAGE, WORKSPACE


def _image_exists() -> bool:
    if shutil.which("docker") is None:
        return False
    return (
        subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0
    )


@pytest.mark.docker
@pytest.mark.skipif(not _image_exists(), reason="needs Docker and the sandbox image")
@pytest.mark.parametrize(
    ("command", "asked", "ended"),
    [("cat a.txt", [], "completed"), ("touch b.txt", ["deny"], "failed")],
)
async def test_only_commands_that_change_things_ask(
    command: str, asked: list[str], ended: str, tmp_path: Path
) -> None:
    """Commands Claude considers read-only never reach our policy. The sandbox must hold them."""
    (tmp_path / "a.txt").write_text("a\n")
    model = FakeModel("GO", "Bash", {"command": command, "description": "test"})
    upstream = replace(ANTHROPIC, base_url=await model.start())
    try:
        async with sandboxed_claude(tmp_path, upstream, SecretStr("key")) as (adapter, _):
            session = await adapter.new_session()
            turn = await run_turn(adapter, session, "GO", EditsWithinRoot(WORKSPACE))
    finally:
        await model.close()
    assert [answer for _, answer in turn.permissions] == asked
    updates = [event.call.status for event in turn.events if isinstance(event, ToolCallUpdated)]
    assert updates[-1] == ended
    assert not (tmp_path / "b.txt").exists()
