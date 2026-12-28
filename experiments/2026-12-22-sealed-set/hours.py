"""Runs a command only while nobody else needs the machine, day or night.

    python hours.py [--whole] -- COMMAND...

While the sealed run is going, nothing else starts here, except with --whole: that is for tests and
pushes, which don't use the model server.

It starts when the machine is plugged in, nobody else uses the card, and the processors were calm:
for 5 minutes from 11 PM to 7 AM, and for 15 minutes at any other time. If other work starts or the
machine is unplugged, it stops the command, frees the card and waits again. Then the command starts
anew, so it has to go on where it was, as `agents.py` and `sealed_run.py` do. A command that follows
within two minutes of one that ended here does not wait again.

Only one of our commands runs at a time. Work on the card leaves the processors calm, so the load
alone does not show it.

While a command runs, and while it waits at night, it keeps the computer from going to sleep. If the
computer sleeps anyway, what was in progress is stopped and starts again.

--whole    does not stop it for other work. For something short that cannot go on where it was. It
           also leaves the loaded model alone: that one belongs to other work. It always waits for
           calm, but not for the card, which it must not use: a program of the owner's that only
           stands by there would hold it up for hours. And it may run beside the sealed run, which
           lasts for days and does again whatever a busy machine disturbed.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from collections import deque
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

URL = "http://127.0.0.1:11435"
NIGHT, MORNING = 23, 7
# Shares of all processors over some minutes. Our own work uses about a quarter.
CALM, BUSY = 0.25, 0.50
EVERY = 15  # Seconds.
STRETCH, DAY_STRETCH = 20, 60  # How many of these make 5 and 15 minutes.
NEXT = 120  # Seconds within which the next command may follow.
ENDED = Path.home() / ".local/share/agent-facilitator/last-command-ended"
SEALED = Path.home() / ".local/share/agent-facilitator/sealed-set/running"
TURN = Path.home() / ".local/share/agent-facilitator/turn"


def night(now: datetime) -> bool:
    return not MORNING <= now.hour < NIGHT


def plugged_in() -> bool:
    for one in Path("/sys/class/power_supply").glob("*"):
        if (one / "type").read_text().strip() == "Mains":
            return (one / "online").read_text().strip() == "1"
    return True  # A computer without a battery.


def processor_time() -> tuple[int, int]:
    found = [int(one) for one in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9]]
    return sum(found) - found[3] - found[4], sum(found)


class Load:
    """The share of all processors in use over the last minutes."""

    def __init__(self) -> None:
        self.seen: deque[tuple[int, int]] = deque(maxlen=DAY_STRETCH + 1)

    def look(self) -> None:
        self.seen.append(processor_time())

    def over(self, stretch: int) -> float | None:
        """Nothing until it has looked for that long."""
        if len(self.seen) <= stretch:
            return None
        (used, all_), (used_now, all_now) = self.seen[-stretch - 1], self.seen[-1]
        return (used_now - used) / max(1, all_now - all_)

    def calm(self, stretch: int) -> bool:
        """In each 5 minutes of it, so that a short build is not lost in a long calm."""
        if len(self.seen) <= stretch:
            return False
        rows = list(self.seen)[-stretch - 1 :]
        return all(
            (new[0] - old[0]) / max(1, new[1] - old[1]) < CALM
            for old, new in zip(rows, rows[STRETCH:], strict=False)
        )


def others_on_the_card() -> bool:
    done = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=process_name", "--format=csv,noheader"],
        capture_output=True, text=True,
    )  # fmt: skip
    return done.returncode != 0 or any(
        "agent-facil" not in one for one in done.stdout.splitlines() if one.strip()
    )


def sealed_run_is_going() -> bool:
    """It holds this lock, and nothing else may use the model server meanwhile."""
    try:
        with SEALED.open() as file:
            fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        pass
    return False


def my_turn(whole: bool) -> contextlib.AbstractContextManager[object] | None:
    """Held while a command runs, and nothing if another one of ours has it."""
    if whole and sealed_run_is_going():
        return contextlib.nullcontext()
    TURN.parent.mkdir(parents=True, exist_ok=True)
    file = TURN.open("a")
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        file.close()
        return None
    return file


def unload() -> None:
    with contextlib.suppress(OSError, ValueError):
        with urllib.request.urlopen(f"{URL}/api/ps", timeout=10) as reply:
            loaded = [one["name"] for one in json.load(reply)["models"]]
        for name in loaded:
            body = json.dumps({"model": name, "keep_alive": 0}).encode()
            urllib.request.urlopen(f"{URL}/api/generate", body, timeout=60).close()


def free_the_card(whole: bool) -> None:
    """After work that uses the model server. A push does not, so a loaded model is not its own."""
    if not whole:
        unload()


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
    """Keeps the computer from going to sleep while that is wanted."""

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


def say(text: str) -> None:
    print(f"{datetime.now():%d %b %H:%M} {text}", flush=True)


def follows() -> bool:
    """Did another command end here just now?"""
    try:
        return 0 <= time.clock_gettime(time.CLOCK_BOOTTIME) - float(ENDED.read_text()) < NEXT
    except (OSError, ValueError):
        return False


def run(
    command: list[str], *, whole: bool = False,
    clock: Callable[[], datetime] = datetime.now, sleep: Callable[[float], None] = time.sleep,
) -> int:  # fmt: skip
    awake = Awake()
    try:
        return in_turns(command, whole, clock, sleep, awake)
    finally:
        awake.hold(False)


def in_turns(
    command: list[str], whole: bool, clock: Callable[[], datetime],
    sleep: Callable[[float], None], awake: Awake,
) -> int:  # fmt: skip
    at_once = not whole and follows()
    while True:
        load = Load()
        while True:
            load.look()
            awake.hold(night(clock()))
            calm = at_once or load.calm(STRETCH if night(clock()) else DAY_STRETCH)
            free = whole or not (others_on_the_card() or sealed_run_is_going())
            if calm and plugged_in() and free and (turn := my_turn(whole)):
                break
            at_once = False
            sleep(EVERY)
        at_once = False
        awake.hold(True)
        with turn:
            say(f"starts: {' '.join(command)[-100:]}")
            work = subprocess.Popen(command, start_new_session=True)
            load, why, asleep = Load(), "", slept()
            try:
                while work.poll() is None:
                    sleep(EVERY)
                    load.look()
                    awake.hold(True)
                    share = load.over(STRETCH)
                    if slept() - asleep > 2:
                        why = "the computer slept"
                    elif not whole and share is not None and share > BUSY:
                        why = "other work needs the processors"
                    elif not whole and others_on_the_card():
                        why = "other work needs the card"
                    elif not whole and not plugged_in():
                        why = "the computer is not plugged in"
                    if why and work.poll() is None:
                        stop(work)
                        break
                    why = ""
            except BaseException:
                stop(work)
                free_the_card(whole)
                raise
            free_the_card(whole)
            if not why:
                say(f"ended with {work.returncode}")
                if not whole:  # Nothing follows a push at once.
                    ENDED.parent.mkdir(parents=True, exist_ok=True)
                    ENDED.write_text(str(time.clock_gettime(time.CLOCK_BOOTTIME)))
                return work.returncode
        say(f"stopped: {why}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    parser = argparse.ArgumentParser()
    parser.add_argument("--whole", action="store_true")
    parser.add_argument("command", nargs="+")
    told = parser.parse_args()
    os.nice(19)
    raise SystemExit(run(told.command, whole=told.whole))
