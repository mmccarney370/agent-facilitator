"""A small reverse proxy that keeps the real API key out of the sandbox.

The agent holds a placeholder token that is only good for this proxy. The proxy checks
it, swaps in the real key and forwards to one fixed upstream. It forwards a short list of
exact paths, follows no redirects and does not buffer responses. Its log holds no
headers, bodies or query strings.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import secrets
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp
from aiohttp import web
from pydantic import SecretStr
from yarl import URL

from facilitator import pause
from facilitator.workspace.exact import Refused, read
from facilitator.workspace.spending import Later, Reply, Spending, TooMuch
from facilitator.workspace.whereabouts import LOOPBACK, Replies, Unreadable, elsewhere, streamed

_log = logging.getLogger(__name__)

# Hop-by-hop headers, plus Host and Content-Length, which are set again for each side.
_NOT_FORWARDED = frozenset(
    {
        "connection", "content-length", "host", "keep-alive", "proxy-authenticate",
        "proxy-authorization", "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade",
    }
)  # fmt: skip
_FREE = frozenset({"/v1/messages/count_tokens", "/v1/models"})
# What a request can say and the free count of its tokens does not take.
_NOT_COUNTED = frozenset(
    {"max_tokens", "metadata", "stop_sequences", "stream", "temperature", "top_k", "top_p"}
)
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


# What stands in for a key at a model server on this machine, which asks for none.
NO_KEY = "ollama"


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
    # The only model that may be asked for. The agent writes the requests, so it could name another
    # one, and Ollama would pass that on to its cloud.
    model: str | None = None
    # The lock of a project that is free only. It holds whatever the code that made this proxy got
    # wrong: nothing leaves this machine, nothing can cost money, and no real key is held.
    free: bool = False
    # Asked before each request: is the project free only now? A change to the stricter mode holds
    # at once. A change to a looser one does not reach a run that started as free.
    now_free: Callable[[], bool] | None = None
    # Asked before a request, if the last time is `recheck_every` seconds ago: is the local model
    # still the one that the build started with? Any answer but "" closes the proxy for good.
    recheck: Callable[[], Awaitable[str]] | None = None
    recheck_every: float = 60
    clock: Callable[[], float] = time.monotonic
    # Quiet mode's gate. A request waits here while the computer is given back to somebody else.
    gate: Callable[[], Awaitable[None]] | None = None
    # For how long that gate has been closed, in seconds. A reply that is still coming in after
    # `grace` seconds of a pause is cut off, so that the computer is free by then. The agent asks
    # again, and that request waits at the gate.
    paused_for: Callable[[], float] | None = None
    grace: float = 180
    active: int = field(default=0, init=False)  # Requests that are with the model now.
    # Replies in a row that were too long or too slow to be read, and whom to tell after three.
    unread: int = field(default=0, init=False)
    unreadable: Callable[[str], None] | None = field(default=None, init=False)
    closed: str = field(default="", init=False)  # Why nothing goes out any more.
    # None: never yet. The clock counts from the start of the computer, so 0 would be a real time,
    # and in the first minute after a start nothing would be checked.
    _checked: float | None = field(default=None, init=False, repr=False)
    _checking: asyncio.Lock = field(default_factory=asyncio.Lock, init=False, repr=False)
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

    def locked(self) -> str:
        """Why a free proxy passes nothing on. Empty if it may, or if it is not a free one."""
        if not self.free and self.now_free is not None and self.now_free():
            # Once seen, it holds until the next start, even if the mode is switched back at once.
            self.free = True
        if not self.free:
            return ""
        host = URL(self.upstream.base_url).host
        if host not in LOOPBACK:
            return f"free only: {host} is not this machine"
        if self.spending is not None:
            return "free only: a spending limit means that something could be spent"
        if self.api_key.get_secret_value() != NO_KEY:
            return "free only: a key was given, and a model on this machine needs none"
        if self.model is None:
            return "free only: no single model was named, so any could be asked for"
        if why := elsewhere(self.model, {}):
            return f"free only: {self.model} is not used, {why}"
        return ""

    async def _start(self) -> web.AppRunner:
        if self._runner is not None:
            raise RuntimeError("proxy is already running")
        if why := self.locked():
            raise Refused(why)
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

    async def _in_a_pause(
        self, paused_for: Callable[[], float], handler: asyncio.Task[object] | None, cut: list[bool]
    ) -> None:
        """Take a request back that is still with the model `grace` seconds into a pause."""
        while paused_for() <= self.grace:  # noqa: ASYNC110 - the gate belongs to another module
            await asyncio.sleep(min(1.0, max(0.05, self.grace / 4)))
        if handler is not None:
            cut.append(True)
            handler.cancel()

    def _cut_off(
        self, request: web.Request, response: web.StreamResponse, why: str
    ) -> web.StreamResponse:
        """What was held back does not reach the agent, and nothing more goes to that server.

        A reply that was only too long or too slow to be read closes nothing. The agent sees a
        broken reply and asks again, and that is excused. Three of them in a row end the build
        with that reason, which is the server's and not the agent's.
        """
        if isinstance(why, Unreadable):
            pause.excuse()
            self.unread += 1
            if self.unread >= 3 and self.unreadable is not None:
                self.unreadable(f"the model server's replies could not be read: {why}, 3 times")
        else:
            self.closed = why
        _log.warning("a reply was cut off: %s", why)
        if request.transport is not None:
            request.transport.abort()
        return response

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
        if self.gate is not None:
            await self.gate()  # After the token and the path: only our own agent waits here.
        if shut := self.locked():  # Asked each time: the fields of a proxy can be changed.
            return self._refuse(request, 403, f"the request was not sent: {shut}")
        local = URL(self.upstream.base_url).host in LOOPBACK
        if local and self.recheck:
            # One at a time: a request that arrives while a check is under way waits for its
            # answer. Two at once both got through before, although the model had moved.
            async with self._checking:
                last = self._checked
                due = last is None or self.clock() - last >= self.recheck_every
                if due and not self.closed:
                    if gone := await self.recheck():
                        self.closed = f"{self.model or 'the model'} is no longer used: {gone}"
                    self._checked = self.clock()
        if self.closed:
            return self._refuse(request, 403, f"the request was not sent: {self.closed}")

        dropped = _NOT_FORWARDED | _CREDENTIAL_HEADERS
        headers = [(k, v) for k, v in request.headers.items() if k.lower() not in dropped]
        key = self.upstream.auth_prefix + self.api_key.get_secret_value()
        headers.append((self.upstream.auth_header, key))
        body = await request.read()
        url = URL(self.upstream.base_url + request.rel_url.raw_path, encoded=True).with_query(None)
        if request.rel_url.raw_query_string:
            url = URL(f"{url}?{request.rel_url.raw_query_string}", encoded=True)
        paid: Reply | None = None
        watched: Replies | None = None
        watching = local
        if watching:
            # A reply that we cannot read could say anything about where it came from.
            headers = [(k, v) for k, v in headers if k.lower() != "accept-encoding"]
            headers.append(("Accept-Encoding", "identity"))
        try:
            if request.method == "POST":
                self._exact(request, body)
            if self.spending is not None and request.rel_url.raw_path not in _FREE:
                # The reply has to be readable, to learn what it cost.
                headers = [(k, v) for k, v in headers if k.lower() != "accept-encoding"]
                headers.append(("Accept-Encoding", "identity"))
                paid = await self._set_aside(self.spending, body, headers)
        except Refused as why:
            return self._refuse(request, 403, f"the request was not sent: {why}")

        response: web.StreamResponse | None = None
        self.active += 1
        # Only a request to a model on this machine is cut off in a pause. A paid one uses no
        # processor here, and cutting it off would spend money for nothing.
        cut: list[bool] = []
        guard = (
            asyncio.create_task(self._in_a_pause(self.paused_for, asyncio.current_task(), cut))
            if watching and self.paused_for is not None
            else None
        )
        try:
            async with self._http.request(
                request.method, url, headers=headers, data=body or None, allow_redirects=False
            ) as reply:
                if 300 <= reply.status < 400:
                    return self._refuse(request, 502, "upstream tried to redirect")
                self._record(request, reply.status, forwarded=True)
                if watching and reply.headers.get("Content-Encoding", "identity") != "identity":
                    self.closed = "a reply of the local server was packed, so it cannot be read"
                    return self._refuse(request, 502, f"the reply was not passed on: {self.closed}")
                response = web.StreamResponse(status=reply.status, reason=reply.reason)
                for name, value in reply.headers.items():
                    if name.lower() not in _NOT_FORWARDED | {"set-cookie"}:
                        response.headers.add(name, value)
                await response.prepare(request)
                if watching:
                    watched = Replies(streamed(reply.headers.get("Content-Type", "")))
                async for chunk in reply.content.iter_any():
                    if paid is not None:
                        paid.see(chunk)
                    if watched is not None:
                        far, chunk = watched.take(chunk)
                        if far:
                            return self._cut_off(request, response, far)
                    if chunk:
                        await response.write(chunk)
                if watched is not None:
                    far, rest = watched.end()
                    if far:
                        return self._cut_off(request, response, far)
                    if rest:
                        await response.write(rest)
                    self.unread = 0  # One that could be read. Only those in a row count.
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
        except asyncio.CancelledError:
            me = asyncio.current_task()
            if not cut or me is None:
                raise
            me.uncancel()
            _log.info("a request was taken back: the computer is needed for other work")
            if response is None or not response.prepared:
                return self._refuse(
                    request, 503, "the computer is needed for other work; ask again"
                )
            if request.transport is not None:
                request.transport.abort()
            return response
        finally:
            if guard is not None:
                guard.cancel()
            self.active -= 1
            if paid is not None:
                paid.back()

    def _exact(self, request: web.Request, body: bytes) -> None:
        """Refuse what the server could read in another way than we do."""
        if self.model is None and self.spending is None and not self.free:
            return
        if request.headers.get("Content-Encoding", "identity") != "identity":
            raise Refused("it is packed, so it cannot be read")
        named = read(body).get("model")
        if self.model is not None and named != self.model:
            raise Refused(f"only {self.model} may be used here, and not {named}")

    async def _set_aside(
        self, spending: Spending, body: bytes, headers: list[tuple[str, str]]
    ) -> Reply:
        tokens: int | None = None
        while True:
            try:
                return spending.ask(body, tokens)
            except TooMuch:
                tokens = await self._count(spending, body, headers)
            except Later:
                await asyncio.sleep(0.05)

    async def _count(self, spending: Spending, body: bytes, headers: list[tuple[str, str]]) -> int:
        """How many tokens the provider counts in this request. Asking that is free."""
        counted = {name: value for name, value in read(body).items() if name not in _NOT_COUNTED}
        if self._http is None:
            raise Refused("the proxy is shutting down")
        try:
            async with self._http.post(
                f"{self.upstream.base_url}/v1/messages/count_tokens",
                headers=headers, json=counted, allow_redirects=False,
            ) as reply:  # fmt: skip
                tokens = json.loads(await reply.read())["input_tokens"]
                if reply.status == 200 and type(tokens) is int and tokens > 0:
                    return tokens
        except (aiohttp.ClientError, TimeoutError, ValueError, LookupError, TypeError):
            pass
        raise spending.stop("the limit may be reached, and the provider did not count the request")
