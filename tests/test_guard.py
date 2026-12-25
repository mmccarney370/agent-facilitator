"""The guard in conftest.py: no test reads the owner's key or reaches another machine."""

import asyncio
import os
import socket
from pathlib import Path

import aiohttp
import conftest
import pytest

from facilitator.core import paid
from facilitator.core.providers import PROVIDERS


def test_a_test_cannot_read_the_owners_key() -> None:
    where = paid.key_path()
    assert Path.home() not in where.parents  # Not the folder where the owner's key would be.
    assert not where.exists()
    wanted = {"ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"}
    assert wanted | {"OPENROUTER_API_KEY"} <= conftest.KEY_NAMES  # Each provider's, not a few.
    assert {name for one in PROVIDERS for name in one.keys} <= conftest.KEY_NAMES
    assert not any(os.environ.get(name) for name in conftest.KEY_NAMES)


async def test_a_test_cannot_reach_another_machine() -> None:
    with pytest.raises(conftest.BeyondThisMachine):
        socket.create_connection(("192.0.2.1", 443), timeout=1)  # An address kept for examples.
    with pytest.raises(conftest.BeyondThisMachine):
        socket.getaddrinfo("api.anthropic.com", 443)
    with pytest.raises(conftest.BeyondThisMachine):
        async with aiohttp.ClientSession() as http:
            await http.get("https://api.anthropic.com/v1/models")
    try:  # Code that swallows the refusal is still found out.
        socket.create_connection(("192.0.2.1", 443), timeout=1)
    except Exception:
        pass
    assert len(conftest.TRIED) == 4
    conftest.TRIED.clear()  # They were this test's own tries.


async def test_this_machine_can_still_be_reached() -> None:
    server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    _, writer = await asyncio.open_connection("localhost", port)
    writer.close()
    server.close()
    assert not conftest.TRIED
