"""No test may reach the owner's desktop. One of them once told the owner that a task had waited."""

import ipaddress
import os
import socket
import sys
import tempfile
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from facilitator.core.providers import PROVIDERS
from facilitator.verify.evidence import CheckResult, RequirementCheck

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
def _no_window_for_a_password(monkeypatch: pytest.MonkeyPatch) -> None:
    """The system would open one on the owner's desktop. A program that a test starts isn't covered
    by this, so none may be started with that option on."""
    monkeypatch.setattr("facilitator.core.password.PKCHECK", NOTICES / "no-pkcheck")


@pytest.fixture(autouse=True)
def _no_window_of_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test opens one on the owner's desktop. Those that need one bring a stand-in."""
    monkeypatch.setattr("facilitator.core.trying.TERMINALS", ())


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


def _in_use() -> set[int]:
    """The ports of programs that ran here before the tests, such as the owner's model servers.

    Only those that no test is given by chance: a free port for a test comes from the range above.
    """
    first = int(Path("/proc/sys/net/ipv4/ip_local_port_range").read_text().split()[0])
    lines = [
        line.split()
        for name in ("tcp", "tcp6")
        if (path := Path(f"/proc/net/{name}")).exists()
        for line in path.read_text().splitlines()[1:]
    ]
    ports = {int(one[1].rsplit(":", 1)[1], 16) for one in lines if one[3] == "0A"}
    return {port for port in ports if port < first}


NOT_OURS = _in_use() if Path("/proc/net/tcp").exists() else set()


def _checked(address: object) -> None:
    host = address[0] if isinstance(address, tuple) else address
    if isinstance(address, tuple) and address[1] in NOT_OURS:
        TRIED.append(f"connect to port {address[1]}, where a program runs that no test started")
        raise BeyondThisMachine(f"a test tried to reach a program on port {address[1]}")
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
def _no_model_server_of_the_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    """The tool looks for the model servers that run here. In a test, there are none."""
    monkeypatch.setattr("facilitator.core.setup.SERVERS", ())
    monkeypatch.setattr("facilitator.core.setup.running", list)
    monkeypatch.delenv("OLLAMA_HOST", raising=False)


@pytest.fixture(autouse=True)
def _not_the_real_turn(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: Any) -> None:
    """The push that runs the tests holds the real turn, so a test that wants it waits forever."""
    if hours := sys.modules.get("hours"):
        here = tmp_path_factory.mktemp("turn")
        monkeypatch.setattr(hours, "TURN", here / "turn")
        monkeypatch.setattr(hours, "ENDED", here / "ended")


async def _tried(
    files: dict[str, str], checks: Sequence[RequirementCheck], *_: Any, **__: Any
) -> list[CheckResult]:
    """In place of the container: every test does what it should. By the names in `tryout.py`."""

    def passes(name: str) -> bool:
        number, _, folder = name.partition(" on ")
        return not folder.startswith("changed-") and folder != f"broken-{number}"

    return [
        CheckResult(one.requirement, "passed" if passes(one.requirement) else "failed")
        for one in checks
    ]


@pytest.fixture(autouse=True)
def _no_container_for_an_idea(monkeypatch: pytest.MonkeyPatch) -> None:
    """Most tests of an idea are not about its tests in code. Those that are run them for real."""
    monkeypatch.setattr("facilitator.planner.desk.Desk.run", staticmethod(_tried))


@pytest.fixture(autouse=True)
def _nothing_beyond_this_machine() -> Iterator[None]:
    """Fails the test that tried, even if the code under test caught the refusal."""
    TRIED.clear()
    yield
    tried = list(TRIED)
    TRIED.clear()
    assert not tried, f"this test tried to reach another machine: {tried}"
