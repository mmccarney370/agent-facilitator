"""The interface every agent sits behind, and the events it produces.

Nothing above this module may know which agent is running. Everything carried by an
event came from the agent, so it is a claim and never evidence of what changed.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict

ToolKind = Literal[
    "read", "edit", "delete", "move", "search", "execute", "think", "fetch", "switch_mode", "other"
]
EndReason = Literal[
    "finished", "cancelled", "refused", "token_limit", "turn_limit", "error", "crashed"
]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class AgentCapabilities(_Frozen):
    resume: bool = False
    load: bool = False
    images: bool = False


class AgentProfile(_Frozen):
    name: str
    version: str
    protocol_version: int
    capabilities: AgentCapabilities


class MessageChunk(_Frozen):
    type: Literal["message_chunk"] = "message_chunk"
    text: str


class ThoughtChunk(_Frozen):
    type: Literal["thought_chunk"] = "thought_chunk"
    text: str


class ToolCall(_Frozen):
    """What an agent says it is doing. Used for policy decisions and the trace."""

    id: str
    kind: ToolKind = "other"
    title: str = ""
    status: str = "pending"
    paths: tuple[str, ...] = ()
    raw_input: Any = None


class ToolCallStarted(_Frozen):
    type: Literal["tool_call_started"] = "tool_call_started"
    call: ToolCall


class ToolCallUpdated(_Frozen):
    type: Literal["tool_call_updated"] = "tool_call_updated"
    call: ToolCall


class PlanUpdated(_Frozen):
    type: Literal["plan_updated"] = "plan_updated"
    entries: tuple[str, ...]


class PermissionRequested(_Frozen):
    type: Literal["permission_requested"] = "permission_requested"
    request_id: str
    call: ToolCall


class UsageReported(_Frozen):
    type: Literal["usage"] = "usage"
    input_tokens: int
    output_tokens: int


class TurnEnded(_Frozen):
    type: Literal["turn_ended"] = "turn_ended"
    reason: EndReason
    detail: str = ""


AgentEvent = (
    MessageChunk
    | ThoughtChunk
    | ToolCallStarted
    | ToolCallUpdated
    | PlanUpdated
    | PermissionRequested
    | UsageReported
    | TurnEnded
)

PermissionOutcome = Literal["allow", "deny"]


class AgentError(RuntimeError):
    """The agent could not be started or broke the protocol."""


class AgentAdapter(Protocol):
    @property
    def profile(self) -> AgentProfile: ...

    async def start(self) -> None: ...

    async def new_session(self) -> str: ...

    async def resume_session(self, session: str) -> bool:
        """Continue a session. Returns False if the agent does not support it."""
        ...

    def prompt(self, session: str, text: str) -> AsyncGenerator[AgentEvent]:
        """Run one turn. The last event is always exactly one `TurnEnded`.

        Close the generator when done with it, or the session stays busy.
        """
        ...

    async def answer_permission(self, request_id: str, outcome: PermissionOutcome) -> None: ...

    async def cancel(self, session: str) -> None: ...

    async def stop(self) -> None: ...
