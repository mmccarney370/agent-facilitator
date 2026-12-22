"""Finds out whether a model behind an address on this machine really runs on this machine.

Ollama has cloud models. They are called through its usual local address and run on its makers'
servers. So the address says nothing about where the code goes.

This sees what Ollama says about its own models. Any other server on this machine can pass requests
on as well, and need not say so.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import aiohttp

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


async def check(base_url: str, model: str | None) -> str:
    """Asks the server now. Returns why the model may not run here, or "" if nothing says so."""
    if model is not None and (why := elsewhere(model, {})):
        return why
    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(timeout=timeout) as http:
        try:
            async with http.get(f"{base_url}/api/version") as reply:
                version = await reply.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError):
            return ""  # Not Ollama.
        if not isinstance(version, dict) or not isinstance(version.get("version"), str):
            return ""
        if model is None:
            return "no model was named, and Ollama could pass the request on"
        try:
            async with http.post(f"{base_url}/api/show", json={"model": model}) as reply:
                if reply.status != 200:
                    return "Ollama does not have it, and could pass the request on"
                said = await reply.json(content_type=None)
            async with http.get(f"{base_url}/api/tags") as reply:
                listed = (await reply.json(content_type=None))["models"]
            full = model if ":" in model.rsplit("/", 1)[-1] else f"{model}:latest"
            entry = next(one for one in listed if one["name"] == full)
            return elsewhere(model, said) or elsewhere(model, entry)
        except (aiohttp.ClientError, TimeoutError, ValueError, LookupError, TypeError):
            return "Ollama does not say where it runs"
        except StopIteration:
            return "Ollama does not list it, and could pass the request on"
