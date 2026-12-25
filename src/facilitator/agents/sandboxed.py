"""Starts each supported agent in the sandbox, with its model behind the credential proxy."""

from __future__ import annotations

import json
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

from pydantic import SecretStr
from yarl import URL

from facilitator.agents.acp_client import AcpAgentAdapter
from facilitator.workspace.credential_proxy import CredentialProxy, Upstream
from facilitator.workspace.sandbox import PROXY_SOCKET, PROXY_URL, Sandbox
from facilitator.workspace.spending import Spending
from facilitator.workspace.whereabouts import LOOPBACK, check

Started = tuple[AcpAgentAdapter, CredentialProxy]


class NoLimit(Exception):
    """The model may cost money, and nobody set a limit."""


class CodeWouldLeave(Exception):
    """The model is not on this machine, and nobody said that the code may be sent to it."""


@asynccontextmanager
async def _started(
    workspace: Path,
    proxy: CredentialProxy,
    argv: Sequence[str],
    env: Mapping[str, str],
    mode: str,
    cloud: bool,
    base: Sandbox | None,
) -> AsyncIterator[Started]:
    host = URL(proxy.upstream.base_url).host
    if proxy.free and (cloud or (why := proxy.locked())):
        raise CodeWouldLeave(why if not cloud else "free only: nothing may be sent to the cloud")
    if host not in LOOPBACK:
        if not cloud:
            raise CodeWouldLeave(f"the owner has not allowed code to be sent to {host}")
        if proxy.spending is None:
            raise NoLimit(f"{host} may cost money, so it needs a spending limit")
    elif why := await check(proxy.upstream.base_url, proxy.model):
        # Asked again before every start, because a name can stand for another model by now.
        why = f"{proxy.model or 'the model'} is not used: {why}"
        if not cloud:
            raise CodeWouldLeave(why)
        raise NoLimit(f"{why}, and its price is not known")
    with tempfile.TemporaryDirectory(prefix="facilitator-proxy-") as sockets:
        await proxy.listen_unix(Path(sockets, PROXY_SOCKET))
        sandbox = replace(base or Sandbox(workspace), clone=workspace, proxy_dir=Path(sockets))
        command = sandbox.command(argv, env)
        adapter = AcpAgentAdapter(command, session_mode=mode, start_timeout=60)
        try:
            await adapter.start()
            yield adapter, proxy
        finally:
            await adapter.stop()
            await proxy.close()


@asynccontextmanager
async def sandboxed_claude(
    workspace: Path,
    upstream: Upstream,
    api_key: SecretStr,
    model: str | None = None,
    *,
    cloud: bool = False,
    base: Sandbox | None = None,
    spending: Spending | None = None,
    effort: str | None = None,
    free: bool = False,
    now_free: Callable[[], bool] | None = None,
    recheck: Callable[[], Awaitable[str]] | None = None,
    gate: Callable[[], Awaitable[None]] | None = None,
    paused_for: Callable[[], float] | None = None,
) -> AsyncIterator[Started]:
    """Yields a started Claude. `model` is needed when the upstream is not Anthropic's.

    `cloud` is the owner's permission to send the project's code to a model elsewhere. `base`
    holds the image and tools that the project needs. A model elsewhere also needs `spending`.
    `free` is the lock of a project that is free only: the proxy then refuses all of that.
    """
    proxy = CredentialProxy(
        upstream, api_key, spending=spending, model=model,
        free=free, now_free=now_free, recheck=recheck, gate=gate, paused_for=paused_for,
    )  # fmt: skip
    env = {
        "ANTHROPIC_API_KEY": proxy.placeholder,
        "ANTHROPIC_BASE_URL": PROXY_URL,
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    }
    if spending is not None:
        # The longest possible reply is set aside each time. The usual 128,000 tokens would stop
        # the work while there is still money left.
        env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = "32000"
    if gate is not None:
        # A request can wait at the gate for hours. Claude would give it up after ten minutes.
        env["API_TIMEOUT_MS"] = str(24 * 3600 * 1000)
    if effort is not None:
        # Said each time: for a model that it does not know yet, Claude would take "high".
        env["CLAUDE_CODE_EFFORT_LEVEL"] = effort
    if model is not None:
        # Claude also uses smaller models for side tasks, so name the same one for all.
        for name in ("MODEL", "DEFAULT_OPUS_MODEL", "DEFAULT_SONNET_MODEL", "DEFAULT_HAIKU_MODEL"):
            env[f"ANTHROPIC_{name}"] = model
    async with _started(
        workspace, proxy, ["claude-agent-acp"], env, "default", cloud, base
    ) as started:
        yield started


@asynccontextmanager
async def sandboxed_codex(
    workspace: Path,
    upstream: Upstream,
    api_key: SecretStr,
    model: str,
    *,
    ask: bool = True,
    cloud: bool = False,
    base: Sandbox | None = None,
    spending: Spending | None = None,
    free: bool = False,
    now_free: Callable[[], bool] | None = None,
    recheck: Callable[[], Awaitable[str]] | None = None,
    gate: Callable[[], Awaitable[None]] | None = None,
    paused_for: Callable[[], float] | None = None,
) -> AsyncIterator[Started]:
    """Yields a started Codex.

    With `ask` it asks before every edit. Its own command sandbox cannot start inside ours,
    so a command fails unless the model thinks to ask for it to run without that sandbox.
    Without `ask` everything runs and nothing is asked: only the container holds it back.
    """
    mode = "read-only" if ask else "agent-full-access"
    proxy = CredentialProxy(
        upstream, api_key, spending=spending, model=model,
        free=free, now_free=now_free, recheck=recheck, gate=gate, paused_for=paused_for,
    )  # fmt: skip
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
    async with _started(workspace, proxy, ["codex-acp"], env, mode, cloud, base) as started:
        yield started
