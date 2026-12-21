"""Drives any agent that speaks the Agent Client Protocol (ACP) over stdio."""

from __future__ import annotations

import asyncio
import contextlib
import itertools
from collections.abc import AsyncGenerator
from typing import Any

from acp import PROTOCOL_VERSION, RequestError
from acp.client.connection import ClientSideConnection
from acp.schema import (
    AgentMessageChunk,
    AgentPlanUpdate,
    AgentThoughtChunk,
    AllowedOutcome,
    ClientCapabilities,
    DeniedOutcome,
    Implementation,
    PermissionOption,
    PromptResponse,
    RequestPermissionResponse,
    SessionModeState,
    TextContentBlock,
    ToolCallProgress,
    ToolCallStart,
    ToolCallUpdate,
)

from facilitator import __version__
from facilitator.agents.base import (
    AgentCapabilities,
    AgentError,
    AgentEvent,
    AgentProfile,
    EndReason,
    MessageChunk,
    PermissionOutcome,
    PermissionRequested,
    PlanUpdated,
    ThoughtChunk,
    ToolCall,
    ToolCallStarted,
    ToolCallUpdated,
    TurnEnded,
    UsageReported,
)
from facilitator.agents.process import AgentCommand, AgentProcess

_END_REASONS: dict[str, EndReason] = {
    "end_turn": "finished",
    "cancelled": "cancelled",
    "refusal": "refused",
    "max_tokens": "token_limit",
    "max_turn_requests": "turn_limit",
}


class _Turn:
    """State for the one turn in progress on a session."""

    def __init__(self) -> None:
        self.events: asyncio.Queue[AgentEvent] = asyncio.Queue()
        self.calls: dict[str, ToolCall] = {}

    def merge_call(self, update: ToolCallStart | ToolCallProgress | ToolCallUpdate) -> ToolCall:
        """Apply a partial update. Later updates omit fields that did not change."""
        old = self.calls.get(update.tool_call_id, ToolCall(id=update.tool_call_id))
        paths = [location.path for location in update.locations or []]
        paths += [item.path for item in update.content or [] if item.type == "diff"]
        call = ToolCall(
            id=old.id,
            kind=update.kind or old.kind,
            title=update.title or old.title,
            status=update.status or old.status,
            # Keep every path ever mentioned, so a later update cannot hide an earlier one.
            paths=tuple(dict.fromkeys([*old.paths, *paths])),
            raw_input=update.raw_input if update.raw_input is not None else old.raw_input,
        )
        self.calls[call.id] = call
        return call


class _Client:
    """Receives the agent's callbacks.

    The fs and terminal capabilities are not advertised, so agents use their own tools
    inside the sandbox. A request for them is refused by the SDK as an unknown method.
    """

    def __init__(self) -> None:
        self.turns: dict[str, _Turn] = {}
        self._permissions: dict[str, tuple[str, asyncio.Future[PermissionOutcome]]] = {}
        self._ids = itertools.count(1)

    async def session_update(self, session_id: str, update: Any, **_: Any) -> None:
        turn = self.turns.get(session_id)
        if turn is None:
            return
        event: AgentEvent | None = None
        match update:
            case AgentMessageChunk(content=TextContentBlock(text=text)):
                event = MessageChunk(text=text)
            case AgentThoughtChunk(content=TextContentBlock(text=text)):
                event = ThoughtChunk(text=text)
            case ToolCallStart():
                event = ToolCallStarted(call=turn.merge_call(update))
            case ToolCallProgress():
                event = ToolCallUpdated(call=turn.merge_call(update))
            case AgentPlanUpdate():
                event = PlanUpdated(entries=tuple(entry.content for entry in update.entries))
        if event is not None:
            turn.events.put_nowait(event)

    async def auth_status_update(self, **_: Any) -> None:
        """Agents report their login state. The facilitator manages credentials itself."""

    async def ext_notification(self, method: str, params: dict[str, Any]) -> None:
        """Vendor extensions are ignored."""

    async def request_permission(
        self, session_id: str, tool_call: ToolCallUpdate, options: list[PermissionOption], **_: Any
    ) -> RequestPermissionResponse:
        turn = self.turns.get(session_id)
        if turn is None:
            return RequestPermissionResponse(outcome=DeniedOutcome())
        request_id = f"perm-{next(self._ids)}"
        answer: asyncio.Future[PermissionOutcome] = asyncio.get_running_loop().create_future()
        self._permissions[request_id] = (session_id, answer)
        turn.events.put_nowait(
            PermissionRequested(request_id=request_id, call=turn.merge_call(tool_call))
        )
        try:
            outcome = await answer
        except asyncio.CancelledError:
            if not answer.cancelled():
                raise
            return RequestPermissionResponse(outcome=DeniedOutcome())
        finally:
            self._permissions.pop(request_id, None)
        # Never pick an "always" option: it would let the agent skip the policy next time.
        wanted = "allow_once" if outcome == "allow" else "reject_once"
        for option in options:
            if option.kind == wanted:
                return RequestPermissionResponse(outcome=AllowedOutcome(option_id=option.option_id))
        return RequestPermissionResponse(outcome=DeniedOutcome())

    def answer(self, request_id: str, outcome: PermissionOutcome) -> None:
        entry = self._permissions.get(request_id)
        if entry is None or entry[1].done():
            raise KeyError(f"no open permission request {request_id}")
        entry[1].set_result(outcome)

    def drop_permissions(self, session_id: str) -> None:
        for owner, answer in list(self._permissions.values()):
            if owner == session_id and not answer.done():
                answer.cancel()


