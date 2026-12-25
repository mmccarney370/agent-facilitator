import asyncio
import stat
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from pathlib import Path

import aiohttp
import pytest
from aiohttp import web
from pydantic import SecretStr
from yarl import URL

from facilitator.workspace.credential_proxy import ANTHROPIC, OPENAI, CredentialProxy

KEY = "sk-real-secret"


@dataclass
class Backend:
    """A stand-in for the model provider."""

    url: str = ""
    seen: list[web.Request] = field(default_factory=list)
    bodies: list[bytes] = field(default_factory=list)
    release: asyncio.Event = field(default_factory=asyncio.Event)

    async def handle(self, request: web.Request) -> web.StreamResponse:
        self.seen.append(request)
        self.bodies.append(await request.read())
        match request.query.get("mode"):
            case "redirect":
                return web.Response(status=302, headers={"Location": "https://example.com/"})
            case "stream" | "broken" as mode:
                # As a model streams: in lines. A local reply is passed on line by line.
                response = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
                await response.prepare(request)
                await response.write(b"first;\n")
                await self.release.wait()
                if mode == "broken" and request.transport is not None:
                    request.transport.abort()
                    return response
                await response.write(b"second")
                return response
        return web.json_response({"ok": True}, headers={"Set-Cookie": "a=b", "Request-Id": "r1"})


@pytest.fixture
async def backend() -> AsyncIterator[Backend]:
    state = Backend()
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", state.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    state.url = f"http://127.0.0.1:{runner.addresses[0][1]}"
    yield state
    state.release.set()
    await runner.cleanup()


@pytest.fixture
async def proxy(backend: Backend) -> AsyncIterator[CredentialProxy]:
    made = CredentialProxy(replace(ANTHROPIC, base_url=backend.url), SecretStr(KEY))
    yield made
    await made.close()


@pytest.fixture
async def client(proxy: CredentialProxy) -> AsyncIterator[aiohttp.ClientSession]:
    base = await proxy.listen_tcp()
    headers = {"x-api-key": proxy.placeholder}
    async with aiohttp.ClientSession(base, headers=headers) as session:
        yield session


async def test_swaps_the_key_and_keeps_other_headers(
    client: aiohttp.ClientSession, backend: Backend, proxy: CredentialProxy
) -> None:
    headers = {"anthropic-version": "2023-06-01", "anthropic-beta": "a,b", "cookie": "x=y"}
    async with client.post("/v1/messages?beta=true", data=b"{}", headers=headers) as reply:
        assert reply.status == 200
        assert reply.headers["Request-Id"] == "r1"
        assert "Set-Cookie" not in reply.headers
    (seen,) = backend.seen
    assert seen.headers.getall("x-api-key") == [KEY]
    assert seen.headers["anthropic-version"] == "2023-06-01"
    assert seen.headers["anthropic-beta"] == "a,b"
    assert "cookie" not in seen.headers
    assert seen.query_string == "beta=true"
    assert backend.bodies == [b"{}"]
    assert proxy.placeholder not in str(seen.headers)


async def test_openai_uses_a_bearer_token(backend: Backend) -> None:
    proxy = CredentialProxy(replace(OPENAI, base_url=backend.url), SecretStr(KEY))
    base = await proxy.listen_tcp()
    headers = {"Authorization": f"Bearer {proxy.placeholder}"}
    async with (
        aiohttp.ClientSession(base, headers=headers) as client,
        client.post("/v1/responses", data=b"{}") as reply,
    ):
        assert reply.status == 200
    assert backend.seen[0].headers.getall("authorization") == [f"Bearer {KEY}"]
    await proxy.close()


@pytest.mark.parametrize("token", ["", "wrong", KEY])
async def test_requires_its_own_token(
    client: aiohttp.ClientSession, backend: Backend, token: str
) -> None:
    async with client.post("/v1/messages", headers={"x-api-key": token}) as reply:
        assert reply.status == 401
    assert backend.seen == []


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/messages"),
        ("POST", "/v1/files"),
        ("POST", "/v1/messages/"),
        ("POST", "/v1/messages/../files"),
        ("POST", "/v1/messages%2f..%2ffiles"),
        ("POST", "/v1/%6dessages"),
        ("POST", "//evil.example/v1/messages"),
        ("GET", "/"),
    ],
)
async def test_refuses_everything_off_the_list(
    proxy: CredentialProxy, backend: Backend, method: str, path: str
) -> None:
    # Sent by hand, because an HTTP client would tidy these paths up first.
    port = URL(await proxy.listen_tcp()).port
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(
        f"{method} {path} HTTP/1.1\r\nHost: x\r\nX-Api-Key: {proxy.placeholder}\r\n"
        "Content-Length: 0\r\nConnection: close\r\n\r\n".encode()
    )
    assert b" 403 " in await reader.readline()
    writer.close()
    assert backend.seen == []
    assert [record.forwarded for record in proxy.records] == [False]


async def test_does_not_follow_or_pass_on_redirects(
    client: aiohttp.ClientSession, backend: Backend
) -> None:
    async with client.post("/v1/messages?mode=redirect", allow_redirects=False) as reply:
        assert reply.status == 502
        assert "Location" not in reply.headers
    assert len(backend.seen) == 1


async def test_streams_without_buffering(client: aiohttp.ClientSession, backend: Backend) -> None:
    async with client.post("/v1/messages?mode=stream") as reply:
        first = await asyncio.wait_for(reply.content.readany(), 5)
        assert first == b"first;\n"  # The backend has not been allowed to finish yet.
        backend.release.set()
        assert await asyncio.wait_for(reply.content.read(), 5) == b"second"


async def test_a_broken_stream_is_not_passed_off_as_complete(
    client: aiohttp.ClientSession, backend: Backend
) -> None:
    async with client.post("/v1/messages?mode=broken") as reply:
        # With a time limit: a proxy that holds the first line back must fail here, and not hang.
        assert await asyncio.wait_for(reply.content.readany(), 5) == b"first;\n"
        backend.release.set()
        with pytest.raises(aiohttp.ClientError):
            await asyncio.wait_for(reply.content.read(), 5)


async def test_closes_promptly_with_a_stream_open(
    client: aiohttp.ClientSession, proxy: CredentialProxy
) -> None:
    async with client.post("/v1/messages?mode=stream") as reply:
        await asyncio.wait_for(reply.content.readany(), 5)
        await asyncio.wait_for(proxy.close(), 5)


async def test_unreachable_upstream() -> None:
    upstream = replace(ANTHROPIC, base_url="http://127.0.0.1:1")
    proxy = CredentialProxy(upstream, SecretStr(KEY))
    base = await proxy.listen_tcp()
    headers = {"x-api-key": proxy.placeholder}
    async with (
        aiohttp.ClientSession(base, headers=headers) as client,
        client.post("/v1/messages") as reply,
    ):
        assert reply.status == 502
        assert KEY not in await reply.text()
    await proxy.close()


async def test_unix_socket(proxy: CredentialProxy, tmp_path: Path) -> None:
    path = tmp_path / "proxy.sock"
    await proxy.listen_unix(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    headers = {"x-api-key": proxy.placeholder}
    async with (
        aiohttp.ClientSession(connector=aiohttp.UnixConnector(str(path))) as client,
        client.post("http://proxy/v1/messages", headers=headers) as reply,
    ):
        assert reply.status == 200


def test_key_is_not_shown(proxy: CredentialProxy) -> None:
    assert KEY not in repr(proxy)
