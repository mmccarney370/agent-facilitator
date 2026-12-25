"""Quiet mode: a build gives the computer back when somebody else needs it, and waits.

It only looks at how busy the computer is, and it only holds the tool's own work. It stops no
program and changes no setting.

- **Before it starts and after each pause** it waits for a calm stretch: plugged in, nobody else on
  the graphics card, and the processors calm for 5 minutes at night and 15 by day, in every 5
  minutes of that.
- **If other work starts,** it closes the gate in `pause.py`. Every single request to a model asks
  the gate first, and so does every run of checks. What is under way ends, and the next one waits.
  So no finished work is lost.
- **Its own load is not other work.** What this program, its containers and its model server use
  while they answer us is taken off before the processors are judged.
- **It frees the graphics memory** in a pause, but only of a model that this build loaded itself
  and that nothing else used while it watched. Otherwise the model stays, and it says why.
- **A pause counts against nobody:** every limit of a run is measured with a clock that stands
  still while the gate is closed.
- **The sleep lock ends with this program,** however it ends, so none can be left behind.

What it cannot do:

- It cannot be sure that no other program will want the model later. It only knows who loaded it
  and whether somebody else used it during half a minute. A wrong guess costs that program one
  loading of the model, and breaks nothing.
- Its own load is measured for containers only on Linux with cgroups of version 2. Where that
  cannot be read, its own containers count as other work. If it then pauses three times in a row
  soon after going on, it stays paused, tells the owner and waits for `facilitator resume`.
- On the card it knows its own model server by the port that the server listens on. For a server
  of another account it cannot, and then it only looks at the card while it is paused.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import time
import urllib.request
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

GRAPHICS = 20  # Percent of the card. A program that draws counts from this much use on.


@dataclass(frozen=True)
class Rules:
    calm: float = 0.25  # The share of all processors below which the machine counts as calm.
    busy: float = 0.50  # The share over `busy_minutes` above which other work needs them.
    night: int = 23  # From this hour to `morning`, a shorter calm is enough.
    morning: int = 7
    calm_night: float = 5  # Minutes.
    calm_day: float = 15
    busy_minutes: float = 5
    every: float = 15  # Seconds between two looks.
    soon: float = 10  # Minutes. A run that is stopped sooner than this was stopped "soon".
    in_a_row: int = 3  # So many of those in a row end the build.
    # Percent of the card from which a program that draws counts as other work. Not yet measured
    # against a real game. `facilitator start --quiet-card-percent` sets it.
    graphics: int = GRAPHICS

    def looks(self, minutes: float) -> int:
        return max(1, round(minutes * 60 / self.every))


def processor_time() -> tuple[int, int]:
    """The time that all processors worked, and all of their time. Linux only."""
    found = [int(one) for one in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9]]
    return sum(found) - found[3] - found[4], sum(found)


def plugged_in() -> bool:
    for one in Path("/sys/class/power_supply").glob("*"):
        with contextlib.suppress(OSError):
            if (one / "type").read_text().strip() == "Mains":
                return (one / "online").read_text().strip() == "1"
    return True  # A computer without a battery.


def slept() -> float:
    """For how many seconds the computer has slept since it was started."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


def really_using(table: str, graphics: int = GRAPHICS) -> set[int]:
    """The programs in the table of `nvidia-smi pmon` that really use the card.

    A program that only computes on it counts as soon as it is there: it holds memory that we
    need. A program that draws, such as a game, counts only while it keeps the card busy. So
    does one that draws and computes, as a browser or another desktop program can: it is always
    there, and it would keep a build waiting for ever. The desktop itself causes no pause.
    """
    found = set()
    for line in table.splitlines():
        fields = line.split()
        if line.startswith("#") or len(fields) < 4 or not fields[1].isdigit():
            continue
        kind, busy = fields[2], fields[3]
        if kind == "C" or (busy.isdigit() and int(busy) >= graphics):
            found.add(int(fields[1]))
    return found


