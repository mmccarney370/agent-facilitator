"""Notices with fixed words, a summary after each run, and verdicts that wait for the owner."""

import argparse
import asyncio
import inspect
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from conftest import NOTICES
from test_build import PLAN, chosen, go, planned

from facilitator import cli
from facilitator.core import build as b
from facilitator.core import notices, setup
from facilitator.core.control import Halted
from facilitator.core.coordinator import Ended
from facilitator.core.history import Outcome
from facilitator.core.waiting import waits_for_the_owner

SENT = NOTICES / "sent.txt"


@pytest.fixture
def sent() -> list[str]:
    SENT.unlink(missing_ok=True)

    class Lines(list[str]):
        def read(self) -> list[str]:
            return SENT.read_text().splitlines() if SENT.exists() else []

    return Lines()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    here = setup.Model("here:9b", "", address="127.0.0.1:1", api="ollama")
    monkeypatch.setattr(
        setup, "find", lambda **_: setup.Found((), (here,), setup.Hardware((), 0, 0))
    )
    monkeypatch.setattr(setup, "load", lambda _: chosen())
    folder = tmp_path / "secret-shop"
    folder.mkdir()
    (folder / "a.py").write_text("")
    return folder


def test_a_notice_holds_fixed_words_and_nothing_of_the_project(sent: Any) -> None:
    assert list(inspect.signature(notices.send).parameters) == ["kind"]  # No room for a text.
    for kind in notices.KINDS:
        assert notices.send(kind)
    lines = sent.read()
    assert len(lines) == len(notices.KINDS)
    for kind, line in zip(notices.KINDS, lines, strict=True):
        assert line.endswith(f"{notices.TITLE} {notices.TEXT[kind]}")
        # A build stands in the status, and what was signed stands on the page.
        assert ("facilitator open" if "signed" in line else "facilitator status") in line
    assert "--urgency=critical" in lines[0] and "--urgency=normal" in lines[1]


