"""A scripted stand-in for the OpenAI Responses API: one shell command, then "Done."."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from aiohttp import web

from facilitator.testing.fake_model import on_this_machine


@dataclass
class FakeResponses:
    arguments: dict[str, Any]  # For Codex's exec_command tool.
    stall: bool = False  # Start an answer and never finish it.
    keys_seen: list[str] = field(default_factory=list, init=False)
    command_output: str = field(default="", init=False)  # What the agent sent back.
    _runner: web.AppRunner | None = field(default=None, init=False, repr=False)

    async def start(self) -> str:
        app = web.Application(client_max_size=64 * 1024 * 1024)
        app.router.add_post("/v1/responses", self._respond)
        on_this_machine(app)
        self._runner = web.AppRunner(app, shutdown_timeout=0.5)
        await self._runner.setup()
        await web.TCPSite(self._runner, "127.0.0.1", 0).start()
        return f"http://127.0.0.1:{self._runner.addresses[0][1]}"

    async def close(self) -> None:
        if self._runner is not None:
            await self._runner.cleanup()

    async def _respond(self, request: web.Request) -> web.StreamResponse:
        self.keys_seen.append(request.headers.get("Authorization", ""))
        body = await request.json()
        outputs = [i["output"] for i in body["input"] if i.get("type") == "function_call_output"]
        item: dict[str, Any]
        if outputs:
            self.command_output = str(outputs[-1])
            text = {"type": "output_text", "text": "Done.", "annotations": []}
            item = {"type": "message", "id": "m", "role": "assistant", "content": [text]}
        else:
            arguments = json.dumps(self.arguments)
            item = {"type": "function_call", "id": "f", "call_id": "c", "name": "exec_command"}
            item["arguments"] = arguments
        item["status"] = "completed"
        usage = {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}
        done = {"id": "r", "object": "response", "status": "completed", "output": [item]}
        reply = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await reply.prepare(request)

        async def send(kind: str, **data: Any) -> None:
            event = json.dumps({"type": kind, **data})
            await reply.write(f"event: {kind}\ndata: {event}\n\n".encode())

        await send("response.created", response={**done, "status": "in_progress", "output": []})
        if self.stall:
            await asyncio.sleep(60)
        await send("response.output_item.added", output_index=0, item=item)
        await send("response.output_item.done", output_index=0, item=item)
        await send("response.completed", response={**done, "usage": usage})
        return reply
