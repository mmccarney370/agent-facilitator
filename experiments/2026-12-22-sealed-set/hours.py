"""Runs a command only in the quiet hours, and only while nobody else needs the machine.

    python hours.py [--needs MINUTES] [--whole] [--after FOLDER] [--open TIME] -- COMMAND...

It waits for 11 PM and a calm machine. If other work starts, it stops the command, frees the card
and waits again. At 7 AM it stops it for the day. Then the command starts anew, so it has to go on
where it was, as `agents.py` and `sealed_run.py` do.

In the quiet hours it keeps the computer from going to sleep, also while it waits. If the computer
sleeps anyway, what was in progress is stopped and starts again.

--needs    does not start it with less time than this left before 7.
--whole    does not stop it for other work, only at 7. For what gives way itself or cannot go on.
--open     the owner allowed it from this time on, for this one night: 2026-12-22T18:45
           Once other work needs the machine, that is over until 11 PM, also for the next command.
--after    in the last 40 minutes, stops it as soon as there is a new file in this folder. So a task
           that was just finished is the last one, and none is thrown away.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

URL = "http://127.0.0.1:11435"
START, STOP = 23, 7
# Holds the day on which other work ended an early start.
CLOSED = Path.home() / ".local/share/agent-facilitator/early-start-over"
# Shares of all processors over five minutes. Our own work uses about a quarter.
CALM, BUSY = 0.25, 0.50
EVERY, STRETCH = 15, 20  # Seconds, and how many of these make five minutes.
LAST = 40  # Minutes. The longest task so far took 33.


def left(now: datetime, opened: datetime | None = None) -> float:
    """Minutes until the quiet hours end, or 0 outside them."""
    # Only in the evening of that very day.
    early = opened is not None and opened <= now and opened.date() == now.date()
    if early and CLOSED.exists() and CLOSED.read_text() == str(now.date()):
        early = False
    if STOP <= now.hour < START and not (early and opened and opened.hour >= STOP):
        return 0
    end = now.replace(hour=STOP, minute=0, second=0, microsecond=0)
    return ((end if now.hour < STOP else end + timedelta(days=1)) - now).total_seconds() / 60


def processor_time() -> tuple[int, int]:
    found = [int(one) for one in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9]]
    return sum(found) - found[3] - found[4], sum(found)


class Load:
    """The share of all processors in use over the last five minutes."""

    def __init__(self) -> None:
        self.seen: deque[tuple[int, int]] = deque(maxlen=STRETCH + 1)

    def now(self) -> float | None:
        self.seen.append(processor_time())
        if len(self.seen) <= STRETCH:
            return None
        (used, all_), (used_now, all_now) = self.seen[0], self.seen[-1]
        return (used_now - used) / max(1, all_now - all_)


def others_on_the_card() -> bool:
    done = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=process_name", "--format=csv,noheader"],
        capture_output=True, text=True,
    )  # fmt: skip
    return done.returncode != 0 or any(
        "agent-facil" not in one for one in done.stdout.splitlines() if one.strip()
    )


def unload() -> None:
    with contextlib.suppress(OSError, ValueError):
        with urllib.request.urlopen(f"{URL}/api/ps", timeout=10) as reply:
            loaded = [one["name"] for one in json.load(reply)["models"]]
        for name in loaded:
            body = json.dumps({"model": name, "keep_alive": 0}).encode()
            urllib.request.urlopen(f"{URL}/api/generate", body, timeout=60).close()


def stop(work: subprocess.Popen[bytes]) -> None:
    """The way Ctrl-C does, so that it can clean up. By force if it does not end."""
    for sign, seconds in ((signal.SIGINT, 45), (signal.SIGTERM, 10), (signal.SIGKILL, 10)):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(work.pid, sign)
        with contextlib.suppress(subprocess.TimeoutExpired):
            work.wait(seconds)
            break
    with contextlib.suppress(ProcessLookupError):
        os.killpg(work.pid, signal.SIGKILL)  # What it started, if anything is left.


def slept() -> float:
    """For how many seconds the computer has slept since it was started."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


