"""Our long runs give way to other work, and lose no finished task."""

import hashlib
import itertools
import json
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).parent
sys.path += [str(HERE), str(HERE.parent / "experiments" / "2026-12-22-sealed-set")]

import hours  # noqa: E402


@pytest.mark.parametrize(
    "at, night", [("22:59", False), ("23:00", True), ("00:00", True), ("06:59", True),
                  ("07:00", False), ("16:00", False)],
)  # fmt: skip
def test_the_night(at: str, night: bool) -> None:
    assert hours.night(datetime.fromisoformat(f"2026-12-22T{at}:00")) == night


class Machine:
    """A clock and a machine. Each wait is a minute, and `load` says how busy it then is."""

    def __init__(self, tmp: Path, monkeypatch: pytest.MonkeyPatch, start: str) -> None:
        self.time = datetime.fromisoformat(start)
        self.used = self.all = 0
        self.busy: Any = lambda now: 0.1
        self.card: Any = lambda now: False
        self.unloaded = 0
        monkeypatch.setattr(hours, "processor_time", self.processors)
        monkeypatch.setattr(hours, "others_on_the_card", lambda: self.card(self.time))
        monkeypatch.setattr(hours, "unload", self.unload)
        monkeypatch.setattr(hours, "STRETCH", 5)
        monkeypatch.setattr(hours.Awake, "LOCK", ("sleep", "infinity"))
        monkeypatch.setattr(hours, "DAY_STRETCH", 15)
        monkeypatch.setattr(hours, "ENDED", tmp / "ended")
        monkeypatch.setattr(hours, "TURN", tmp / "turn")
        self.plugged: Any = lambda now: True
        monkeypatch.setattr(hours, "plugged_in", lambda: self.plugged(self.time))

    def processors(self) -> tuple[int, int]:
        self.all += 1000
        self.used += round(1000 * self.busy(self.time))
        return self.used, self.all

    def unload(self) -> None:
        self.unloaded += 1

    def sleep(self, _: float) -> None:
        self.time += timedelta(minutes=1)
        time.sleep(0.004)
        assert self.time < datetime.fromisoformat("2026-12-25T00:00:00"), "it never ends"


def noting(tmp_path: Path, then: str) -> list[str]:
    """A command that notes each start and then does this."""
    code = f"import time; open({str(tmp_path / 'starts')!r}, 'a').write('x'); {then}"
    return [sys.executable, "-c", code]


def starts(tmp_path: Path) -> int:
    path = tmp_path / "starts"
    return len(path.read_text()) if path.exists() else 0


def at(text: str) -> datetime:
    return datetime.fromisoformat(f"2026-12-{text}:00")


def once_stopped(tmp_path: Path) -> list[str]:
    """It goes on until it is stopped. The second time it ends at once."""
    return noting(
        tmp_path, f"time.sleep(0 if len(open({str(tmp_path / 'starts')!r}).read()) > 1 else 60)"
    )


def run(machine: Machine, command: list[str], *, whole: bool = False) -> int:
    return hours.run(command, whole=whole, clock=lambda: machine.time, sleep=machine.sleep)


@pytest.mark.parametrize("start, minutes", [("22T16:00", 15), ("23T02:00", 5)])
def test_it_starts_after_15_calm_minutes_by_day_and_5_at_night(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start: str, minutes: int
) -> None:
    machine = Machine(tmp_path, monkeypatch, f"2026-12-{start}:00")
    # A build ends half an hour later. Only the calm after it counts.
    until = at(start) + timedelta(minutes=30)
    machine.busy = lambda now: 0.5 if now < until else 0.1
    began: list[datetime] = []
    real = subprocess.Popen

    def start_it(*args: Any, **more: Any) -> Any:
        began.append(machine.time)
        return real(*args, **more)

    monkeypatch.setattr(subprocess, "Popen", start_it)
    monkeypatch.setattr(hours.Awake, "hold", lambda *_: None)
    assert run(machine, noting(tmp_path, "raise SystemExit(3)")) == 3
    waited = (began[0] - until).total_seconds() / 60
    assert minutes - 3 <= waited <= minutes and machine.unloaded == 1


@pytest.mark.parametrize("what", ["other work needs the processors", "other work needs the card",
                                  "the computer is not plugged in"])  # fmt: skip
@pytest.mark.parametrize("start", ["22T09:00", "22T23:00"])
def test_it_gives_way_by_day_and_night_and_starts_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any, what: str, start: str
) -> None:
    machine = Machine(tmp_path, monkeypatch, f"2026-12-{start}:00")
    first, last = (at(start) + timedelta(hours=hour) for hour in (1, 3))
    if "card" in what:
        machine.card = lambda now: first < now < last
    elif "plugged" in what:
        machine.plugged = lambda now: not first < now < last
    else:
        machine.busy = lambda now: 0.95 if first < now < last else 0.1
    assert run(machine, once_stopped(tmp_path)) == 0
    assert starts(tmp_path) == 2 and machine.time >= last and machine.unloaded == 2
    assert what in capsys.readouterr().out


