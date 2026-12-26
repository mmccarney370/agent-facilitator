"""Asking a local model for the planner. The server here is a made-up one in this process."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web

from facilitator.planner.local import ATTEMPTS, REPLY, Local
from facilitator.verify.reviewer import NoAnswer

FORM = {"title": "contradiction", "type": "object"}
QUICK = {"title": "same", "type": "object"}
Replies = Callable[[dict[str, Any]], list[dict[str, Any]]]


def says(content: str = "", thinking: str = "") -> dict[str, Any]:
    return {"message": {"content": content, "thinking": thinking}}


END = {"done": True, "done_reason": "stop", "eval_count": 7, "prompt_eval_count": 9}


def with_server(
    replies: Replies, kept: Path, use: Callable[[Local], Awaitable[Any]]
) -> tuple[Any, list[dict[str, Any]]]:
    """What `use` gives, and every request that the server got."""
    got: list[dict[str, Any]] = []

    async def chat(request: web.Request) -> web.StreamResponse:
        body = await request.json()
        got.append(body)
        if (parts := replies(body)) and "status" in parts[0]:
            return web.json_response(parts[0], status=parts[0]["status"])
        reply = web.StreamResponse()
        await reply.prepare(request)
        for part in parts:
            await reply.write(json.dumps(part).encode() + b"\n")
        return reply

    async def unload(request: web.Request) -> web.Response:
        got.append(await request.json())
        return web.json_response({"done": True})

    async def all() -> Any:
        app = web.Application()
        app.router.add_post("/api/chat", chat)
        app.router.add_post("/api/generate", unload)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        assert site._server is not None
        port = site._server.sockets[0].getsockname()[1]  # type: ignore[attr-defined]
        try:
            return await use(Local(f"http://127.0.0.1:{port}", "a model", kept, thought=100))
        finally:
            await runner.cleanup()

    return asyncio.run(all()), got


def test_sorting_does_not_think_and_nothing_is_asked_twice(tmp_path: Path) -> None:
    kept = tmp_path / "kept.jsonl"

    async def use(ask: Local) -> Any:
        first = await ask("Which?", QUICK, 3)
        again = Local(ask.url, ask.model, kept, thought=100)  # As after a stop.
        return first, await again("Which?", QUICK, 3)

    replies = [says('{"a":'), says(" 1}"), END]
    (first, second), got = with_server(lambda _: replies, kept, use)
    assert first == second == {"a": 1}
    (one,) = got
    assert one["think"] is False and one["format"] == QUICK and one["options"] == {"seed": 3}
    assert kept.stat().st_mode & 0o777 == 0o600


def test_a_call_that_mends_or_repeats_thinks_only_if_the_first_one_does(tmp_path: Path) -> None:
    titles = ["open", "mend open", "same again", "habit", "habit again", "mend contradiction"]

    async def use(ask: Local) -> None:
        for title in titles:
            await ask("Which?", {"title": title}, 3)

    _, got = with_server(lambda _: [says('{"a": 1}'), END], tmp_path / "kept", use)
    assert [one["think"] for one in got] == [False, False, False, True, True, True]


def test_long_thoughts_are_stopped_and_not_lost(tmp_path: Path) -> None:
    def replies(body: dict[str, Any]) -> list[dict[str, Any]]:
        if body["think"]:
            return [says(thinking="It rains. ")] * 50 + [says('{"late": 1}'), END]
        return [says('{"from notes": 1}'), END]

    reply, got = with_server(replies, tmp_path / "kept", lambda ask: ask("Which?", FORM, 0))
    assert reply == {"from notes": 1}
    assert [one["think"] for one in got] == [True, False]
    told = got[1]["messages"][0]["content"]
    assert told.startswith("Which?") and told.count("It rains.") == 10


def test_a_short_thought_answers_by_itself(tmp_path: Path) -> None:
    replies = [says(thinking="Easy."), says('{"a": 1}'), END]
    reply, got = with_server(
        lambda _: replies, tmp_path / "kept", lambda ask: ask("Which?", FORM, 0)
    )
    assert reply == {"a": 1} and len(got) == 1


@pytest.mark.parametrize("broken", ["[1]", '{"a": ', "x" * (2 * REPLY)])
def test_an_unusable_reply_gets_other_chances_without_thinking(tmp_path: Path, broken: str) -> None:
    async def use(ask: Local) -> None:
        with pytest.raises(NoAnswer):
            await ask("Which?", FORM, 5)

    parts = [says(broken[n : n + 1000]) for n in range(0, len(broken), 1000)]
    _, got = with_server(lambda _: [*parts, END], tmp_path / "kept", use)
    assert [one["think"] for one in got] == [True] + [False] * (ATTEMPTS - 1)
    assert [one["options"]["seed"] for one in got] == [5, 1005, 2005]
    rows = [json.loads(row) for row in (tmp_path / "kept").read_text().splitlines()]
    assert all(("ran on" in row["ended"]) is (len(broken) > REPLY) for row in rows)


@pytest.mark.parametrize(
    ("replies", "why"),
    [
        ([{"error": "out of memory"}], "out of memory"),
        ([says('{"a": 1}')], "in the middle"),
        ([{"status": 500, "error": "grammar"}], "grammar"),
    ],
)
def test_a_fault_of_the_server_is_no_answer_of_the_model(
    tmp_path: Path, replies: list[dict[str, Any]], why: str
) -> None:
    async def use(ask: Local) -> None:
        with pytest.raises(OSError, match=why):
            await ask("Which?", FORM, 0)
        assert not ask.kept.exists()

    _, got = with_server(lambda _: replies, tmp_path / "kept", use)
    assert [one["options"]["seed"] for one in got[::2]] == [0, 1000, 2000]


@pytest.mark.parametrize("fault", [{"error": "grammar"}, {"status": 500, "error": "grammar"}])
def test_one_fault_of_the_server_is_not_the_end(tmp_path: Path, fault: dict[str, Any]) -> None:
    """In a trial, every call failed until the model was loaded afresh, whatever the seed."""
    seen = []

    def replies(body: dict[str, Any]) -> list[dict[str, Any]]:
        seen.append(body)
        return [fault] if len(seen) == 1 else [says('{"a": 1}'), END]

    reply, got = with_server(replies, tmp_path / "kept", lambda ask: ask("Which?", FORM, 7))
    first, loads, second = got
    assert reply == {"a": 1} and loads == {"model": "a model", "keep_alive": 0}
    assert first["think"] and second["think"]  # It has not thought in vain yet.
