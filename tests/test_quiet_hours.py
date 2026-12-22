"""Our long runs keep to the quiet hours, give way, and lose no finished task."""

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
    "at, minutes",
    [("22:59", 0), ("23:00", 480), ("23:30", 450), ("00:00", 420), ("06:59", 1), ("07:00", 0),
     ("16:00", 0)],
)  # fmt: skip
def test_the_quiet_hours(at: str, minutes: int) -> None:
    assert hours.left(datetime.fromisoformat(f"2026-12-22T{at}:00")) == minutes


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
        monkeypatch.setattr(hours, "CLOSED", tmp / "closed")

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


def test_it_waits_for_eleven_and_a_calm_machine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T16:00:00")
    # The builds go on until half past midnight.
    until = datetime.fromisoformat("2026-12-23T00:30:00")
    machine.busy = lambda now: 0.5 if now < until else 0.1
    assert hours.run(noting(tmp_path, "raise SystemExit(3)"), clock=lambda: machine.time,
                     sleep=machine.sleep) == 3  # fmt: skip
    assert machine.time >= until and starts(tmp_path) == 1 and machine.unloaded == 1


@pytest.mark.parametrize("what", ["processors", "card"])
def test_it_gives_way_and_starts_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any, what: str
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T23:00:00")
    first, last = (datetime.fromisoformat(f"2026-12-23T0{hour}:00:00") for hour in (1, 3))
    if what == "card":
        machine.card = lambda now: first < now < last
    else:
        machine.busy = lambda now: 0.95 if first < now < last else 0.1
    then = f"time.sleep(0 if len(open({str(tmp_path / 'starts')!r}).read()) > 1 else 60)"
    assert hours.run(noting(tmp_path, then), clock=lambda: machine.time, sleep=machine.sleep) == 0
    assert starts(tmp_path) == 2 and machine.time >= last and machine.unloaded == 2
    assert f"other work needs the {what}" in capsys.readouterr().out


def test_what_cannot_go_on_is_not_stopped_for_other_work_but_at_seven(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-23T03:00:00")
    machine.busy = lambda now: 0.99 if now.hour == 4 else 0.1
    then = f"time.sleep(0 if len(open({str(tmp_path / 'starts')!r}).read()) > 1 else 60)"
    assert hours.run(noting(tmp_path, then), whole=True, clock=lambda: machine.time,
                     sleep=machine.sleep) == 0  # fmt: skip
    said = capsys.readouterr().out
    assert "the quiet hours are over" in said and "other work" not in said
    assert machine.time >= datetime.fromisoformat("2026-12-23T23:00:00")


def test_it_does_not_start_what_would_not_fit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-23T06:10:00")
    hours.run(noting(tmp_path, "pass"), 60, clock=lambda: machine.time, sleep=machine.sleep)
    assert machine.time >= datetime.fromisoformat("2026-12-23T23:00:00")


def test_the_last_task_before_seven_is_finished_and_no_new_one_is_begun(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-23T06:00:00")
    results = tmp_path / "results"
    results.mkdir()
    (results / "001.json").write_text("{}")
    sleep = machine.sleep

    def and_finish(seconds: float) -> None:
        sleep(seconds)
        if machine.time.hour == 6 and machine.time.minute == 35:
            (results / "002.json").write_text("{}")

    then = f"time.sleep(0 if len(open({str(tmp_path / 'starts')!r}).read()) > 1 else 60)"
    hours.run(noting(tmp_path, then), after=results, clock=lambda: machine.time, sleep=and_finish)
    said = capsys.readouterr().out
    assert "a task was just finished" in said and "hours are over" not in said
    assert starts(tmp_path) == 2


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
        while work.poll() is None and len(hours.files(results)) < min(150, len(before) + 60):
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


def test_the_computer_is_kept_awake_only_in_the_quiet_hours(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T22:00:00")
    # The builds go on until 1, and the command does not end before 7.
    machine.busy = lambda now: 0.5 if now.day == 22 or now.hour < 1 else 0.1
    held: dict[str, bool] = {}
    real, locks = hours.Awake.hold, []

    def hold(self: hours.Awake, wanted: bool) -> None:
        real(self, wanted)
        locks.append(self)
        held[f"{machine.time:%d %H}"] = self.lock is not None and self.lock.poll() is None

    monkeypatch.setattr(hours.Awake, "hold", hold)
    then = f"time.sleep(0 if len(open({str(tmp_path / 'starts')!r}).read()) > 1 else 60)"
    hours.run(noting(tmp_path, then), clock=lambda: machine.time, sleep=machine.sleep)
    assert not held["22 22"] and held["22 23"] and held["23 00"] and held["23 03"]
    assert not held["23 07"] and not held["23 15"]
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
    then = f"time.sleep(0 if len(open({str(tmp_path / 'starts')!r}).read()) > 1 else 60)"
    assert hours.run(noting(tmp_path, then), whole=True, clock=lambda: machine.time,
                     sleep=machine.sleep) == 0  # fmt: skip
    assert starts(tmp_path) == 2 and "the computer slept" in capsys.readouterr().out


def test_the_owner_can_open_one_evening_earlier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hours, "CLOSED", tmp_path / "closed")

    def left(at: str) -> float:
        opened = datetime.fromisoformat("2026-12-22T18:45:00")
        return hours.left(datetime.fromisoformat(f"2026-12-{at}:00"), opened)

    assert left("22T18:44") == 0 and left("22T18:45") == 735 and left("22T23:00") == 480
    assert left("23T06:59") == 1 and left("23T07:00") == left("23T18:50") == 0
    assert left("23T23:00") == 480
    hours.close(datetime.fromisoformat("2026-12-22T19:30:00"))
    assert left("22T19:31") == 0 and left("22T23:00") == 480


@pytest.mark.parametrize("what", ["processors", "card"])
@pytest.mark.parametrize("running", [True, False])
def test_an_early_start_ends_with_the_first_other_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, what: str, running: bool
) -> None:
    machine = Machine(tmp_path, monkeypatch, "2026-12-22T18:45:00")
    # A short build in the evening, during our work or between two commands.
    first, last = (datetime.fromisoformat(f"2026-12-22T{at}:00") for at in ("19:15", "19:40"))
    if what == "card":
        machine.card = lambda now: first < now < last
    else:
        machine.busy = lambda now: 0.95 if first < now < last else 0.1
    if not running:
        machine.time = first
    then = f"time.sleep(0 if len(open({str(tmp_path / 'starts')!r}).read()) > 1 else 60)"
    if not running:
        then = "pass"
    hours.run(noting(tmp_path, then), clock=lambda: machine.time, sleep=machine.sleep,
              opened=datetime.fromisoformat("2026-12-22T18:45:00"))  # fmt: skip
    assert machine.time >= datetime.fromisoformat("2026-12-22T23:00:00")
    assert starts(tmp_path) == (2 if running else 1)