def _nvidia(*args: str) -> str | None:
    program = shutil.which("nvidia-smi")
    if program is None:
        return ""
    try:
        done = subprocess.run(  # noqa: S603
            [program, *args], capture_output=True, text=True, timeout=20, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def on_the_card(graphics: int = GRAPHICS) -> set[int] | None:
    """The programs that really use a graphics card. None if that cannot be asked.

    Programs that draw are asked for as well as those that compute: a game is one of the first,
    and the list of the second kind alone leaves it out.
    """
    if shutil.which("nvidia-smi") is None:
        return set()  # No card of a kind that we can ask, so there is nothing to give back.
    table = _nvidia("pmon", "-c", "1")
    if table is not None:
        return really_using(table, graphics)
    listed = _nvidia("--query-compute-apps=pid", "--format=csv,noheader")  # Older drivers.
    return None if listed is None else {int(one) for one in listed.split() if one.isdigit()}


def model_servers() -> set[int]:
    """Every `ollama serve` on this machine, of any account. Reading this needs no extra rights."""
    found = set()
    for one in Path("/proc").glob("[0-9]*/cmdline"):
        with contextlib.suppress(OSError, ValueError):
            words = one.read_bytes().split(b"\0")
            if words[0].rsplit(b"/", 1)[-1] == b"ollama" and b"serve" in words[1:2]:
                found.add(int(one.parent.name))
    return found


def our_servers(
    ports: Iterable[int],
    by_port: Callable[[int], set[int]] | None = None,
    servers: Callable[[], set[int]] = model_servers,
    with_children: Callable[[Iterable[int]], set[int]] | None = None,
) -> set[int] | None:
    """Our model servers and all that they started. None if they cannot be told from others.

    A server of our own account is found by the port that it listens on. One that runs under an
    account of its own, as the standard installation on Linux does, does not show that to us. If
    it is then the only model server on this machine, it has to be the one that answers us. With
    several of them, or with none to be seen, there is no way to tell without more rights.
    """
    by_port, with_children = by_port or listening, with_children or family
    roots = {pid for port in ports for pid in by_port(port)}
    if not roots:
        every = servers()
        if len(every) != 1:
            return None
        roots = every
    return with_children(roots)


def listening(port: int) -> set[int]:
    """The programs of this account that listen on a port of this machine."""
    program = shutil.which("ss")
    if program is None:
        return set()
    try:
        done = subprocess.run(  # noqa: S603
            [program, "-Hltnp", f"sport = :{port}"],
            capture_output=True, text=True, timeout=20, check=False,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return set()
    return {int(one) for one in re.findall(r"pid=(\d+)", done.stdout)}


def family(roots: Iterable[int], parents: dict[int, int] | None = None) -> set[int]:
    """These programs and all that they started."""
    if parents is None:
        parents = {}
        for stat in Path("/proc").glob("[0-9]*/stat"):
            with contextlib.suppress(OSError, ValueError, IndexError):
                # The name can hold spaces and brackets, so count from the last bracket.
                parents[int(stat.parent.name)] = int(stat.read_text().rsplit(")", 1)[1].split()[1])
    found = set(roots)
    while more := {child for child, parent in parents.items() if parent in found} - found:
        found |= more
    return found


_TICKS = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100


def used_by(pids: Iterable[int]) -> float:
    """Seconds of processor time of these programs, with the children that they have waited for."""
    ticks = 0
    for pid in pids:
        with contextlib.suppress(OSError, ValueError, IndexError):
            fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            ticks += sum(int(one) for one in fields[11:15])  # utime, stime, cutime, cstime.
    return ticks / _TICKS


def container_names(pids: Iterable[int]) -> set[str]:
    """The containers that these programs started with `docker run --name`."""
    names = set()
    for pid in pids:
        with contextlib.suppress(OSError):
            words = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
            if b"docker" in words[:1] and b"--name" in words:
                names.add(words[words.index(b"--name") + 1].decode(errors="replace"))
    return names


def used_by_containers(names: set[str]) -> float | None:
    """Seconds of processor time of these containers. None if that cannot be read here."""
    if not names:
        return 0.0
    program = shutil.which("docker")
    if program is None:
        return None
    try:
        done = subprocess.run(  # noqa: S603
            [program, "ps", "--no-trunc", "--format", "{{.ID}} {{.Names}}"],
            capture_output=True, text=True, timeout=20, check=False,
        )  # fmt: skip
        listed = [line.split() for line in done.stdout.splitlines()]
        ids = [one[0] for one in listed if len(one) == 2 and one[1] in names]
        seconds = 0.0
        for one in ids:
            stat = Path(f"/sys/fs/cgroup/system.slice/docker-{one}.scope/cpu.stat").read_text()
            seconds += int(dict(line.split() for line in stat.splitlines())["usage_usec"]) / 1e6
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError):
        return None
    return seconds


class Own:
    """How much processor time the tool's own work has used, as a sum that only grows.

    It counts this program and what it started, its containers, and its model servers for as long
    as one of our own requests is with them. A server that answers somebody else is other work.
    """

    def __init__(self, ports: Iterable[int], asking: Callable[[], bool]) -> None:
        self.ports, self.asking = sorted(set(ports)), asking
        self.total = 0.0
        self._last: dict[str, float] = {}

    def _grown(self, part: str, now: float | None, counts: bool = True) -> None:
        before = self._last.get(part)
        if now is None:
            self._last.pop(part, None)
            return
        if counts and before is not None:
            self.total += max(0.0, now - before)
        self._last[part] = now

    def look(self) -> float:
        mine = family([os.getpid()])
        self._grown("program", used_by(mine))
        self._grown("containers", used_by_containers(container_names(mine)))
        servers = family(pid for port in self.ports for pid in listening(port))
        self._grown("servers", used_by(servers), counts=self.asking())
        return self.total


@dataclass
class Machine:
    """What is looked at. Each part can be replaced, for another system or for a test."""

    processors: Callable[[], tuple[int, int]] = processor_time
    plugged_in: Callable[[], bool] = plugged_in
    card: Callable[[], set[int] | None] = on_the_card
    # Our own model servers and what they started. None: they cannot be told from others.
    ours: Callable[[], set[int] | None] = set
    slept: Callable[[], float] = slept
    now: Callable[[], datetime] = datetime.now
    # Seconds of processor time that our own work has used so far. 0 where it cannot be told.
    own: Callable[[], float] = lambda: 0.0


def for_servers(
    addresses: Iterable[str],
    asking: Callable[[], bool] = lambda: True,
    graphics: int = GRAPHICS,
) -> Machine:
    """This machine, with the model servers at these addresses counted as our own.

    `asking` says whether one of our own requests is with a model now.
    """
    ports = sorted({int(one.rsplit(":", 1)[1]) for one in addresses})
    return Machine(
        card=lambda: on_the_card(graphics),
        ours=lambda: our_servers(ports),
        own=Own(ports, asking).look,
    )


@dataclass
class Watch:
    rules: Rules = field(default_factory=Rules)
    machine: Machine = field(default_factory=Machine)
    cut: str = ""  # Why the run in progress was stopped. Empty if quiet mode did not stop it.

    def __post_init__(self) -> None:
        self._seen: deque[tuple[int, int, float]] = deque(
            maxlen=self.rules.looks(self.rules.calm_day) + 1
        )
        self._asleep = self.machine.slept()

    def night(self) -> bool:
        return not self.rules.morning <= self.machine.now().hour < self.rules.night

    def fresh(self) -> None:
        """Forget what was seen. For the start of a wait and of a run."""
        self._seen.clear()
        self._asleep = self.machine.slept()

    def look(self) -> None:
        used, whole = self.machine.processors()
        self._seen.append((used, whole, self.machine.own() * _TICKS))

    def _share(self, old: tuple[int, int, float], new: tuple[int, int, float]) -> float:
        """The share of all processors that others used. Our own work is taken off first."""
        others = (new[0] - old[0]) - max(0.0, new[2] - old[2])
        return max(0.0, others) / max(1, new[1] - old[1])

    def others_on_the_card(self) -> str:
        """Why the card is not free for us. Our own models may be on it at any time."""
        there = self.machine.card()
        if there is None:
            return "the graphics card cannot be asked who uses it"
        ours = self.machine.ours()
        if ours is None:
            return ""  # Our server cannot be told from others, so the card is not judged at all.
        return "other work needs the graphics card" if there - ours else ""

    def blind(self) -> str:
        """What it cannot watch on this machine, to be said at the start. Empty if nothing."""
        if self.machine.ours() is None:
            return (
                "it cannot tell its own model server from other programs here, so it does NOT "
                "watch the graphics card. It watches the processors, the plug and sleep"
            )
        if self.machine.card() is None:
            return "the graphics card cannot be asked who uses it, so it will not start"
        return ""

    def waits_for(self) -> str:
        """Why no run may start yet. Empty once it may."""
        if not self.machine.plugged_in():
            return "the computer is not plugged in"
        if why := self.others_on_the_card():
            return why
        whole = self.rules.looks(self.rules.calm_night if self.night() else self.rules.calm_day)
        if len(self._seen) <= whole:
            return "the processors have to be calm for some minutes first"
        rows, part = list(self._seen)[-whole - 1 :], self.rules.looks(self.rules.calm_night)
        # In each 5 minutes of it, so that a short build of the owner's is not lost in a long calm.
        calm = all(
            self._share(old, new) < self.rules.calm
            for old, new in zip(rows, rows[part:], strict=False)
        )
        return "" if calm else "other work uses the processors"

    def must_stop(self) -> str:
        """Why the run has to give the computer back now. Empty if it may go on."""
        if self.machine.slept() - self._asleep > 2:
            return "the computer slept"
        if not self.machine.plugged_in():
            return "the computer is not plugged in"
        if why := self.others_on_the_card():
            return why
        stretch = self.rules.looks(self.rules.busy_minutes)
        if len(self._seen) > stretch:
            if self._share(self._seen[-stretch - 1], self._seen[-1]) > self.rules.busy:
                return "other work needs the processors"
        return ""


def lock_command(pid: int) -> list[str]:
    """Keeps the computer awake for as long as the program `pid` lives, and not a moment longer.

    `tail --pid` ends by itself when that program is gone, however it went. A lock that waits to
    be told can be left behind for days, and two of ours once were.
    """
    return [
        "systemd-inhibit", "--what=sleep:idle", "--who=Agent Facilitator",
        "--why=A build is running", "--mode=block", *_until_gone(pid),
    ]  # fmt: skip


def _until_gone(pid: int) -> list[str]:
    return ["tail", f"--pid={pid}", "-f", os.devnull]


class Awake:
    """Keeps the computer from going to sleep while that is wanted."""

    def __init__(self, command: list[str] | None = None) -> None:
        self.command = command if command is not None else lock_command(os.getpid())
        self.lock: subprocess.Popen[bytes] | None = None
        self.possible = shutil.which(self.command[0]) is not None

    def hold(self, wanted: bool) -> None:
        if not self.possible:
            return
        if wanted and (self.lock is None or self.lock.poll() is not None):
            with contextlib.suppress(OSError):
                self.lock = subprocess.Popen(  # noqa: S603
                    self.command, start_new_session=True,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )  # fmt: skip
        elif not wanted and self.lock is not None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.lock.pid, signal.SIGTERM)
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.lock.wait(10)
            self.lock = None