class Awake:
    """Keeps the computer from going to sleep in the quiet hours, and only then."""

    LOCK = (
        "systemd-inhibit", "--what=sleep:idle", "--who=Agent Facilitator", "--why=A night run",
        "--mode=block", "sleep", "infinity",
    )  # fmt: skip

    def __init__(self) -> None:
        self.lock: subprocess.Popen[bytes] | None = None

    def hold(self, wanted: bool) -> None:
        if wanted and (self.lock is None or self.lock.poll() is not None):
            if self.lock is not None:
                say("the sleep lock was lost, so it is taken again")
            self.lock = subprocess.Popen(self.LOCK, start_new_session=True)
        elif not wanted and self.lock is not None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.lock.pid, signal.SIGTERM)
            self.lock.wait()
            self.lock = None


def close(now: datetime) -> None:
    """Other work needs the machine, so an early start is over."""
    if STOP <= now.hour < START and not (CLOSED.exists() and CLOSED.read_text() == str(now.date())):
        CLOSED.write_text(str(now.date()))
        say("other work is there, so nothing starts again before 11 PM")


def say(text: str) -> None:
    print(f"{datetime.now():%d %b %H:%M} {text}", flush=True)


def files(folder: Path | None) -> set[str]:
    return {path.name for path in folder.glob("*.json")} if folder and folder.exists() else set()


def run(
    command: list[str], needs: float = 5, *, whole: bool = False,
    after: Path | None = None, opened: datetime | None = None,
    clock: Callable[[], datetime] = datetime.now, sleep: Callable[[float], None] = time.sleep,
) -> int:  # fmt: skip
    awake = Awake()
    try:
        return in_turns(
            command,
            needs,
            whole,
            after,
            lambda: left(clock(), opened),
            lambda: close(clock()),
            sleep,
            awake,
        )
    finally:
        awake.hold(False)


def in_turns(
    command: list[str], needs: float, whole: bool, after: Path | None,
    remaining: Callable[[], float], over: Callable[[], None], sleep: Callable[[float], None],
    awake: Awake,
) -> int:  # fmt: skip
    while True:
        load = Load()
        while True:
            share = load.now()
            awake.hold(remaining() >= needs)
            if (
                remaining() >= needs and share is not None and share < CALM
                and not others_on_the_card()
            ):  # fmt: skip
                break
            if remaining() and (others_on_the_card() or (share is not None and share > BUSY)):
                over()
            sleep(EVERY)
        say(f"starts: {' '.join(command)[-100:]}")
        work = subprocess.Popen(command, start_new_session=True)
        load, had, why, asleep = Load(), files(after), "", slept()
        try:
            while work.poll() is None:
                sleep(EVERY)
                share, time_left = load.now(), remaining()
                awake.hold(time_left > 0)
                if slept() - asleep > 2:
                    why = "the computer slept"
                elif time_left == 0:
                    why = "the quiet hours are over"
                elif after and time_left <= LAST and files(after) - had:
                    why = "a task was just finished, and there is no time for another"
                elif not whole and share is not None and share > BUSY:
                    why = "other work needs the processors"
                elif not whole and others_on_the_card():
                    why = "other work needs the card"
                if time_left > LAST:
                    had = files(after)
                if why and work.poll() is None:
                    stop(work)
                    break
                why = ""
        except BaseException:
            stop(work)
            unload()
            raise
        if not why:
            say(f"ended with {work.returncode}")
            unload()
            return work.returncode
        unload()
        say(f"stopped: {why}")
        if "other work" in why:
            over()
        if "no time" in why:
            awake.hold(False)
            while remaining():
                sleep(EVERY)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    parser = argparse.ArgumentParser()
    parser.add_argument("--needs", type=float, default=5)
    parser.add_argument("--whole", action="store_true")
    parser.add_argument("--after", type=Path)
    parser.add_argument("--open", type=datetime.fromisoformat)
    parser.add_argument("command", nargs="+")
    told = parser.parse_args()
    os.nice(19)
    raise SystemExit(
        run(told.command, told.needs, whole=told.whole, after=told.after, opened=told.open)
    )
