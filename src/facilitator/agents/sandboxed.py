"""Starts each supported agent in the sandbox, with its model behind the credential proxy."""

from __future__ import annotations

import json
import tempfile
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

from pydantic import SecretStr

from facilitator.agents.acp_client import AcpAgentAdapter
from facilitator.workspace.credential_proxy import CredentialProxy, Upstream
from facilitator.workspace.sandbox import PROXY_SOCKET, PROXY_URL, Sandbox

Started = tuple[AcpAgentAdapter, CredentialProxy]


@asynccontextmanager
async def _started(
    workspace: Path, proxy: CredentialProxy, argv: Sequence[str], env: Mapping[str, str], mode: str
) -> AsyncIterator[Started]:
    with tempfile.TemporaryDirectory(prefix="facilitator-proxy-") as sockets:
        await proxy.listen_unix(Path(sockets, PROXY_SOCKET))
        command = Sandbox(workspace, Path(sockets)).command(argv, env)
        adapter = AcpAgentAdapter(command, session_mode=mode, start_timeout=60)
        try:
            await adapter.start()
            yield adapter, proxy
        finally:
            await adapter.stop()
            await proxy.close()


@asynccontextmanager
async def sandboxed_claude(
    workspace: Path, upstream: Upstream, api_key: SecretStr, model: str | None = None
) -> AsyncIterator[Started]:
    """Yields a started Claude. `model` is needed when the upstream is not Anthropic's."""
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
    async with _started(workspace, proxy, ["claude-agent-acp"], env, "default") as started:
        yield started


@asynccontextmanager
async def sandboxed_codex(
    workspace: Path,
    upstream: Upstream,
    api_key: SecretStr,
    model: str,
    *,
    ask: bool = True,
) -> AsyncIterator[Started]:
    """Yields a started Codex.

    With `ask` it asks before every edit. Its own command sandbox cannot start inside ours,
    so a command fails unless the model thinks to ask for it to run without that sandbox.
    Without `ask` everything runs and nothing is asked: only the container holds it back.
    """
    mode = "read-only" if ask else "agent-full-access"
    proxy = CredentialProxy(upstream, api_key)
    provider = {
        "name": "facilitator",
        "base_url": f"{PROXY_URL}/v1",
        "env_key": "FACILITATOR_TOKEN",
        "wire_api": "responses",
        "supports_websockets": False,
    }
    config = {
        "model": model,
        "model_provider": "facilitator",
        "model_providers": {"facilitator": provider},
    }
    env = {
        "FACILITATOR_TOKEN": proxy.placeholder,
        "CODEX_CONFIG": json.dumps(config),
        "MODEL_PROVIDER": "facilitator",
        "NO_BROWSER": "1",
    }
    async with _started(workspace, proxy, ["codex-acp"], env, mode) as started:
        yield started
