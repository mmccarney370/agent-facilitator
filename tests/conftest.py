"""No test may reach the owner's desktop. One of them once told the owner that a task had waited."""

import ipaddress
import os
import socket
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from facilitator.core.providers import PROVIDERS

NOTICES = Path(tempfile.mkdtemp(prefix="notices-"))
_stand_in = NOTICES / "notify-send"
_stand_in.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{NOTICES}/sent.txt"\n')
_stand_in.chmod(0o755)
# For every program that a test starts as well. Without the bus, no other way leads there either.
os.environ["PATH"] = f"{NOTICES}{os.pathsep}{os.environ['PATH']}"
os.environ["DBUS_SESSION_BUS_ADDRESS"] = "disabled:"
# And no test leaves a program behind that reminds the owner later.
os.environ["FACILITATOR_NO_REMINDERS"] = "1"


@pytest.fixture(autouse=True)
def _a_person_types(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests answer in place of a person. The check that refuses a pipe has tests of its own."""
    monkeypatch.setattr("facilitator.cli.at_a_terminal", lambda: True)


# --- No test may read the owner's key or reach anything beyond this machine. ---
# A review found a test that ran setup with cloud models allowed and no stand-in for the
# providers: with a stored key, that key went to its provider to fetch the list of models.
_ELSEWHERE = Path(tempfile.mkdtemp(prefix="no-key-here-"))
os.environ["XDG_CONFIG_HOME"] = os.environ.get("TRY_MADE_UP_KEY") or str(
    _ELSEWHERE / "config"
)  # Where a stored key is looked for.
os.environ.setdefault("FACILITATOR_HOME", str(_ELSEWHERE / "home"))
# Every variable in which a provider's key may be, from the list that the tool itself uses.
KEY_NAMES = {name for one in PROVIDERS for name in one.keys} | {"ANTHROPIC_AUTH_TOKEN"}
for _name in KEY_NAMES:
    os.environ.pop(_name, None)

_LOCAL = {"localhost", "ip6-localhost", ""}
TRIED: list[str] = []  # Kept as well as refused: code under test may swallow the refusal.


class BeyondThisMachine(AssertionError):
    """A test tried to reach another machine. Tests use stand-ins on this one only."""


def _here(host: object) -> bool:
    if host is None or isinstance(host, bytes | bytearray):  # None: this machine. Bytes: a path.
        return True
    text = str(host).strip("[]").lower()
    if text in _LOCAL or "/" in text or text.startswith("\0"):  # A socket file is on this machine.
        return True
    try:
        return ipaddress.ip_address(text.split("%")[0]).is_loopback
    except ValueError:
        return False


_connect, _connect_ex, _lookup = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo


def _checked(address: object) -> None:
    host = address[0] if isinstance(address, tuple) else address
    if not _here(host):
        TRIED.append(f"connect to {host}")
        raise BeyondThisMachine(f"a test tried to connect to {host}")


def _guarded_connect(self: socket.socket, address: Any) -> None:
    _checked(address)
    return _connect(self, address)


def _guarded_connect_ex(self: socket.socket, address: Any) -> int:
    _checked(address)
    return _connect_ex(self, address)


def _guarded_lookup(host: Any, *args: Any, **more: Any) -> Any:
    name = host.decode() if isinstance(host, bytes) else host
    if not _here(name):  # Looking a name up already asks a server elsewhere.
        TRIED.append(f"look up {name}")
        raise BeyondThisMachine(f"a test tried to look up {name}")
    return _lookup(host, *args, **more)


socket.socket.connect = _guarded_connect  # type: ignore[method-assign, assignment]
socket.socket.connect_ex = _guarded_connect_ex  # type: ignore[method-assign, assignment]
socket.getaddrinfo = _guarded_lookup


@pytest.fixture(autouse=True)
def _nothing_beyond_this_machine() -> Iterator[None]:
    """Fails the test that tried, even if the code under test caught the refusal."""
    TRIED.clear()
    yield
    tried = list(TRIED)
    TRIED.clear()
    assert not tried, f"this test tried to reach another machine: {tried}"
