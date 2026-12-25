"""Finds out whether a model behind an address on this machine really runs on this machine.

Ollama has cloud models. They are called through its usual local address and run on its makers'
servers. So the address says nothing about where the code goes.

This sees what Ollama says about its own models. Any other server on this machine can pass requests
on as well, and need not say so.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

import aiohttp
from yarl import URL

LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})
_NAMED = re.compile(r"[:-]cloud(:latest)?$", re.IGNORECASE)
_SMALLEST = 1_000_000  # Bytes. What Ollama keeps of a cloud model is only a few hundred.


def elsewhere(name: str, said: Mapping[str, Any]) -> str:
    """Why this model does not run here, or "". `said` is what its server says about it."""
    for key in ("remote_host", "remote_model"):
        if said.get(key):
            return f"it runs elsewhere: its server says {key} {said[key]}"
    if _NAMED.search(name.strip()):
        return "its name says that it runs in the cloud"
    size = said.get("size")
    if isinstance(size, int) and 0 < size < _SMALLEST:
        return "its file is too small to be a model, so it has to run elsewhere"
    return ""


async def still(base_url: str, model: str, digest: str) -> str:
    """Asks again during a build. Why this is no longer the model that it started with, or ""."""
    if why := await check(base_url, model):
        return why
    if not digest:
        return ""
    timeout = aiohttp.ClientTimeout(total=30)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as http:
            async with http.get(f"{base_url}/api/tags") as reply:
                listed = (await reply.json(content_type=None))["models"]
        full = model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"
        now = next(one["digest"] for one in listed if one["name"] == full)
    except (aiohttp.ClientError, TimeoutError, ValueError, LookupError, TypeError, StopIteration):
        return "its server no longer says which model it is"
    if now != digest:
        return "it is not the model that the build started with: the name now stands for another"
    return ""


async def cloud_off(base_url: str) -> bool | None:
    """Does this Ollama say that its own cloud is turned off? None if it does not say."""
    timeout = aiohttp.ClientTimeout(total=10)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as http:
            async with http.get(f"{base_url}/api/status") as reply:
                said = await reply.json(content_type=None)
        off = said["cloud"]["disabled"]
    except (aiohttp.ClientError, TimeoutError, ValueError, LookupError, TypeError):
        return None
    return off if isinstance(off, bool) else None


# A key of a reply, and never a part of what a model wrote: inside a text the quotes are escaped.
_LONGEST = 64 * 2**20  # Bytes of a reply that are held back to be read.
_LINE = 600.0  # Seconds that a line of a stream may take to get whole.
_WHOLE = 1800.0  # Seconds that a reply which is not streamed may take.


class Unreadable(str):
    """Why a reply was given up: too long or too slow to be read. It says nothing about where
    the model runs, so it closes nothing and is nobody's failure."""

    __slots__ = ()


def _says(reply: object) -> str:
    """Why a reply shows a model that runs elsewhere, by the fields that the server itself sets.

    Those are the model's name and Ollama's `remote_host` and `remote_model`, at the top of a
    reply and in its `message` or `response`. What the model wrote is never looked at: an agent
    may well write code or a tool call with those very words in it.
    """
    if not isinstance(reply, dict):
        return ""
    for part in (reply, reply.get("message"), reply.get("response")):
        if not isinstance(part, dict):
            continue
        if any(part.get(key) for key in ("remote_host", "remote_model")):
            return "the reply names a remote host or model"
        name = part.get("model")
        if isinstance(name, str) and (why := elsewhere(name, {})):
            return f"the reply came from {name[:200]}: {why}"
    return ""


def _line_says(line: bytes) -> str:
    text = line.strip()
    if text.startswith(b"data:"):
        text = text[5:].strip()
    if not text.startswith(b"{"):
        return ""
    try:
        return _says(json.loads(text))
    except ValueError:
        return ""


