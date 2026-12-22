"""A cloud model of Ollama is called through a local address. These use a stand-in for Ollama."""

import gzip
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from aiohttp import web
from pydantic import SecretStr

from facilitator.agents.sandboxed import CodeWouldLeave, NoLimit, sandboxed_claude, sandboxed_codex
from facilitator.workspace.credential_proxy import ANTHROPIC, OPENAI, CredentialProxy
from facilitator.workspace.exact import Refused, read
from facilitator.workspace.spending import Spending
from facilitator.workspace.whereabouts import check

FAR = {"remote_host": "https://ollama.com:443", "remote_model": "gpt-oss:120b"}


@dataclass
class Ollama:
    url: str = ""
    tags: dict[str, dict[str, Any]] = field(
        default_factory=lambda: {"here:9b": {"size": 6 * 2**30}, "plain:latest": {"size": 2**30}}
    )
    show: dict[str, Any] = field(default_factory=dict)
    broken: bool = False
    unknown: bool = False
    asked: list[bytes] = field(default_factory=list)

    async def handle(self, request: web.Request) -> web.StreamResponse:
        if request.path == "/api/version":
            return web.json_response({"version": "0.40.25"})
        if self.broken:
            return web.Response(status=200, text="no answer")
        if request.path == "/api/tags":
            return web.json_response({"models": [{"name": n, **s} for n, s in self.tags.items()]})
        if request.path == "/api/show":
            name = (await request.json())["model"]
            known = not self.unknown and (name in self.tags or f"{name}:latest" in self.tags)
            return web.json_response(self.show, status=200 if known else 404)
        # Like the real one: a name with "cloud" is passed on, also if nobody ever added it.
        self.asked.append(await request.read())
        return web.json_response({})


@pytest.fixture
async def ollama() -> AsyncIterator[Ollama]:
    state = Ollama()
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", state.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    state.url = f"http://127.0.0.1:{runner.addresses[0][1]}"
    yield state
    await runner.cleanup()


async def test_a_model_on_this_machine_is_fine(ollama: Ollama) -> None:
    assert await check(ollama.url, "here:9b") == ""
    assert await check(ollama.url, "plain") == ""


@pytest.mark.parametrize("where", ["tags", "show"])
@pytest.mark.parametrize("key", ["remote_host", "remote_model"])
async def test_what_the_server_says_counts_whatever_the_name(
    where: str, key: str, ollama: Ollama
) -> None:
    said = {key: FAR[key]}
    if where == "tags":
        ollama.tags["here:9b"] |= said
    else:
        ollama.show = said
    assert "runs elsewhere" in await check(ollama.url, "here:9b")


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("gpt-oss:120b-cloud", "in the cloud"), ("gemma4:cloud", "in the cloud"),
        ("never-added:7b", "could pass"), (None, "no model was named"),
    ],
)  # fmt: skip
async def test_a_name_that_could_be_passed_on(name: str | None, why: str, ollama: Ollama) -> None:
    assert why in await check(ollama.url, name)


async def test_a_model_that_is_only_listed_is_refused(ollama: Ollama) -> None:
    ollama.unknown = True
    assert "could pass" in await check(ollama.url, "here:9b")


def test_a_name_in_capitals_has_two_readings() -> None:
    assert read(b'{"model": "a", "tools": [{"properties": {"ID": 1, "id": 2}}]}')["model"] == "a"
    for body in (b'{"Model": "a"}', b'{"model": "a", "Stream": true}'):
        with pytest.raises(Refused, match="capitals"):
            read(body)


async def test_no_answer_is_no_permission(ollama: Ollama) -> None:
    ollama.broken = True
    assert "does not say" in await check(ollama.url, "here:9b")


async def test_no_agent_starts_on_such_a_model(ollama: Ollama, tmp_path: Path) -> None:
    ollama.tags["here:9b"] |= FAR
    key = SecretStr("x")
    claude, codex = (replace(one, base_url=ollama.url) for one in (ANTHROPIC, OPENAI))
    with pytest.raises(CodeWouldLeave, match="here:9b is not used"):
        async with sandboxed_claude(tmp_path, claude, key, "here:9b"):
            pass
    with pytest.raises(CodeWouldLeave, match="here:9b is not used"):
        async with sandboxed_codex(tmp_path, codex, key, "here:9b"):
            pass
    # The owner allowed it and set a limit, but nobody knows what it costs.
    spending = Spending.create(tmp_path / "month.json", 5)
    with pytest.raises(NoLimit, match="its price is not known"):
        async with sandboxed_claude(
            tmp_path, claude, key, "here:9b", cloud=True, spending=spending
        ):
            pass


async def test_the_agent_cannot_ask_for_another_model(ollama: Ollama) -> None:
    made = CredentialProxy(replace(ANTHROPIC, base_url=ollama.url), SecretStr("k"), model="here:9b")
    headers = {"x-api-key": made.placeholder}
    fine = json.dumps({"model": "here:9b"}).encode()
    async with aiohttp.ClientSession(await made.listen_tcp(), headers=headers) as http:
        for path in ("/v1/messages", "/v1/messages/count_tokens"):
            for body in (
                b'{"model": "gpt-oss:120b-cloud"}', b"{}", b"", b'["here:9b"]',
                b'{"model": "gpt-oss:120b-cloud", "model": "here:9b"}',
                # Ollama is written in Go, which reads this as a second "model".
                b'{"model": "here:9b", "Model": "gpt-oss:120b-cloud"}',
            ):  # fmt: skip
                async with http.post(path, data=body) as reply:
                    assert reply.status == 403, body
            packed = {"Content-Encoding": "gzip"}
            async with http.post(path, data=gzip.compress(fine), headers=packed) as reply:
                assert reply.status == 403
        assert ollama.asked == []
        async with http.post("/v1/messages", data=fine) as reply:
            assert reply.status == 200
    await made.close()
    assert ollama.asked == [fine]
