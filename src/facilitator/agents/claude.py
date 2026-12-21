"""Starts the Claude agent in the sandbox, with its model behind the credential proxy."""

from __future__ import annotations

import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from pydantic import SecretStr

from facilitator.agents.acp_client import AcpAgentAdapter
from facilitator.workspace.credential_proxy import CredentialProxy, Upstream
from facilitator.workspace.sandbox import PROXY_SOCKET, PROXY_URL, Sandbox


@asynccontextmanager
async def sandboxed_claude(
    workspace: Path, upstream: Upstream, api_key: SecretStr, model: str | None = None
) -> AsyncIterator[tuple[AcpAgentAdapter, CredentialProxy]]:
    """Yields a started agent. `model` is needed when the upstream is not Anthropic's."""
    proxy = CredentialProxy(upstream, api_key)
    env = {
        "ANTHROPIC_API_KEY": proxy.placeholder,
        "ANTHROPIC_BASE_URL": PROXY_URL,
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    }
    if model is not None:
        # Claude also uses smaller models for side tasks, so name the same one for all.
        for name in ("MODEL", "DEFAULT_OPUS_MODEL", "DEFAULT_SONNET_MODEL", "DEFAULT_HAIKU_MODEL"):
            env[f"ANTHROPIC_{name}"] = model
    with tempfile.TemporaryDirectory(prefix="facilitator-proxy-") as sockets:
        await proxy.listen_unix(Path(sockets, PROXY_SOCKET))
        command = Sandbox(workspace, Path(sockets)).command(["claude-agent-acp"], env)
        adapter = AcpAgentAdapter(command, session_mode="default", start_timeout=60)
        try:
            await adapter.start()
            yield adapter, proxy
        finally:
            await adapter.stop()
            await proxy.close()