class Replies:
    """Reads a reply as it passes, and holds each part back until it has been read.

    A streamed reply is read line by line, and a line is passed on once it is whole and says
    nothing wrong. Any other reply is held back whole. So nothing of a reply that shows a model
    elsewhere reaches the agent.
    """

    def __init__(
        self,
        streamed: bool,
        longest: int | None = None,
        seconds: float | None = None,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self.streamed, self._held = streamed, b""
        self.longest, self._now = _LONGEST if longest is None else longest, now
        self.seconds = seconds if seconds is not None else (_LINE if streamed else _WHOLE)
        self._since = now()  # Since when the part that is held back has been waited for.

    @staticmethod
    def whole(raw: bytes) -> str:
        """Why a reply that is here whole shows a model elsewhere, or ""."""
        try:
            return _says(json.loads(raw))
        except ValueError:  # Not one document, so lines of them.
            return next(filter(None, map(_line_says, raw.splitlines())), "")

    def take(self, chunk: bytes) -> tuple[str, bytes]:
        """The next piece. Gives why the reply must stop, and what may be passed on now."""
        self._held += chunk
        if len(self._held) > self.longest:
            return Unreadable("a reply was too long to be read"), b""
        if self._now() - self._since > self.seconds:
            return Unreadable("a reply took too long to be read"), b""
        if not self.streamed:
            return "", b""
        done, _, self._held = self._held.rpartition(b"\n")
        if not done:
            return "", b""
        done += b"\n"
        self._since = self._now()
        return next(filter(None, map(_line_says, done.splitlines())), ""), done

    def end(self) -> tuple[str, bytes]:
        """The reply is over. Gives why it must not be used, and the rest of it."""
        rest, self._held = self._held, b""
        return (_line_says(rest) if self.streamed else self.whole(rest)), rest


def streamed(content_type: str) -> bool:
    return "event-stream" in content_type or "ndjson" in content_type


class Elsewhere(RuntimeError):
    """A request or a reply shows that a model does not run on this machine."""


def _unpacked(reply: aiohttp.ClientResponse) -> bool:
    return reply.headers.get("Content-Encoding", "identity") == "identity"


class _Answer:
    """One reply of a local server, read whole and looked at before anybody uses it."""

    def __init__(self, status: int, raw: bytes) -> None:
        self.status, self._raw = status, raw

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise Elsewhere(f"the server answered with the error {self.status}")

    async def json(self) -> Any:
        return json.loads(self._raw)


class _Asking:
    def __init__(self, local: Local, url: str, body: dict[str, Any]) -> None:
        self._local, self._url, self._body = local, url, body

    async def __aenter__(self) -> _Answer:
        local = self._local
        if local.gate is not None:
            await local.gate()
        if local.closed:
            raise Elsewhere(local.closed)
        if URL(self._url).host not in LOOPBACK or not self._url.startswith(local.base_url + "/"):
            raise Elsewhere(f"only {local.base_url} may be asked, and not {self._url}")
        if self._body.get("model") != local.model:
            raise Elsewhere(f"only {local.model} may be asked, and not {self._body.get('model')}")
        headers = {"Accept-Encoding": "identity"}
        async with local.http.post(
            self._url, json=self._body, headers=headers, allow_redirects=False
        ) as reply:
            raw = await reply.read()
            if 300 <= reply.status < 400:
                local.closed = "the server tried to send the request somewhere else"
            elif not _unpacked(reply):
                local.closed = "a reply was packed, so it cannot be read"
            elif why := Replies.whole(raw):
                local.closed = why
            if local.closed:
                raise Elsewhere(local.closed)
            return _Answer(reply.status, raw)

    async def __aexit__(self, *_: object) -> None:
        return None


class Local:
    """Asks one model on this machine, for a model that our own code calls without the proxy.

    It holds what the proxy holds for an agent: this machine only, one fixed model, no redirect,
    and no reply that names a remote host or model. After one such reply nothing more is asked.
    It has `post` as a session of aiohttp has, so that code which expects one can be given this.
    """

    def __init__(
        self,
        http: aiohttp.ClientSession,
        base_url: str,
        model: str,
        gate: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.gate = gate  # Quiet mode's. Each single request asks it first.
        if URL(base_url).host not in LOOPBACK:
            raise Elsewhere(f"{URL(base_url).host} is not this machine")
        if why := elsewhere(model, {}):
            raise Elsewhere(f"{model} is not used: {why}")
        self.http, self.base_url, self.model = http, base_url.rstrip("/"), model
        self.closed = ""  # Why nothing is asked any more.

    def post(self, url: str, *, json: dict[str, Any]) -> _Asking:
        return _Asking(self, url, json)


_UNCLEAR = "its server did not answer clearly, so nothing shows that the model runs here"


async def check(base_url: str, model: str | None) -> str:
    """Asks the server now. Returns why the model may not run here, or "" if all of it says so.

    A build only uses Ollama. So an error, a timeout, a redirect or an answer that is not Ollama's
    refuses: a server that says nothing has not said that the model is here.
    """
    if model is None:
        return "no model was named, and its server could pass the request on"
    if why := elsewhere(model, {}):
        return why
    timeout = aiohttp.ClientTimeout(total=30)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as http:
            async with http.get(f"{base_url}/api/version", allow_redirects=False) as reply:
                version = await reply.json(content_type=None) if reply.status == 200 else None
            if not isinstance(version, dict) or not isinstance(version.get("version"), str):
                return _UNCLEAR
            async with http.post(
                f"{base_url}/api/show", json={"model": model}, allow_redirects=False
            ) as reply:
                if reply.status == 404:
                    return "Ollama does not have it, and could pass the request on"
                said = await reply.json(content_type=None) if reply.status == 200 else None
            async with http.get(f"{base_url}/api/tags", allow_redirects=False) as reply:
                listed = (
                    (await reply.json(content_type=None))["models"] if reply.status == 200 else None
                )
    except (aiohttp.ClientError, TimeoutError, ValueError, LookupError, TypeError):
        return _UNCLEAR
    if not isinstance(said, dict) or not isinstance(listed, list):
        return _UNCLEAR
    full = model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"
    entry = next((one for one in listed if isinstance(one, dict) and one.get("name") == full), None)
    if entry is None:
        return "Ollama does not list it, and could pass the request on"
    size = entry.get("size")
    if type(size) is not int or size <= 0:
        return "Ollama gives no size for it, so nothing shows that it is on this machine"
    return elsewhere(model, said) or elsewhere(model, entry)
