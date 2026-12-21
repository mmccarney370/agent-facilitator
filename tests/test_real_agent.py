"""The real Claude adapter against a scripted model. No account or key is used."""

import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from facilitator.testing.claude_scenario import CONTENT, REAL_KEY, Case, run_claude
from facilitator.workspace.sandbox import IMAGE, docker_env

ADAPTER = (
    Path(__file__)
    .parents[1]
    .joinpath("sandbox/node_modules/@agentclientprotocol/claude-agent-acp/dist/index.js")
)


def _host_argv() -> list[str] | None:
    node = os.environ.get("FACILITATOR_NODE") or shutil.which("node")
    if node is None or not ADAPTER.exists():
        return None
    version = subprocess.run([node, "--version"], capture_output=True, text=True, check=True)
    return [node, str(ADAPTER)] if int(version.stdout[1:].split(".")[0]) >= 22 else None


def _image_exists() -> bool:
    if shutil.which("docker") is None:
        return False
    command = ["docker", "image", "inspect", IMAGE]
    return subprocess.run(command, capture_output=True, env=docker_env()).returncode == 0


HOST_ARGV = _host_argv()
MODES = [
    pytest.param(
        HOST_ARGV,
        id="host",
        marks=[
            pytest.mark.real_agent,
            pytest.mark.skipif(HOST_ARGV is None, reason="needs Node 22 and npm ci in sandbox/"),
        ],
    ),
    pytest.param(
        None,
        id="docker",
        marks=[
            pytest.mark.docker,
            pytest.mark.skipif(not _image_exists(), reason=f"needs Docker and {IMAGE}"),
        ],
    ),
]


@pytest.mark.parametrize("host_argv", MODES)
@pytest.mark.parametrize("case", ["allow", "deny", "cancel"])
async def test_claude(case: Case, host_argv: Sequence[str] | None) -> None:
    out = await run_claude(case, host_argv=host_argv)
    assert REAL_KEY not in out.agent_config
    assert out.model_saw
    assert all(request.headers["x-api-key"] == REAL_KEY for request in out.model_saw)
    assert not out.turn.killed
    # Every request is real work: none is a side task such as naming the session.
    assert all(request.tools for request in out.model_saw)
    answers = [answer for _, answer in out.turn.permissions]
    if case == "allow":
        assert (answers, out.written, out.turn.ended.reason) == (["allow"], CONTENT, "finished")
    elif case == "deny":
        assert (answers, out.written, out.turn.ended.reason) == (["deny"], None, "finished")
    else:
        assert out.turn.stopped_by == "idle_timeout"
        assert (answers, out.written, out.turn.ended.reason) == ([], None, "cancelled")
