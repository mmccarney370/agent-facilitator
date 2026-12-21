"""Starts an agent process with an exact environment and stops its whole process group.

The ACP SDK can spawn agents too, but it always passes on the caller's HOME, caps a
message at 64 KiB by default, and signals only the direct child.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
from collections import deque
from collections.abc import Awaitable, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from pathlib import Path

MAX_MESSAGE_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class AgentCommand:
    argv: Sequence[str]
    # The complete environment. Nothing is inherited from the facilitator.
    env: Mapping[str, str]
    # The working directory as the agent sees it, which differs inside a container.
    session_cwd: str
    process_cwd: Path | None = None
    # Runs on stop. Killing `docker run` does not kill its container, so this must.
    cleanup: Callable[[], Awaitable[None]] | None = field(default=None, compare=False)
    # Holds every process of the agent still while the block runs.
    frozen: Callable[[], AbstractAsyncContextManager[None]] = field(
        default=contextlib.nullcontext, compare=False
    )


class AgentProcess:
    def __init__(self, process: asyncio.subprocess.Process, command: AgentCommand) -> None:
        if process.stdin is None or process.stdout is None or process.stderr is None:
            raise RuntimeError("agent process needs piped stdio")
        self.stdin = process.stdin
        self.stdout = process.stdout
        self._stderr = process.stderr
        self._process = process
        self._command = command
        self._stderr_tail: deque[bytes] = deque(maxlen=16)
        self._drain = asyncio.create_task(self._drain_stderr())

    @classmethod
    async def spawn(cls, command: AgentCommand) -> AgentProcess:
        process = await asyncio.create_subprocess_exec(
            *command.argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=dict(command.env),
            cwd=command.process_cwd,
            limit=MAX_MESSAGE_BYTES,
            start_new_session=True,
        )
        return cls(process, command)

    async def _drain_stderr(self) -> None:
        # An unread stderr pipe fills up and blocks the agent.
        while chunk := await self._stderr.read(4096):
            self._stderr_tail.append(chunk)

    async def describe_exit(self) -> str:
        """Exit status and recent stderr, for a process that has closed its output."""
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._process.wait(), 1)
            await asyncio.wait_for(asyncio.shield(self._drain), 1)
        tail = b"".join(self._stderr_tail).decode(errors="replace").strip()
        return f"exit status {self._process.returncode}; stderr: {tail[-2000:] or '(empty)'}"

    async def stop(self, grace: float = 2.0) -> None:
        try:
            with contextlib.suppress(OSError):
                self.stdin.close()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._process.wait(), grace)
            if self._process.returncode is None:
                self._signal_group(signal.SIGTERM)
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._process.wait(), grace)
            # Always finish with SIGKILL: children can outlive the process we started.
            self._signal_group(signal.SIGKILL)
            await self._process.wait()
        finally:
            self._drain.cancel()
            if self._command.cleanup is not None:
                await self._command.cleanup()

    def _signal_group(self, sig: signal.Signals) -> None:
        # start_new_session made the child a group leader, so its pid is the group id.
        with contextlib.suppress(ProcessLookupError):
            os.killpg(self._process.pid, sig)
