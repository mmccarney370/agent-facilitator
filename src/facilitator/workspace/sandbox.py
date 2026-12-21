"""Runs an agent in a container whose only way out is the credential proxy's socket.

The container has no network at all. The proxy listens on a unix socket that is mounted
in, and the image's entrypoint makes it available on the container's own localhost.
"""

from __future__ import annotations

import asyncio
import os
import secrets
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

from facilitator.agents.process import AgentCommand

IMAGE = "agent-facilitator-sandbox:dev"
WORKSPACE = "/workspace"
PROXY_DIR = "/run/facilitator"
PROXY_SOCKET = "proxy.sock"
PROXY_URL = "http://127.0.0.1:8080"
HOME = "/home/agent"


@dataclass(frozen=True)
class Sandbox:
    clone: Path
    # A directory holding only the proxy's socket, or None for a container with no exit.
    proxy_dir: Path | None = None
    image: str = IMAGE
    memory: str = "4g"
    cpus: float = 2
    pids: int = 512
    # What a project needs to run: folders to mount read-only, by their path inside, and settings.
    # The agent can read all of it.
    tools: Mapping[str, Path] = field(default_factory=dict)
    settings: Mapping[str, str] = field(default_factory=dict)
    # Files and folders of the clone that the agent may read and not change.
    locked: Sequence[str] = ()

    def run_args(self, name: str, argv: Sequence[str], env: Mapping[str, str]) -> list[str]:
        uid, gid = os.getuid(), os.getgid()
        if uid == 0:
            raise RuntimeError("refusing to run the sandbox as root")
        args = [
            "docker", "run", "--rm", "--interactive", "--init", "--name", name,
            "--network", "none",
            "--user", f"{uid}:{gid}",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--read-only",
            "--tmpfs", f"/tmp:rw,nosuid,nodev,size=1g,uid={uid},gid={gid}",  # noqa: S108
            "--tmpfs", f"{HOME}:rw,nosuid,nodev,size=1g,uid={uid},gid={gid}",
            "--memory", self.memory, "--memory-swap", self.memory,
            "--cpus", str(self.cpus),
            "--cpu-shares", "128",  # An eighth of the default: give way to other work.
            "--pids-limit", str(self.pids),
            "--mount", _bind(self.clone, WORKSPACE),
            "--workdir", WORKSPACE,
            "--env", f"HOME={HOME}",
        ]  # fmt: skip
        if self.proxy_dir is not None:
            args += ["--mount", _bind(self.proxy_dir, PROXY_DIR) + ",readonly"]
        for name_inside in self.locked:
            locked = _bind(self.clone / name_inside, f"{WORKSPACE}/{name_inside}")
            args += ["--mount", locked + ",readonly"]
        for target, source in self.tools.items():
            args += ["--mount", _bind(source, target) + ",readonly"]
        for key, value in {**self.settings, **env}.items():
            args += ["--env", f"{key}={value}"]
        return [*args, self.image, *argv]

    def command(self, argv: Sequence[str], env: Mapping[str, str]) -> AgentCommand:
        name = f"facilitator-{secrets.token_hex(6)}"
        return AgentCommand(
            argv=self.run_args(name, argv, env),
            env=docker_env(),
            session_cwd=WORKSPACE,
            cleanup=lambda: _remove(name),
            frozen=lambda: _frozen(name),
        )


def docker_env() -> dict[str, str]:
    """What the docker command itself needs. None of it reaches the container."""
    names = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT", "XDG_RUNTIME_DIR")
    return {name: os.environ[name] for name in names if name in os.environ}


def _bind(source: Path, target: str) -> str:
    path = str(source.resolve(strict=True))
    if "," in path or '"' in path:
        raise ValueError(f"docker cannot mount a path with a comma or quote: {path}")
    return f"type=bind,source={path},target={target}"


async def _docker(*args: str) -> int:
    process = await asyncio.create_subprocess_exec(
        "docker", *args,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, env=docker_env(),
    )  # fmt: skip
    return await process.wait()


async def _remove(name: str) -> None:
    await _docker("rm", "--force", name)


@asynccontextmanager
async def _frozen(name: str) -> AsyncIterator[None]:
    if await _docker("pause", name):
        raise RuntimeError(f"could not freeze container {name}")
    try:
        yield
    finally:
        await _docker("unpause", name)
