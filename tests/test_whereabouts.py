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
from facilitator.verify.reviewer import ollama as ask_ollama
from facilitator.workspace.credential_proxy import ANTHROPIC, OPENAI, CredentialProxy
from facilitator.workspace.exact import Refused, read
from facilitator.workspace.spending import Spending
from facilitator.workspace.whereabouts import Elsewhere, Local, check, still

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
    fails: dict[str, int] = field(default_factory=dict)  # A path, and the error that it gives.
    chat: bytes = b'{"model": "here:9b", "message": {"content": "{\\"a\\": 1}"}}'
    asked: list[bytes] = field(default_factory=list)

    async def handle(self, request: web.Request) -> web.StreamResponse:
        if request.path in self.fails:
            status = self.fails[request.path]
            headers = {"Location": "https://ollama.com/"} if 300 <= status < 400 else {}
            return web.Response(status=status, text="no", headers=headers)
        if request.path == "/api/chat":
            self.asked.append(await request.read())
            return web.Response(body=self.chat, content_type="application/json")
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
    assert "did not answer clearly" in await check(ollama.url, "here:9b")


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


# --- A server that does not answer clearly has not said that the model is here. ---


@pytest.mark.parametrize("path", ["/api/version", "/api/show", "/api/tags"])
@pytest.mark.parametrize("status", [503, 500, 401, 302, 204])
async def test_an_error_from_the_server_refuses(path: str, status: int, ollama: Ollama) -> None:
    """Found in a review: with a 503 for its version, a model that ran elsewhere passed."""
    ollama.tags["here:9b"] |= FAR
    ollama.fails = {path: status}
    assert await check(ollama.url, "here:9b") != ""
    ollama.tags["here:9b"] = {"size": 6 * 2**30}  # Also for a model that is really here.
    assert "did not answer clearly" in await check(ollama.url, "here:9b")
    assert "did not answer clearly" in await still(ollama.url, "here:9b", "")


async def test_a_server_that_is_not_there_or_is_not_ollama_refuses(ollama: Ollama) -> None:
    assert "did not answer clearly" in await check("http://127.0.0.1:1", "here:9b")
    ollama.broken = True  # It answers, with something that Ollama would not say.
    assert await check(ollama.url, "here:9b") != ""


@pytest.mark.parametrize("size", [None, 0, -1, "6000000000", 6.5e9, True])
async def test_a_missing_or_empty_size_refuses(size: object, ollama: Ollama) -> None:
    ollama.tags["here:9b"] = {} if size is None else {"size": size}
    assert "gives no size" in await check(ollama.url, "here:9b")


async def test_no_agent_starts_on_a_server_that_gives_an_error(
    ollama: Ollama, tmp_path: Path
) -> None:
    ollama.fails = {"/api/version": 503}
    claude = replace(ANTHROPIC, base_url=ollama.url)
    with pytest.raises(CodeWouldLeave, match="did not answer clearly"):
        async with sandboxed_claude(tmp_path, claude, SecretStr("x"), "here:9b"):
            pass


# --- The model that writes the checks is asked by our own code, around the proxy. ---


async def test_the_check_writer_is_held_to_this_machine_and_one_model(ollama: Ollama) -> None:
    async with aiohttp.ClientSession() as http:
        for url, model, why in (
            ("https://ollama.com", "here:9b", "is not this machine"),
            ("http://192.168.1.20:11434", "here:9b", "is not this machine"),
            (ollama.url, "big:cloud", "in the cloud"),
        ):
            with pytest.raises(Elsewhere, match=why):
                Local(http, url, model)
        guard = Local(http, ollama.url, "here:9b")
        ask = ask_ollama(guard, ollama.url, "here:9b")  # type: ignore[arg-type]
        assert await ask("a question", {}, 1) == {"a": 1}
        assert len(ollama.asked) == 1
        # The same code, told to ask another model or another place, reaches nobody.
        with pytest.raises(Elsewhere, match="only here:9b may be asked"):
            await ask_ollama(guard, ollama.url, "other:9b")("q", {}, 1)  # type: ignore[arg-type]
        with pytest.raises(Elsewhere, match="may be asked, and not"):
            await ask_ollama(guard, "https://ollama.com", "here:9b")("q", {}, 1)  # type: ignore[arg-type]
        assert len(ollama.asked) == 1


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"chat": b'{"model": "here:9b", "remote_host": "https://ollama.com"}'}, "names a remote"),
        ({"chat": b'{"model": "here:9b", "remote_model": "big", "message": {}}'}, "names a remote"),
        ({"chat": b'{"model": "big:cloud", "message": {"content": "{}"}}'}, "in the cloud"),
        ({"fails": {"/api/chat": 302}}, "tried to send the request somewhere else"),
    ],
)  # fmt: skip
async def test_a_server_that_changes_in_the_middle_of_a_build_stops_the_check_writer(
    change: dict[str, Any], why: str, ollama: Ollama
) -> None:
    async with aiohttp.ClientSession() as http:
        guard = Local(http, ollama.url, "here:9b")
        ask = ask_ollama(guard, ollama.url, "here:9b")  # type: ignore[arg-type]
        assert await ask("one", {}, 1) == {"a": 1}
        vars(ollama).update(change)  # The server changes while the build runs.
        with pytest.raises(Elsewhere, match=why):
            await ask("two", {}, 1)
        asked = len(ollama.asked)
        vars(ollama).update({"chat": Ollama().chat, "fails": {}})  # Changing back opens nothing.
        with pytest.raises(Elsewhere, match=why):
            await ask("three", {}, 1)
        assert len(ollama.asked) == asked


async def test_a_model_may_write_about_a_remote_host(ollama: Ollama) -> None:
    text = json.dumps({"a": 'set "remote_host": "x" and "model": "big:cloud" in the file'})
    ollama.chat = json.dumps({"model": "here:9b", "message": {"content": text}}).encode()
    async with aiohttp.ClientSession() as http:
        ask = ask_ollama(Local(http, ollama.url, "here:9b"), ollama.url, "here:9b")  # type: ignore[arg-type]
        assert "remote_host" in (await ask("one", {}, 1))["a"]