def test_without_a_desktop_nothing_breaks(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert notices.send("ended") is False
    broken = tmp_path / "notify-send"
    broken.write_text("#!/bin/sh\nexit 1\n")
    broken.chmod(0o755)
    assert notices.send("ended") is False


@pytest.mark.parametrize(
    ("ended", "money", "kind"),
    [
        (Ended("steps_done"), False, "ended"),
        (Ended("finished"), False, "ended"),
        (Ended("no_better"), False, "ended"),
        (Ended("needs_owner", "may it?"), False, "needs you"),
        (Ended("stuck"), False, "stuck"),
        (Ended("blocked"), False, "stuck"),
        (Halted("budget", "the day is used up"), False, "stopped"),
        (Halted("owner", "you stopped it"), False, None),  # The owner knows.
        (Halted("owner", "you stopped it"), True, "stopped"),  # It was the money, in truth.
    ],
)
def test_each_end_of_a_run_has_its_notice(ended: Any, money: bool, kind: str | None) -> None:
    assert cli._notice(ended, money) == kind


async def test_a_question_is_told_at_once_and_only_once(sent: Any) -> None:
    class Asking:
        waiting = 1  # One was there before the run, and the owner knows of it.

        def questions(self) -> list[int]:
            return [0] * self.waiting

    build = Asking()
    task = asyncio.create_task(cli._until_asked(build, Path(), every=0.01))  # type: ignore[arg-type]
    await asyncio.sleep(0.05)
    assert sent.read() == []
    build.waiting = 2
    await asyncio.sleep(0.05)
    build.waiting = 1  # Answered.
    await asyncio.sleep(0.05)
    task.cancel()
    (line,) = sent.read()
    assert line.endswith(notices.TEXT["needs you"])


async def run_ends(project: Path, monkeypatch: pytest.MonkeyPatch, ended: Any, **more: Any) -> None:
    @asynccontextmanager
    async def claude(*args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        yield "adapter", None

    async def run(self: b.Build, _: Any, start_agent: Any, *__: Any, **___: Any) -> Any:
        async with start_agent():
            return ended

    monkeypatch.setattr(cli, "sandboxed_claude", claude)
    monkeypatch.setattr(b.Build, "run", run)
    assert await cli._start(planned(project, PLAN), project, **more) == 0


async def test_the_end_of_a_run_sends_one_notice_without_the_projects_name(
    project: Path, monkeypatch: pytest.MonkeyPatch, sent: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    await run_ends(project, monkeypatch, Ended("stuck"))
    (line,) = sent.read()
    assert line.endswith(notices.TEXT["stuck"]) and "secret-shop" not in line
    said = capsys.readouterr().out
    assert "Summary\n  Built: 0 of 2 steps\n  The agent worked: 0 minutes today, 0 in all" in said
    assert "Spent: nothing. No paid model was used." in said


async def test_no_notice_if_the_owner_turned_them_off_or_stopped_it(
    project: Path, monkeypatch: pytest.MonkeyPatch, sent: Any
) -> None:
    await run_ends(project, monkeypatch, Ended("steps_done"), notify=False)
    await run_ends(project, monkeypatch, Halted("owner", "you stopped it"))
    assert sent.read() == []


def test_the_flag_reaches_the_run(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[bool] = []

    async def start(build: b.Build, where: Path, *, notify: bool = True, **_: Any) -> int:
        seen.append(notify)
        return 0

    monkeypatch.setattr(cli, "_start", start)
    planned(project, PLAN)
    assert cli.main(["start", str(project)]) == 0
    assert cli.main(["start", str(project), "--no-notices"]) == 0
    assert seen == [True, False]


async def test_a_verdict_is_hidden_until_the_owner_has_judged_the_step(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    build = planned(project, PLAN)
    await go(build, project, state="done")
    assert build.to_judge() == ["S1", "S2"]
    assert cli.main(["status", str(project)]) == 0
    said = capsys.readouterr().out
    assert said.count("The verifier's verdict is hidden until then") == 2
    assert "says: done" not in said and "checks passed" not in said
    assert "Waiting for your judgement: 2." in said
    # A free build gives the number that wait, and not how many of them passed.
    assert "Free only: 0 of 2 steps are proven so far, and 2 wait for your judgement" in said

    # Enter is not a judgement, and neither is a yes.
    answers = ["yes", "RIGHT", ""]
    assert cli.judge(argparse.Namespace(project=str(project)), lambda _: answers.pop(0)) == 0
    said = capsys.readouterr().out
    assert "--- S1: Add one. ---" in said and "one() gives 1" in said
    assert "git --git-dir=" in said and "Recorded. The verifier says: done" in said
    assert "its verdict stays hidden" in said and said.count("The verifier says") == 1
    assert build.to_judge() == ["S2"]
    assert build.verdicts()["S1"].owner == "right" and not build.verdicts()["S2"].owner

    assert cli.judge(argparse.Namespace(project=str(project)), lambda _: "wrong") == 0
    assert "No step waits" not in capsys.readouterr().out
    assert cli.main(["judge", str(project)]) == 0
    assert "No step waits for your judgement." in capsys.readouterr().out
    # The checks passed twice. Only the step that the owner also called right is proven.
    summary = build.status().summary
    assert (summary.built, summary.hidden, summary.passed, summary.proven, summary.doubt) == (
        2, 0, 2, 1, 1,
    )  # fmt: skip
    assert "The verifier's checks passed: 2" in "\n".join(summary.told())
    owner = [e.body for e in build.store.history.read() if isinstance(e.body, Outcome)]
    assert [(one.ended, one.failed, one.confirmed_by) for one in owner] == [
        ("right", False, "owner"),
        ("wrong", True, "owner"),
    ]
    with pytest.raises(ValueError, match="no verdict that waits"):
        build.judge("S1", "wrong")  # Said once. It cannot be said again after the verdict was seen.


async def test_unproven_work_that_the_owner_calls_right_is_still_in_doubt(project: Path) -> None:
    build = planned(project, PLAN)
    await go(build, project, state="unproven")
    for id in build.to_judge():
        build.judge(id, "right")
    summary = build.status().summary
    assert (summary.passed, summary.proven, summary.doubt) == (0, 0, 2)
    assert "In doubt: 2" in "\n".join(summary.told())


# --- An answer has to be typed by a person, and a question that waits is not forgotten. ---


def test_an_approval_or_a_judgement_from_a_pipe_is_refused(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A program could otherwise answer "yes" or "right" for the owner without anybody seeing it."""

    def never(_prompt: str = "") -> str:
        raise AssertionError("the piped answer was read")

    monkeypatch.setattr(cli, "at_a_terminal", lambda: sys.stdin.isatty() and sys.stderr.isatty())
    monkeypatch.setattr("builtins.input", never)
    assert not cli.at_a_terminal()  # Tests have no terminal, like a pipe.
    build = planned(project, PLAN, sign=False)
    assert cli.main(["start", str(project)]) == 1  # It would ask to approve the charter.
    assert "Run this yourself in a terminal" in capsys.readouterr().err
    assert build.unsigned()
    with pytest.raises(ValueError, match="must not come from a pipe"):
        cli.typed("Do you allow this? ")


async def test_a_judgement_from_a_pipe_is_refused(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    build = planned(project, PLAN)
    await go(build, project, state="done")
    monkeypatch.setattr(cli, "at_a_terminal", lambda: False)
    monkeypatch.setattr("builtins.input", lambda _: "right")
    assert cli.main(["judge", str(project)]) == 1
    assert "Run this yourself in a terminal" in capsys.readouterr().err
    assert build.to_judge() == ["S1", "S2"]  # Nothing was recorded, and the verdicts stay hidden.


def test_reminders_come_after_10_and_30_minutes_and_then_each_hour() -> None:
    times = notices.due()
    assert [next(times) for _ in range(6)] == [10, 30, 90, 150, 210, 270]


class Time:
    """A clock that only moves when somebody sleeps, and a day that starts at a given hour."""

    def __init__(self, hour: int = 12) -> None:
        self.seconds, self.start = 0.0, hour

    def sleep(self, seconds: float) -> None:
        self.seconds += seconds

    def now(self) -> datetime:
        hours = self.start + self.seconds / 3600
        return datetime(2026, 12, 24 + int(hours // 24), int(hours % 24), int(hours * 60 % 60))


def reminded(time: Time, answered_after: float, quiet: str = "") -> list[float]:
    """The minutes at which a reminder was sent, if the owner answers after so many minutes."""
    sent: list[float] = []
    notices.remind(
        lambda: time.seconds < answered_after * 60, notices.hours(quiet),
        tell=lambda kind: sent.append(round(time.seconds / 60)), clock=lambda: time.seconds,
        now=time.now, sleep=time.sleep,
    )  # fmt: skip
    return sent


def test_the_owner_is_reminded_until_they_answer() -> None:
    assert reminded(Time(), 5) == []
    assert reminded(Time(), 20) == [10]
    assert reminded(Time(), 200) == [10, 30, 90, 150]


def test_no_reminder_in_the_owners_quiet_hours_and_one_when_they_end() -> None:
    # The question comes at 21:00. Quiet from 22 to 7: two reminders before, then one at 7.
    sent = reminded(Time(hour=21), 60 * 12, quiet="22-7")
    assert sent[:2] == [10, 30] and all(not 60 <= minute < 600 for minute in sent)
    assert sent[2] == 600  # 7 o'clock: one, and not one for each hour of the night.
    assert sent[3:] == [630, 690]
    assert notices.silent(datetime(2026, 1, 1, 23), (22, 7))
    assert notices.silent(datetime(2026, 1, 1, 6, 59), (22, 7))
    assert not notices.silent(datetime(2026, 1, 1, 7), (22, 7))
    assert notices.silent(datetime(2026, 1, 1, 13), (12, 14))
    assert not notices.silent(datetime(2026, 1, 1, 13), None)
    for wrong in ("22", "22-24", "a-b", "7 to 9"):
        with pytest.raises(ValueError, match="FROM-TO"):
            notices.hours(wrong)


def test_the_quiet_hours_are_kept_with_the_project_and_reminders_know_what_waits(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = planned(project, PLAN)
    monkeypatch.setattr(cli, "_start", lambda *_, **__: asyncio.sleep(0, 0))
    assert cli.main(["start", str(project), "--no-reminders-between", "22-7"]) == 0
    assert (build.folder / "no-reminders").read_text() == "22-7"
    assert cli.main(["start", str(project), "--no-reminders-between", "25-7"]) == 1
    assert (build.folder / "no-reminders").read_text() == "22-7"
    assert not waits_for_the_owner(build)
    build.ended_by(b.told(Ended("needs_owner")))
    assert waits_for_the_owner(build)
    assert not notices.remind_later(project, build.folder)  # Tests leave no program behind.