class AcpAgentAdapter:
    """`session_mode` is the agent's own name for the mode in which it asks first.

    Agents may default to approving their own actions. Claude's adapter does, and needs
    "default" here. A session that cannot be put in the requested mode is refused.
    """

    def __init__(
        self,
        command: AgentCommand,
        *,
        session_mode: str | None = None,
        start_timeout: float = 30.0,
    ) -> None:
        self._command = command
        self._session_mode = session_mode
        self._start_timeout = start_timeout
        self._client = _Client()
        self._process: AgentProcess | None = None
        self._connection: ClientSideConnection | None = None
        self._profile: AgentProfile | None = None
        self._takes_titles = False

    @property
    def command(self) -> AgentCommand:
        return self._command

    @property
    def profile(self) -> AgentProfile:
        if self._profile is None:
            raise AgentError("agent has not been started")
        return self._profile

    @property
    def _conn(self) -> ClientSideConnection:
        if self._connection is None:
            raise AgentError("agent is not running")
        return self._connection

    async def start(self) -> None:
        if self._process is not None:
            raise AgentError("agent is already running")
        try:
            self._process = await AgentProcess.spawn(self._command)
        except OSError as exc:
            raise AgentError(f"could not start {self._command.argv[0]}: {exc}") from exc
        # The SDK's Client protocol lists every optional method; it accepts partial clients.
        client: Any = self._client
        self._connection = ClientSideConnection(
            client,
            self._process.stdin,
            self._process.stdout,
            use_unstable_protocol=True,  # Only so that auth/status_update is understood.
        )
        try:
            reply = await asyncio.wait_for(
                self._connection.initialize(
                    protocol_version=PROTOCOL_VERSION,
                    client_capabilities=ClientCapabilities(),
                    client_info=Implementation(name="agent-facilitator", version=__version__),
                ),
                self._start_timeout,
            )
            if reply.protocol_version != PROTOCOL_VERSION:
                raise AgentError(f"agent wants ACP version {reply.protocol_version}")
        except BaseException as exc:
            crashed = isinstance(exc, ConnectionError)
            detail = await self._process.describe_exit() if crashed else str(exc)
            await self.stop()
            if isinstance(exc, AgentError) or not isinstance(exc, Exception):
                raise
            raise AgentError(f"agent did not initialize: {type(exc).__name__}: {detail}") from exc
        info, caps = reply.agent_info, reply.agent_capabilities
        sessions = caps.session_capabilities if caps else None
        prompts = caps.prompt_capabilities if caps else None
        self._takes_titles = bool(sessions and sessions.title is not None)
        self._profile = AgentProfile(
            name=info.name if info else self._command.argv[0],
            version=info.version if info else "unknown",
            protocol_version=reply.protocol_version,
            capabilities=AgentCapabilities(
                resume=bool(sessions and sessions.resume is not None),
                load=bool(caps and caps.load_session),
                images=bool(prompts and prompts.image),
            ),
        )

    async def new_session(self) -> str:
        reply = await self._conn.new_session(cwd=self._command.session_cwd, mcp_servers=[])
        await self._set_mode(reply.session_id, reply.modes)
        if self._takes_titles:
            # Claude's adapter otherwise has the model invent a title. A local model spent
            # minutes thinking about one while the real request waited behind it.
            await self._conn.set_session_title(session_id=reply.session_id, title="Facilitator")
        return reply.session_id

    async def _set_mode(self, session: str, modes: SessionModeState | None) -> None:
        if self._session_mode is None:
            return
        offered = [mode.id for mode in modes.available_modes] if modes else []
        if self._session_mode not in offered:
            raise AgentError(f"agent has no mode {self._session_mode!r}; it offers {offered}")
        await self._conn.set_session_mode(session_id=session, mode_id=self._session_mode)

    async def resume_session(self, session: str) -> bool:
        caps = self.profile.capabilities
        if caps.resume:
            resumed = await self._conn.resume_session(
                cwd=self._command.session_cwd, session_id=session, mcp_servers=[]
            )
            await self._set_mode(session, resumed.modes)
        elif caps.load:
            loaded = await self._conn.load_session(
                cwd=self._command.session_cwd, session_id=session, mcp_servers=[]
            )
            await self._set_mode(session, loaded.modes)
        else:
            return False
        return True

    async def prompt(self, session: str, text: str) -> AsyncGenerator[AgentEvent]:
        if session in self._client.turns:
            raise AgentError(f"session {session} already has a turn in progress")
        connection, process = self._conn, self._process
        assert process is not None  # noqa: S101 - set whenever _conn is
        turn = self._client.turns[session] = _Turn()
        request = asyncio.create_task(
            connection.prompt(session_id=session, prompt=[TextContentBlock(type="text", text=text)])
        )
        try:
            while True:
                getter = asyncio.create_task(turn.events.get())
                await asyncio.wait({getter, request}, return_when=asyncio.FIRST_COMPLETED)
                if getter.done():
                    yield getter.result()
                    continue
                getter.cancel()
                break
            # The SDK delivers every update before the reply, so the queue is now complete.
            while not turn.events.empty():
                yield turn.events.get_nowait()
            for event in await self._finish(request, process):
                yield event
        finally:
            self._client.drop_permissions(session)
            self._client.turns.pop(session, None)
            if not request.done():
                request.cancel()

    @staticmethod
    async def _finish(
        request: asyncio.Task[PromptResponse], process: AgentProcess
    ) -> list[AgentEvent]:
        try:
            reply = request.result()
        except RequestError as exc:
            return [TurnEnded(reason="error", detail=f"{exc} {exc.data or ''}".strip())]
        except ConnectionError:
            return [TurnEnded(reason="crashed", detail=await process.describe_exit())]
        events: list[AgentEvent] = []
        if reply.usage is not None:
            events.append(
                UsageReported(
                    input_tokens=reply.usage.input_tokens, output_tokens=reply.usage.output_tokens
                )
            )
        events.append(TurnEnded(reason=_END_REASONS[reply.stop_reason]))
        return events

    async def answer_permission(self, request_id: str, outcome: PermissionOutcome) -> None:
        self._client.answer(request_id, outcome)

    async def cancel(self, session: str) -> None:
        # ACP requires open permission requests to be answered as cancelled.
        self._client.drop_permissions(session)
        with contextlib.suppress(ConnectionError):
            await self._conn.cancel(session_id=session)

    async def stop(self) -> None:
        connection, process = self._connection, self._process
        self._connection = self._process = None
        try:
            if connection is not None:
                await connection.close()
        finally:
            if process is not None:
                await process.stop()
