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
StoppedBy = Literal["agent", "idle_timeout", "time_limit", "change_limit"]


@dataclass(frozen=True)
class TurnLimits:
    wall: float = 45 * 60
    idle: float = 10 * 60
    # How long a cancelled agent has to acknowledge before its process is killed.
    cancel_grace: float = 10
    # How often to ask whether the agent has changed too much.
    poll: float = 15


@dataclass
class TurnResult:
    ended: TurnEnded
    stopped_by: StoppedBy
    killed: bool = False
    events: list[AgentEvent] = field(default_factory=list)
    permissions: list[tuple[ToolCall, PermissionOutcome]] = field(default_factory=list)


async def _ask(question: Callable[[], bool], limit: float) -> bool:
    try:
        return await asyncio.wait_for(asyncio.to_thread(question), limit)
    except TimeoutError:
        return True  # Too much to even look at.


async def run_turn(
    adapter: AgentAdapter,
    session: str,
    text: str,
    decide: Decide,
    limits: TurnLimits | None = None,
    changed_too_much: Callable[[], bool] = lambda: False,
) -> TurnResult:
    """Drive a turn to its end. If this returns `killed`, the adapter has been stopped."""
    limits = limits or TurnLimits()
    stream = adapter.prompt(session, text)
    result = TurnResult(ended=TurnEnded(reason="error"), stopped_by="agent")
    started = last_event = last_poll = time.monotonic()
    grace_ends: float | None = None

    async def next_event() -> AgentEvent:
        return await anext(stream)

    def over() -> bool:
        return pending.done() and isinstance(pending.result(), TurnEnded)

    pending = asyncio.create_task(next_event())
    try:
        while True:
            due: dict[StoppedBy, float] = {
                "time_limit": started + limits.wall,
                "idle_timeout": last_event + limits.idle,
            }
            wake = min(*due.values(), last_poll + limits.poll) if grace_ends is None else grace_ends
            await asyncio.wait({pending}, timeout=max(wake - time.monotonic(), 0))
            now = time.monotonic()
            if grace_ends is None:
                reason = next((name for name, when in due.items() if now >= when), None)
                if reason is None and now >= last_poll + limits.poll:
                    if await _ask(changed_too_much, limits.poll):
                        reason = "change_limit"
                    last_poll = time.monotonic()
                if reason is not None and not over():
                    result.stopped_by = reason
                    grace_ends = now + limits.cancel_grace
                    await adapter.cancel(session)
            if grace_ends is not None and now >= grace_ends and not over():
                # It ignored the cancel. Stopping the process ends the stream.
                result.killed = True
                await adapter.stop()
                result.ended = TurnEnded(reason="cancelled", detail="killed after ignoring cancel")
                return result
            if not pending.done():
                continue
            last_event = now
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