def test_the_morning_alone_does_not_stop_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-23T06:30:00")
    build = at("23T09:00")
    machine.busy = lambda now: 0.95 if build < now < build + timedelta(hours=1) else 0.1
    run(machine, once_stopped(tmp_path))
    assert starts(tmp_path) == 2 and machine.time > build
    assert capsys.readouterr().out.count("stopped:") == 1


def test_what_cannot_go_on_is_not_stopped_for_other_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-23T03:00:00")
    started = at("23T03:20")
    machine.busy = lambda now: 0.99 if now > started else 0.1
    assert run(machine, noting(tmp_path, "time.sleep(0.5)"), whole=True) == 0
    # A push once unloaded the model that other work was using. During the sealed run, it would have
    # been the verifier's.
    assert machine.unloaded == 0
    assert starts(tmp_path) == 1 and machine.time > started + timedelta(minutes=20)
    assert "stopped" not in capsys.readouterr().out


def test_a_push_waits_for_calm_but_not_for_the_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T14:00:00")
    machine.card = lambda now: True
    machine.busy = lambda now: 0.9 if now < at("22T14:30") else 0.1
    assert run(machine, noting(tmp_path, "pass"), whole=True) == 0
    assert starts(tmp_path) == 1 and machine.time >= at("22T14:45")


def test_work_on_the_card_still_waits_for_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T14:00:00")
    machine.card = lambda now: now < at("22T16:00")
    assert run(machine, noting(tmp_path, "pass")) == 0
    assert starts(tmp_path) == 1 and machine.time >= at("22T16:00")


def test_the_next_command_follows_at_once_unless_somebody_needs_the_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T12:00:00")
    run(machine, noting(tmp_path, "pass"))
    then = machine.time
    run(machine, noting(tmp_path, "pass"))
    assert machine.time - then < timedelta(minutes=12) and starts(tmp_path) == 2
    then = machine.time
    machine.card = lambda now: now < then + timedelta(minutes=2)
    run(machine, noting(tmp_path, "pass"))
    assert machine.time - then >= timedelta(minutes=15)
    monkeypatch.setattr(hours, "NEXT", 0)
    assert not hours.follows()


def test_a_push_never_follows_at_once_and_nothing_follows_it_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One did, and the full tests ran beside tries that have five minutes each."""
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T12:00:00")
    run(machine, noting(tmp_path, "pass"))
    for whole in (True, False):
        then = machine.time
        run(machine, noting(tmp_path, "pass"), whole=whole)
        assert machine.time - then >= timedelta(minutes=12)
        (tmp_path / "ended").unlink(missing_ok=whole)
    assert starts(tmp_path) == 3


@pytest.mark.parametrize("whole", [True, False])
def test_only_one_of_our_commands_runs_at_a_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, whole: bool
) -> None:
    """The agents use the card, so the processors are calm all the while."""
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T12:00:00")
    other, until = hours.my_turn(False), at("22T14:00")
    assert other and hours.my_turn(True) is None and hours.my_turn(False) is None

    def plugged(now: datetime) -> bool:  # Asked before each start, a push's as well.
        if now >= until:
            other.__exit__(None, None, None)
        return True

    machine.plugged = plugged
    assert run(machine, noting(tmp_path, "pass"), whole=whole) == 0
    assert until <= machine.time < until + timedelta(minutes=12) and starts(tmp_path) == 1
    mine = hours.my_turn(False)  # It is free again.
    assert mine
    mine.__exit__(None, None, None)


def test_no_test_can_take_or_wait_for_the_real_turn() -> None:
    """The first push with turns refused itself: one of its own tests waited for its turn."""
    real = Path.home() / ".local/share/agent-facilitator"
    assert not {hours.TURN.parent, hours.ENDED.parent} & {real, *real.parents}


def test_a_push_may_run_beside_the_sealed_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T12:00:00")
    monkeypatch.setattr(hours, "sealed_run_is_going", lambda: True)
    verifier = hours.my_turn(False)
    assert verifier and run(machine, noting(tmp_path, "pass"), whole=True) == 0
    verifier.__exit__(None, None, None)
    assert machine.time < at("22T12:40")


def test_it_ends_what_does_not_listen(monkeypatch: pytest.MonkeyPatch) -> None:
    code = "import signal, time; [signal.signal(s, signal.SIG_IGN) for s in (2, 15)]; print(1)"
    work = subprocess.Popen(
        [sys.executable, "-uc", code + "; time.sleep(60)"], start_new_session=True,
        stdout=subprocess.PIPE,
    )  # fmt: skip
    assert work.stdout and work.stdout.readline()
    wait = work.wait
    monkeypatch.setattr(work, "wait", lambda _: wait(0.2))
    with pytest.raises(subprocess.TimeoutExpired):
        wait(0.05)
    hours.stop(work)
    assert wait(5) == -signal.SIGKILL
    work.stdout.close()


# The real script of the sealed run, in a real process, with a made-up set, model and containers.
SEALED = """
import asyncio, sys
from pathlib import Path
import pytest
import test_sealed_run as t
from test_sealed_run import s, v
where, patch = Path(sys.argv[1]), pytest.MonkeyPatch()
make_place = getattr(t.place, "__wrapped__", None) or t.place._get_wrapped_function()
if sys.argv[2] == "run":  # As on the next evening: everything is there and frozen already.
    async def frozen_already(**_):
        pass
    real, Path.mkdir = Path.mkdir, lambda *a, **k: None
    real_freeze, s.freeze = s.freeze, frozen_already