def _ask(url: str, body: dict[str, object] | None = None, seconds: float = 20) -> object:
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(url, data, timeout=seconds) as reply:  # noqa: S310 - our own server
        return json.load(reply)


class Loaded:
    """One model on one of our Ollama servers, and whether this build may take it off the card."""

    def __init__(
        self, address: str, name: str, ask: Callable[..., object] = _ask, watch: float = 30
    ) -> None:
        self.url, self.name, self._ask, self.watch = f"http://{address}", name, ask, watch
        self.mine: bool | None = None  # Did this build load it? None if the server did not say.

    def _expires(self) -> str | None:
        """Until when the server keeps it. Every request of anybody moves that. None: not loaded."""
        said = self._ask(f"{self.url}/api/ps")
        models = said["models"] if isinstance(said, dict) else []
        full = self.name if ":" in self.name.rsplit("/", 1)[-1] else f"{self.name}:latest"
        return next((str(one.get("expires_at")) for one in models if one.get("name") == full), None)

    def before(self) -> None:
        """To be asked before this build's first request. What is loaded by then is not ours."""
        try:
            self.mine = self._expires() is None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.mine = None

    def free(
        self,
        idle: Callable[[], bool],
        sleep: Callable[[float], None] = time.sleep,
        patience: float = 1800,
    ) -> str:
        """Take the model off the card if that is safe. Says what it did, and why not if not."""
        if self.mine is None:
            return f"{self.name} stays on the card: its server did not say who loaded it"
        if not self.mine:
            return f"{self.name} stays on the card: it was loaded before this build started"
        waited = 0.0
        while not idle():  # A request of our own that is under way would only load it again.
            if waited >= patience:
                return f"{self.name} stays on the card: a request of our own did not end"
            sleep(1)
            waited += 1
        try:
            first = self._expires()
            if first is None:
                return f"{self.name} is no longer on the card"
            sleep(self.watch)
            if self._expires() != first:
                return f"{self.name} stays on the card: something else used it during the pause"
            if not idle():
                return f"{self.name} stays on the card: the build went on"
            self._ask(f"{self.url}/api/generate", {"model": self.name, "keep_alive": 0}, 60)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return f"{self.name} stays on the card: its server did not answer clearly"
        return f"{self.name} was taken off the card. It is loaded again when the build goes on"
