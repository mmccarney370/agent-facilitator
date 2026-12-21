"""Runs one agent turn under time limits and a permission policy."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from facilitator.agents.base import (
    AgentAdapter,
    AgentEvent,
    PermissionOutcome,
    PermissionRequested,
    ToolCall,
    TurnEnded,
)

Decide = Callable[[ToolCall], PermissionOutcome]
StoppedBy = Literal["agent", "idle_timeout", "time_limit"]


@dataclass(frozen=True)
class TurnLimits:
    wall: float = 45 * 60
    idle: float = 10 * 60
    # How long a cancelled agent has to acknowledge before its process is killed.
    cancel_grace: float = 10


@dataclass
class TurnResult:
    ended: TurnEnded
    stopped_by: StoppedBy
    killed: bool = False
    events: list[AgentEvent] = field(default_factory=list)
    permissions: list[tuple[ToolCall, PermissionOutcome]] = field(default_factory=list)


async def run_turn(
    adapter: AgentAdapter,
    session: str,
    text: str,
    decide: Decide,
    limits: TurnLimits | None = None,
) -> TurnResult:
    """Drive a turn to its end. If this returns `killed`, the adapter has been stopped."""
    limits = limits or TurnLimits()
    stream = adapter.prompt(session, text)
    result = TurnResult(ended=TurnEnded(reason="error"), stopped_by="agent")
    started = time.monotonic()
    grace_ends: float | None = None

    async def next_event() -> AgentEvent:
        return await anext(stream)

    pending = asyncio.create_task(next_event())
    try:
        while True:
            now = time.monotonic()
            wall_left = started + limits.wall - now
            timeout = min(limits.idle, wall_left) if grace_ends is None else grace_ends - now
            done, _ = await asyncio.wait({pending}, timeout=max(timeout, 0))
            if not done:
                if grace_ends is None:
                    result.stopped_by = "time_limit" if wall_left <= limits.idle else "idle_timeout"
                    grace_ends = time.monotonic() + limits.cancel_grace
                    await adapter.cancel(session)
                    continue
                # It ignored the cancel. Stopping the process ends the stream.
                result.killed = True
                await adapter.stop()
                result.ended = TurnEnded(reason="cancelled", detail="killed after ignoring cancel")
                return result
            event = pending.result()
            result.events.append(event)
            if isinstance(event, TurnEnded):
                result.ended = event
                return result
            if isinstance(event, PermissionRequested):
                outcome = "deny" if grace_ends is not None else decide(event.call)
                result.permissions.append((event.call, outcome))
                try:
                    await adapter.answer_permission(event.request_id, outcome)
                except KeyError:
                    pass  # The turn was cancelled first, which already answered it.
            pending = asyncio.create_task(next_event())
    finally:
        if not pending.done():
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        await stream.aclose()