place = make_place(where, patch)
if sys.argv[2] == "run":
    Path.mkdir, s.freeze = real, real_freeze
    asyncio.run(s.freeze(write_it=False))  # Refuses a setup that is not the frozen one.
if sys.argv[2] == "seal":
    t.make(place, [3] * 150)
    s.seal()
else:
    seen = t.fake(patch)
    fast = v.verify
    async def verify(task, written):
        await asyncio.sleep(0.02)
        return await fast(task, written)
    patch.setattr(v, "verify", verify)
    asyncio.run(s.run())
"""


@pytest.mark.parametrize("sign", [signal.SIGINT, signal.SIGKILL])
def test_the_sealed_run_stops_every_morning_and_loses_nothing(
    tmp_path: Path, sign: signal.Signals
) -> None:
    def start(what: str) -> subprocess.Popen[bytes]:
        return subprocess.Popen([sys.executable, "-c", SEALED, str(tmp_path), what],
                                cwd=HERE, stderr=subprocess.PIPE)  # fmt: skip

    sealing = start("seal")
    assert sealing.communicate()[1] == b"" and sealing.returncode == 0
    results, before = tmp_path / "set" / "results", dict[str, bytes]()
    for night in itertools.count(1):
        work = start("run")
        while work.poll() is None and len(list(results.glob("*.json"))) < min(
            150, len(before) + 60
        ):
            time.sleep(0.005)
        if len(before) + 60 < 150:
            work.send_signal(sign)
        error = work.communicate()[1].decode()
        now = {path.name: path.read_bytes() for path in results.glob("*.json")}
        assert before.items() <= now.items(), error  # Not one result is lost or done again.
        before = now
        if work.returncode == 0:
            break
        assert night < 5, error
    assert len(before) == 150 and night == 3
    noted = json.loads((tmp_path / "set" / "hashes.json").read_text())
    for name, text in before.items():
        assert noted[str(int(name[:3]))]["sha256"] == hashlib.sha256(text).hexdigest()
    prints = {json.dumps(json.loads(text)["fingerprints"]) for text in before.values()}
    assert len(prints) == 1 and not (tmp_path / "set" / "tries").exists()


def test_the_computer_is_kept_awake_while_it_works_and_while_it_waits_at_night(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T21:00:00")
    # A build until 1, one from 8 to 10, and the second start ends at once.
    machine.busy = lambda now: 0.6 if now < at("23T01:00") or 8 <= now.hour < 10 else 0.1
    held: dict[str, bool] = {}
    real, locks = hours.Awake.hold, []

    def hold(self: hours.Awake, wanted: bool) -> None:
        real(self, wanted)
        locks.append(self)
        held[f"{machine.time:%d %H}"] = self.lock is not None and self.lock.poll() is None

    monkeypatch.setattr(hours.Awake, "hold", hold)
    run(machine, once_stopped(tmp_path))
    assert not held["22 21"] and not held["22 22"] and held["22 23"] and held["23 00"]
    assert held["23 03"] and held["23 07"] and not held["23 09"]
    assert locks[-1].lock is None  # And not after the end.


def test_a_lost_lock_is_taken_again(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hours.Awake, "LOCK", ("sleep", "infinity"))
    awake = hours.Awake()
    awake.hold(True)
    assert awake.lock
    first = awake.lock
    first.kill()
    first.wait()
    awake.hold(True)
    assert awake.lock and awake.lock is not first and awake.lock.poll() is None
    awake.hold(False)
    assert awake.lock is None


def test_what_was_in_progress_when_the_computer_slept_starts_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T23:00:00")
    one = datetime.fromisoformat("2026-12-23T01:00:00")
    monkeypatch.setattr(hours, "slept", lambda: 5000 if machine.time > one else 100)
    assert run(machine, once_stopped(tmp_path), whole=True) == 0
    assert starts(tmp_path) == 2 and "the computer slept" in capsys.readouterr().out
