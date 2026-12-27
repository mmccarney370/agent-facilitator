"""The small server behind the page, and its locks. It listens on this computer only.

Who may ask it for anything but the empty page:

- **Each request names our own address as its host.** So a website that makes its own name point to
  this computer gets nothing.
- **Each one names our own page as its origin, and brings the secret that only our page has.** The
  secret is in no cookie, because cookies are shared between all ports of a computer.
- **The page gets the secret for a ticket,** which works once and for one minute. The browser reads
  it from a file that only the owner's account can read. If somebody else was faster, their secret
  stops working as well, and the terminal says so.

No answer ever allows another page to read it. What a program with the owner's own rights can do is
said in `docs/interface.md`, and nothing here prevents it.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import secrets
import shlex
import time
from collections.abc import Awaitable, Callable
from importlib import resources
from pathlib import Path
from typing import Any

from aiohttp import web

from facilitator.core import trying
from facilitator.core.build import Build
from facilitator.page.builds import Builds
from facilitator.page.idea import Ideas
from facilitator.page.waiting import UNREADABLE, Gone, Waiting, as_json
from facilitator.planner.desk import Refused

HOST = "127.0.0.1"  # There is no setting for it.
TICKET_SECONDS = 60
MOST_BYTES = 192 * 1024  # In one request. The longest idea has to fit in, in any alphabet.
MOST_PAGES = 20
BEAT = 15.0  # Seconds between two signs of life to an open page.
FILES = {
    "/": ("page.html", "text/html"),
    "/page.js": ("page.js", "text/javascript"),
    "/page.css": ("page.css", "text/css"),
}
HEADERS = {
    # Only our own script and style, nothing from elsewhere, and in no frame.
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; "
        "require-trusted-types-for 'script'; trusted-types 'none'"
    ),
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
    "Server": "facilitator",  # And not which version of what.
}
Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def same(given: object, wanted: str) -> bool:
    """Compares without saying by its time how much was right."""
    return bool(wanted) and isinstance(given, str) and hmac.compare_digest(
        given.encode(), wanted.encode()
    )  # fmt: skip


class Page:
    """One server for one `facilitator open`. `say` tells the owner something in the terminal."""

    def __init__(
        self,
        waiting: Waiting,
        say: Callable[[str], object] = print,
        clock: Callable[[], float] = time.monotonic,
        ideas: Ideas | None = None,
        builds: Builds | None = None,
    ) -> None:
        self.waiting, self.say, self.clock = waiting, say, clock
        self.ideas = ideas or Ideas(waiting.home)
        self.builds = builds or Builds(waiting.home)
        self.port = 0
        self.stolen = asyncio.Event()
        self.open = 0  # Pages that are open now.
        self.last_open = clock()
        self.entered = asyncio.Event()  # Somebody has used the ticket that is out.
        self._ticket, self._until = "", 0.0
        self._used: set[str] = set()
        self._secrets: set[str] = set()
        self._one = asyncio.Lock()  # One look at the disk at a time.
        self._runner: web.AppRunner | None = None

    @property
    def address(self) -> str:
        return f"http://{HOST}:{self.port}"

    def ticket(self) -> str:
        """For one browser, once, within a minute. An older one that nobody used is void."""
        self._ticket, self._until = secrets.token_urlsafe(32), self.clock() + TICKET_SECONDS
        self.entered = asyncio.Event()
        return self._ticket

    async def start(self) -> None:
        self._runner = web.AppRunner(self._app(), access_log=None, shutdown_timeout=1)
        await self._runner.setup()
        site = web.TCPSite(self._runner, HOST, 0)
        await site.start()
        self.port = self._runner.addresses[0][1]

    def _app(self) -> web.Application:
        app = web.Application(middlewares=[self._guard], client_max_size=MOST_BYTES)
        app.add_routes([web.get(path, self._file) for path in FILES])
        app.add_routes(
            [
                web.post("/enter", self._enter),
                web.post("/waiting", self._waiting),
                web.post("/answer", self._answer),
                web.post("/idea", self._idea),
                web.post("/idea/do", self._do),
                web.post("/idea/own", self._own),
                web.post("/build", self._build),
                web.post("/build/do", self._build_do),
                web.post("/step/change", self._change),
                web.post("/step/try", self._try),
                web.post("/here", self._here),
            ]
        )
        return app

    async def stop(self) -> None:
        self._secrets.clear()
        self._ticket = ""
        self.ideas.close()
        if self._runner:
            await self._runner.cleanup()

    # --- The locks. They stand before everything else. ---

    @web.middleware
    async def _guard(self, request: web.Request, handler: Handler) -> web.StreamResponse:
        try:
            self._must_be_ours(request)
            answer = await handler(request)
        except web.HTTPException as error:
            # Nothing of ours is in it, and not which lock it was.
            answer = web.Response(status=error.status, text="No.\n")
        if not answer.prepared:
            answer.headers.update(HEADERS)
        return answer

    def _must_be_ours(self, request: web.Request) -> None:
        if request.headers.getall("Host", []) != [f"{HOST}:{self.port}"]:
            raise web.HTTPForbidden
        # Browsers say this themselves, and no page can change it. The jump from our private file
        # counts as coming from elsewhere. So the empty page may be opened from anywhere, in a tab
        # of its own and not in a frame. It says nothing about the owner.
        given = request.headers.get
        ours = given("Sec-Fetch-Site", "none") in ("none", "same-origin")
        alone = given("Sec-Fetch-Dest") == "document" and given("Sec-Fetch-Mode") == "navigate"
        if not ours and not (request.method == "GET" and request.path == "/" and alone):
            raise web.HTTPForbidden
        if request.method == "GET" and request.path in FILES:
            return
        if request.method != "POST":
            raise web.HTTPForbidden
        if request.headers.getall("Origin", []) != [self.address]:
            raise web.HTTPForbidden
        if request.content_type != "application/json":
            raise web.HTTPForbidden
        if request.path != "/enter" and not self._known(request):
            raise web.HTTPForbidden

    def _known(self, request: web.Request) -> bool:
        given = request.headers.get("X-Facilitator", "")
        return any([same(given, one) for one in self._secrets])  # All of them, always.

    # --- What it gives. ---

    async def _file(self, request: web.Request) -> web.Response:
        name, kind = FILES[request.path]
        text = (resources.files("facilitator.page") / "static" / name).read_text("utf-8")
        return web.Response(text=text, content_type=kind, charset="utf-8")

    async def _said(self, request: web.Request, *names: str) -> list[str]:
        try:
            body = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise web.HTTPBadRequest from None
        if not isinstance(body, dict) or not all(isinstance(body.get(n), str) for n in names):
            raise web.HTTPBadRequest
        return [body[name] for name in names]

    async def _enter(self, request: web.Request) -> web.Response:
        [given] = await self._said(request, "ticket")
        if any([same(given, one) for one in self._used]):
            # Two had the same ticket. We can't tell which of them is the owner's browser.
            self._secrets.clear()
            self.stolen.set()
            raise web.HTTPForbidden
        if self.clock() >= self._until or not same(given, self._ticket):
            raise web.HTTPForbidden
        self._used.add(self._ticket)
        self.entered.set()
        secret = secrets.token_urlsafe(32)
        self._secrets.add(secret)
        self.last_open = self.clock()
        self.say("The page was opened in a browser. If that wasn't you, end it now with Ctrl+C.")
        return web.json_response({"secret": secret})

    async def _items(self) -> list[dict[str, Any]]:
        async with self._one:
            return as_json(await asyncio.to_thread(self.waiting.items))

    async def _waiting(self, request: web.Request) -> web.Response:
        return web.json_response({"items": await self._items()})

    async def _answer(self, request: web.Request) -> web.Response:
        key, said = await self._said(request, "key", "say")
        try:
            async with self._one:
                told = await asyncio.to_thread(self.waiting.answer, key, said)
        except Gone:
            told = ["This has changed since you read it, so nothing was done. Here is how it is."]
            return web.json_response({"done": False, "told": told, "items": await self._items()})
        except UNREADABLE as error:
            told = [f"Nothing was done: {error}"]
            return web.json_response({"done": False, "told": told, "items": await self._items()})
        return web.json_response({"done": True, "told": told, "items": await self._items()})

    # --- "My idea". All of it runs in one thread, so nothing is done twice or in between. ---

    async def _idea(self, request: web.Request) -> web.Response:
        return web.json_response(self.ideas.view())

    async def _do(self, request: web.Request) -> web.Response:
        names = ("say", "words", "test", "word")
        [key, *said] = await self._said(request, "key", *names)
        try:
            done, told = await self.ideas.do(key, dict(zip(names, said, strict=True))), None
        except Gone:
            done = False
            told = ["This has changed since you read it, so nothing was done. Here is how it is."]
        view = self.ideas.view()
        return web.json_response({"done": done, **view, "told": told or view["told"]})

    async def _own(self, request: web.Request) -> web.Response:
        [text] = await self._said(request, "text")
        try:
            return web.json_response({"kept": True, "told": self.ideas.keep_own(text)})
        except (Refused, OSError) as error:
            return web.json_response({"kept": False, "told": [str(error)]})

    # --- "The build", and one built step, wherever it is shown. ---

    async def _build(self, request: web.Request) -> web.Response:
        return web.json_response(await self.builds.view())

    async def _build_do(self, request: web.Request) -> web.Response:
        [key, word] = await self._said(request, "key", "word")
        try:
            done, told = await self.builds.do(key, {"word": word})
        except Gone:
            done = False
            told = ["This has changed since you read it, so nothing was done. Here is how it is."]
        return web.json_response({"done": done, **await self.builds.view(told)})

    async def _step(self, request: web.Request, do: Callable[..., str]) -> web.Response:
        [key] = await self._said(request, "key")

        def find() -> str:
            found = self.waiting.step(key) or self.builds.step(key)
            if found is None:
                return "This has changed since you read it. Close it and look again."
            try:
                return do(*found)
            except UNREADABLE as error:
                return f"It didn't work: {error}"

        async with self._one:
            return web.json_response({"text": await asyncio.to_thread(find)})

    async def _change(self, request: web.Request) -> web.Response:
        return await self._step(request, lambda build, _, step: trying.changed(build, step))

    async def _try(self, request: web.Request) -> web.Response:
        def in_a_window(build: Build, project: Path, step: str) -> str:
            if trying.open_window(project, step):
                return "It opens in a window of its own. What it does there is not shown here."
            how = shlex.join(trying.words(project, step))
            return f"No window could be opened. Type this in a terminal: {how}"

        return await self._step(request, in_a_window)

    async def _here(self, request: web.Request) -> web.StreamResponse:
        """Stays open for as long as the page does. That is how we know that somebody has it open,
        also when it is hidden and asks for nothing."""
        if self.open >= MOST_PAGES:
            raise web.HTTPTooManyRequests
        answer = web.StreamResponse(headers=HEADERS)
        answer.content_type = "application/octet-stream"
        self.open += 1
        try:
            await answer.prepare(request)
            while self._known(request):
                await answer.write(b".")
                await asyncio.sleep(BEAT)
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            self.open -= 1
            self.last_open = self.clock()
        return answer
