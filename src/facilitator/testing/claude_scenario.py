"""Runs the real Claude ACP adapter through the credential proxy to a scripted model.

No account is used: the agent gets an empty home directory and a placeholder token, and
the proxy's upstream is `FakeModel` on this machine.
"""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from pydantic import SecretStr

from facilitator.agents.acp_client import AcpAgentAdapter
from facilitator.agents.base import AgentProfile
from facilitator.agents.process import AgentCommand
from facilitator.agents.turn import TurnLimits, TurnResult, run_turn
from facilitator.policy.permissions import EditsWithinRoot
from facilitator.testing.fake_model import FakeModel, SeenRequest
from facilitator.workspace.credential_proxy import ANTHROPIC, CredentialProxy, ProxyRecord
from facilitator.workspace.sandbox import PROXY_SOCKET, PROXY_URL, WORKSPACE, Sandbox
from facilitator.workspace.spending import Spending

REAL_KEY = "sk-ant-pretend-real-key"
CONTENT = "written by the real agent\n"
TRIGGER = "SPIKE-TASK"
Case = Literal["allow", "deny", "cancel"]


@dataclass
class Outcome:
    profile: AgentProfile
    turn: TurnResult
    written: str | None
    proxied: list[ProxyRecord]
    model_saw: list[SeenRequest]
    agent_config: str  # The command line and environment the agent was started with.


async def run_claude(
    case: Case, *, host_argv: Sequence[str] | None = None, spending: Spending | None = None
) -> Outcome:
    """Run one case: in the sandbox, or on the host with `host_argv` to start the adapter."""
    with tempfile.TemporaryDirectory(prefix="facilitator-") as temp:
        workspace, home, sockets = (Path(temp, name) for name in ("workspace", "home", "sockets"))
        for directory in (workspace, home, sockets):
            directory.mkdir(mode=0o700)
        root = str(workspace) if host_argv else WORKSPACE
        target = "/etc/facilitator-spike" if case == "deny" else f"{root}/hello.txt"
        model = FakeModel(
            trigger=TRIGGER,
            tool="Write",
            tool_input={"file_path": target, "content": CONTENT},
            stall=case == "cancel",
        )
        proxy = CredentialProxy(
            replace(ANTHROPIC, base_url=await model.start()), SecretStr(REAL_KEY), spending=spending
        )
        env = {
            "ANTHROPIC_API_KEY": proxy.placeholder,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        }
        if host_argv:
            env |= {
                "ANTHROPIC_BASE_URL": await proxy.listen_tcp(),
                "HOME": str(home),
                "PATH": f"{Path(host_argv[0]).parent}:/usr/bin:/bin",
            }
            command = AgentCommand(argv=host_argv, env=env, session_cwd=root, process_cwd=workspace)
        else:
            await proxy.listen_unix(sockets / PROXY_SOCKET)
            env["ANTHROPIC_BASE_URL"] = PROXY_URL
            command = Sandbox(workspace, sockets).command(["claude-agent-acp"], env)

        adapter = AcpAgentAdapter(command, session_mode="default", start_timeout=60)
        # Cancelling must interrupt a request in flight, so the idle limit is the trigger.
        limits = TurnLimits(wall=60, idle=3 if case == "cancel" else 45, cancel_grace=10)
        try:
            await adapter.start()
            profile = adapter.profile
            session = await adapter.new_session()
            turn = await run_turn(adapter, session, TRIGGER, EditsWithinRoot(root), limits)
        finally:
            await adapter.stop()
            await proxy.close()
            await model.close()
        hello = workspace / "hello.txt"
        return Outcome(
            profile=profile,
            turn=turn,
            written=hello.read_text() if hello.exists() else None,
            proxied=proxy.records,
            model_saw=model.seen,
            agent_config=f"{command.argv} {command.env}",
        )
