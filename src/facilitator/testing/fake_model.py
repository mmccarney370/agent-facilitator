"""A scripted stand-in for the Anthropic Messages API.

It lets the real Claude agent run end to end with no account and no cost. When a prompt
contains `trigger`, it answers with one tool call; after that it answers in plain text.
"""

from __future__ import annotations

import json
from asyncio import Event
from dataclasses import dataclass, field
from typing import Any

from aiohttp import web


@dataclass
class SeenRequest:
    path: str
    query: str
    headers: dict[str, str]
    tools: int = 0
    model: str = ""
    effort: str = ""


def on_this_machine(app: web.Application) -> None:
    """Lets a stand-in say, as Ollama does, that every model asked for is on this machine.

    Without this no agent is started on it: a server that says nothing has not said that.
    """
    named: set[str] = set()

    async def show(request: web.Request) -> web.Response:
        named.add((await request.json())["model"])
        return web.json_response({})

    async def tags(_: web.Request) -> web.Response:
        models = [{"name": one, "size": 5 * 2**30, "digest": "fake"} for one in sorted(named)]
        models += [{"name": f"{one}:latest", "size": 5 * 2**30} for one in named if ":" not in one]
        return web.json_response({"models": models})

    async def version(_: web.Request) -> web.Response:
        return web.json_response({"version": "0.0.0"})

    app.router.add_get("/api/version", version)
    app.router.add_post("/api/show", show)
    app.router.add_get("/api/tags", tags)


@dataclass
class FakeModel:
    trigger: str
    tool: str
    tool_input: dict[str, Any]
    final_text: str = "The scripted model is done."
    # Go silent partway through the tool call. It must be before the block ends, because
    # Claude runs a tool as soon as its block is complete, without waiting for the rest.
    stall: bool = False
    stalled: Event = field(default_factory=Event)
    seen: list[SeenRequest] = field(default_factory=list)
    _runner: web.AppRunner | None = None

    async def start(self) -> str:
        app = web.Application(client_max_size=64 * 1024 * 1024)
        app.router.add_post("/v1/messages", self._messages)
        app.router.add_post("/v1/messages/count_tokens", self._count)
        on_this_machine(app)
        self._runner = web.AppRunner(app, access_log=None, shutdown_timeout=1)
        await self._runner.setup()
        await web.TCPSite(self._runner, "127.0.0.1", 0).start()
        return f"http://127.0.0.1:{self._runner.addresses[0][1]}"

    async def close(self) -> None:
        if self._runner is not None:
            await self._runner.cleanup()

    def _see(self, request: web.Request) -> None:
        headers = {name.lower(): value for name, value in request.headers.items()}
        self.seen.append(SeenRequest(request.path, request.query_string, headers))

    async def _count(self, request: web.Request) -> web.Response:
        self._see(request)
        return web.json_response({"input_tokens": 1})

    def _reply(self, body: dict[str, Any]) -> dict[str, Any]:
        tools = {tool.get("name") for tool in body.get("tools", [])}
        conversation = json.dumps(body["messages"])
        asked = self.trigger in conversation and '"tool_result"' not in conversation
        if asked and self.tool in tools:
            return {
                "type": "tool_use", "id": "toolu_fake_1", "name": self.tool,
                "input": self.tool_input,
            }  # fmt: skip
        return {"type": "text", "text": self.final_text}

    async def _messages(self, request: web.Request) -> web.StreamResponse:
        self._see(request)
        body = await request.json()
        self.seen[-1].tools = len(body.get("tools", []))
        self.seen[-1].model = body.get("model", "")
        self.seen[-1].effort = (body.get("output_config") or {}).get("effort", "")
        block = self._reply(body)
        stop = "tool_use" if block["type"] == "tool_use" else "end_turn"
        message = {
            "id": f"msg_fake_{len(self.seen)}", "type": "message", "role": "assistant",
            "model": body["model"], "content": [block], "stop_reason": stop,
            "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 5},
        }  # fmt: skip
        if not body.get("stream"):
            return web.json_response(message)

        response = web.StreamResponse(headers={"content-type": "text/event-stream"})
        await response.prepare(request)
        if block["type"] == "tool_use":
            empty = {**block, "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
        else:
            empty = {**block, "text": ""}
            delta = {"type": "text_delta", "text": block["text"]}
        events: list[dict[str, Any]] = [
            {"type": "message_start", "message": {**message, "content": [], "stop_reason": None}},
            {"type": "content_block_start", "index": 0, "content_block": empty},
            {"type": "content_block_delta", "index": 0, "delta": delta},
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": stop, "stop_sequence": None},
                "usage": {"output_tokens": 5},
            },
            {"type": "message_stop"},
        ]
        for event in events:
            if self.stall and block["type"] == "tool_use" and event["type"] == "content_block_stop":
                self.stalled.set()
                await Event().wait()
            await response.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())
        await response.write_eof()
        return response
