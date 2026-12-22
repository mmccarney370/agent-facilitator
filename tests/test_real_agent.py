"""The real Claude adapter against a scripted model. No account or key is used."""

import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from facilitator.testing.claude_scenario import CONTENT, REAL_KEY, Case, run_claude
from facilitator.testing.needs import image_exists
from facilitator.workspace.sandbox import IMAGE
from facilitator.workspace.spending import Spending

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
            pytest.mark.skipif(not image_exists(), reason=f"needs Docker and {IMAGE}"),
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


@pytest.mark.parametrize("host_argv", MODES)
@pytest.mark.parametrize("dollars", [5, 0.5])
async def test_a_spending_limit_holds_for_the_real_agent(
    dollars: float, host_argv: Sequence[str] | None, tmp_path: Path
) -> None:
    spending = Spending.create(tmp_path / "month.json", dollars)
    out = await run_claude("allow", host_argv=host_argv, spending=spending)
    if dollars == 5:
        assert out.written == CONTENT and 0 < spending.spent < 0.01
        # The provider sees a run of the Agent SDK. The monthly credits of a plan cover only that.
        assert all("sdk-ts" in request.headers["user-agent"] for request in out.model_saw)
    else:
        # It asks for 128,000 tokens at most, which alone could cost $2.56.
        assert (out.written, spending.spent) == (None, 0)
        assert {request.path for request in out.model_saw} == {"/v1/messages/count_tokens"}
        assert "limit of $0.50 is reached" in out.turn.ended.detail
