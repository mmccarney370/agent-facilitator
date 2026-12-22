"""A small reverse proxy that keeps the real API key out of the sandbox.

The agent holds a placeholder token that is only good for this proxy. The proxy checks
it, swaps in the real key and forwards to one fixed upstream. It forwards a short list of
exact paths, follows no redirects and does not buffer responses. Its log holds no
headers, bodies or query strings.
"""

from __future__ import annotations

import hmac
import logging
import secrets
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp
from aiohttp import web
from pydantic import SecretStr
from yarl import URL

from facilitator.workspace.spending import Refused, Reply, Spending

_log = logging.getLogger(__name__)

# Hop-by-hop headers, plus Host and Content-Length, which are set again for each side.
_NOT_FORWARDED = frozenset(
    {
        "connection", "content-length", "host", "keep-alive", "proxy-authenticate",
        "proxy-authorization", "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade",
    }
)  # fmt: skip
_FREE = frozenset({"/v1/messages/count_tokens", "/v1/models"})
_CREDENTIAL_HEADERS = frozenset({"authorization", "x-api-key", "cookie"})


@dataclass(frozen=True)
class Upstream:
    base_url: str
    routes: frozenset[tuple[str, str]]
    auth_header: str
    auth_prefix: str = ""


ANTHROPIC = Upstream(
    base_url="https://api.anthropic.com",
    routes=frozenset(
        {("POST", "/v1/messages"), ("POST", "/v1/messages/count_tokens"), ("GET", "/v1/models")}
    ),
    auth_header="x-api-key",
)
OPENAI = Upstream(
    base_url="https://api.openai.com",
    routes=frozenset(
        {("POST", "/v1/responses"), ("POST", "/v1/chat/completions"), ("GET", "/v1/models")}
    ),
    auth_header="authorization",
    auth_prefix="Bearer ",
)


@dataclass(frozen=True)
class ProxyRecord:
    method: str
    path: str
    status: int
    forwarded: bool


@dataclass
class CredentialProxy:
    upstream: Upstream
    api_key: SecretStr
    placeholder: str = field(default_factory=lambda: "facilitator-" + secrets.token_urlsafe(32))
    max_request_bytes: int = 64 * 1024 * 1024
    # How long closing waits for open streams. aiohttp would wait a minute.
    close_timeout: float = 1.0
    # Needed for a model that is paid by use. Only the requests that cost money count.
    spending: Spending | None = None
    records: list[ProxyRecord] = field(default_factory=list, init=False)
    _runner: web.AppRunner | None = field(default=None, init=False, repr=False)
    _http: aiohttp.ClientSession | None = field(default=None, init=False, repr=False)

    async def listen_unix(self, path: Path) -> None:
        """Serve on a unix socket, so a container needs no network to reach the proxy."""
        await web.UnixSite(await self._start(), str(path)).start()
        path.chmod(0o600)  # noqa: ASYNC240 - a single local syscall

    async def listen_tcp(self, host: str = "127.0.0.1") -> str:
        """Serve on a free port and return the base URL. For runs without a container."""
        runner = await self._start()
        await web.TCPSite(runner, host, 0).start()
        return f"http://{host}:{runner.addresses[0][1]}"

    async def _start(self) -> web.AppRunner:
        if self._runner is not None:
            raise RuntimeError("proxy is already running")
        app = web.Application(client_max_size=self.max_request_bytes)
        app.router.add_route("*", "/{path:.*}", self._handle)
        self._runner = web.AppRunner(app, access_log=None, shutdown_timeout=self.close_timeout)
        await self._runner.setup()
        self._http = aiohttp.ClientSession(
            # Pass compressed bodies through untouched.
            auto_decompress=False,
            # A model can stream for a long time, so only connecting and silence are limited.
            timeout=aiohttp.ClientTimeout(total=None, connect=30, sock_read=600),
            cookie_jar=aiohttp.DummyCookieJar(),
        )
        return self._runner

    async def close(self) -> None:
        if self._http is not None:
            await self._http.close()
        if self._runner is not None:
            await self._runner.cleanup()
        self._http = self._runner = None

    def _record(self, request: web.Request, status: int, forwarded: bool) -> None:
        path = request.rel_url.raw_path
        self.records.append(ProxyRecord(request.method, path, status, forwarded))
        _log.info("%s %s -> %d%s", request.method, path, status, "" if forwarded else " (refused)")

    def _refuse(self, request: web.Request, status: int, message: str) -> web.Response:
        self._record(request, status, forwarded=False)
        return web.json_response(
            {"type": "error", "error": {"type": "proxy_error", "message": message}}, status=status
        )

    def _authorized(self, headers: Mapping[str, str]) -> bool:
        bearer = headers.get("Authorization", "").removeprefix("Bearer ")
        offered = headers.get("X-Api-Key") or bearer
        return hmac.compare_digest(offered.encode(), self.placeholder.encode())

    async def _handle(self, request: web.Request) -> web.StreamResponse:
        if not self._authorized(request.headers):
            return self._refuse(request, 401, "wrong or missing proxy token")
        # Compared undecoded, so an encoded slash or dot can never match a route.
        if (request.method, request.rel_url.raw_path) not in self.upstream.routes:
            return self._refuse(request, 403, "this path is not on the proxy's allow list")
        if self._http is None:
            return self._refuse(request, 503, "proxy is shutting down")

        dropped = _NOT_FORWARDED | _CREDENTIAL_HEADERS
        headers = [(k, v) for k, v in request.headers.items() if k.lower() not in dropped]
        key = self.upstream.auth_prefix + self.api_key.get_secret_value()
        headers.append((self.upstream.auth_header, key))
        body = await request.read()
        paid: Reply | None = None
        if self.spending is not None and request.rel_url.raw_path not in _FREE:
            try:
                paid = self.spending.ask(body)
            except Refused as why:
                return self._refuse(request, 403, f"not sent, to keep to the spending limit: {why}")
            # The reply has to be readable, to learn what it cost.
            headers = [(k, v) for k, v in headers if k.lower() != "accept-encoding"]
            headers.append(("Accept-Encoding", "identity"))
        url = URL(self.upstream.base_url + request.rel_url.raw_path, encoded=True).with_query(None)
        if request.rel_url.raw_query_string:
            url = URL(f"{url}?{request.rel_url.raw_query_string}", encoded=True)

        response: web.StreamResponse | None = None
        try:
            async with self._http.request(
                request.method, url, headers=headers, data=body or None, allow_redirects=False
            ) as reply:
                if 300 <= reply.status < 400:
                    return self._refuse(request, 502, "upstream tried to redirect")
                self._record(request, reply.status, forwarded=True)
                response = web.StreamResponse(status=reply.status, reason=reply.reason)
                for name, value in reply.headers.items():
                    if name.lower() not in _NOT_FORWARDED | {"set-cookie"}:
                        response.headers.add(name, value)
                await response.prepare(request)
                async for chunk in reply.content.iter_any():
                    if paid is not None:
                        paid.see(chunk)
                    await response.write(chunk)
                if paid is not None:
                    paid.done(reply.status)
                await response.write_eof()
                return response
        except (aiohttp.ClientError, TimeoutError) as exc:
            if response is None or not response.prepared:
                return self._refuse(request, 502, f"upstream failed: {type(exc).__name__}")
            # Part of the reply is already sent. Drop the connection, so that the agent
            # sees a broken stream and not a short but complete-looking answer.
            _log.warning("upstream broke off a response: %s", type(exc).__name__)
            if request.transport is not None:
                request.transport.abort()
            return response
