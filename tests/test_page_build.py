"""The screen "The build": it shows what `status` says, and its buttons can't do more than that."""

# ruff: noqa: F811, ASYNC240
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_build import Says, Worker, go, planned, project  # noqa: F401
from test_page import add_config

from facilitator import cli
from facilitator.core import build as b
from facilitator.core import paid, password, trace
from facilitator.core import setup as s
from facilitator.page import builds as module
from facilitator.page.builds import Builds
from facilitator.page.waiting import Gone

STARTED = "started-with"


@pytest.fixture
def starts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    """In place of our own command: it only writes down how it was called, and does as told."""
    script, note = tmp_path / "python", tmp_path / STARTED
    script.write_text(
        f'#!/bin/sh\necho "$@" >> {note}\nif [ -f {tmp_path}/says ]; then cat {tmp_path}/says >&2; '
        f"exit 1; fi\nwhile [ ! -f {tmp_path}/end ]; do sleep 0.05; done\n"
    )
    script.chmod(0o755)
    monkeypatch.setattr(sys, "executable", str(script))
    yield note
    (tmp_path / "end").touch()


def ready(where: Path, *, sign: bool = True) -> tuple[b.Build, Builds]:
    add_config(where)
    return planned(where, sign=sign), Builds(s.home())


def acts(view: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {act["label"]: act for card in view["cards"] for act in card["acts"]}


def text(view: dict[str, Any]) -> str:
    return json.dumps(view, ensure_ascii=False)


def plain(some: str) -> str:
    return " ".join(some.split()).lower()


def everything(view: dict[str, Any]) -> str:
    """What the owner can read without opening anything, as one line."""
    found = []
    for card in view["cards"]:
        found += [card["over"], card["head"]]
        for one in card["texts"]:
            found += [one["head"], one["says"]]
    return plain(" ".join(found))


async def click(builds: Builds, label: str, word: str = "") -> tuple[bool, list[str]]:
    return await builds.do(acts(builds.look())[label]["key"], {"word": word})


# --- It shows the same as the command. ---


async def shows_all_of(
    builds: Builds,
    project: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    capsys.readouterr()
    assert cli.main(["status", str(project)]) == 0
    lines = [one.strip() for one in capsys.readouterr().out.splitlines()]
    page = everything(builds.look())
    for line in lines:
        # These two only say how to go on in the terminal, and the page has a button for it.
        if line and not line.startswith("To see each and answer"):
            for part in line.split("  ", 1) if line.startswith("S") else [line]:
                assert plain(part.removeprefix("The files: ")) in page, line


@pytest.mark.parametrize("state", ["done", "not_done", "unproven"])
async def test_it_shows_what_the_command_shows(
    project: Path,
    capsys: pytest.CaptureFixture[str],
    state: str,
) -> None:
    build, builds = ready(project, sign=False)
    await shows_all_of(builds, project, capsys)
    for name, what in build.unsigned():
        build.sign(name, what)
    build.record_mode("free only", by_setup=True)
    await shows_all_of(builds, project, capsys)
    await go(build, project, state=state)
    await shows_all_of(builds, project, capsys)
    build.judge("S1", "wrong")
    await shows_all_of(builds, project, capsys)
    assert f"the verifier says: {state.replace('_', ' ')}" in everything(builds.look())
    build.judge("S2", "right")
    await shows_all_of(builds, project, capsys)
    with build.store.only_run():
        (build.folder / "paused").write_text("a film")
        build.button.press("after this step")
        await shows_all_of(builds, project, capsys)
        page = everything(builds.look())
        assert "you asked it to stop: after this step" in page and "a film" in page


async def test_nothing_shown_depends_on_a_hidden_verdict(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    project: Path,
) -> None:
    seen = []
    for state in ("done", "not_done", "unproven"):
        monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / state))
        build, builds = ready(project)
        await go(build, project, state=state)
        view = builds.look()
        assert "you see their time once nothing runs" in everything(view)
        for card in view["cards"]:
            card["step"] = bool(card["step"])  # It names the commit, which has a time in it.
        seen.append(text(view).replace(f"/{state}/", "/x/"))
    assert seen[0] == seen[1] == seen[2]


async def test_the_time_of_our_checks_is_not_shown_while_it_runs(
    project: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The first step may be in its check right now, and nothing is hidden yet."""
    build, builds = ready(project)
    assert "our checks: 0 minutes today" in everything(builds.look())
    with build.store.only_run():
        assert "you see their time once nothing runs" in everything(builds.look())
        assert cli.main(["status", str(project)]) == 0
        assert "Our checks: 0" not in capsys.readouterr().out


# --- Starting. ---


async def test_the_button_starts_our_own_command_for_free(
    project: Path,
    starts: Path,
) -> None:
    _, builds = ready(project)
    before = acts(builds.look())["Start with free models"]["key"]
    assert await click(builds, "Start with free models") == (True, [])
    view = builds.look()
    assert "It is starting" in view["working"] and not acts(view)
    for key in (before, "x"):
        with pytest.raises(Gone):  # A second click starts nothing.
            await builds.do(key, {"word": ""})
    for _ in range(100):
        if starts.exists():
            break
        await asyncio.sleep(0.05)
    assert starts.read_text() == f"-m facilitator.cli start {project} --free-only\n"


async def test_two_clicks_at_once_start_one(
    project: Path, starts: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Slow(module.Started):
        def __init__(self, *some: Path) -> None:
            time.sleep(0.3)
            super().__init__(*some)

    monkeypatch.setattr(module, "Started", Slow)
    _, builds = ready(project)
    key = acts(builds.look())["Start with free models"]["key"]
    some = await asyncio.gather(
        *(builds.do(key, {"word": ""}) for _ in range(5)), return_exceptions=True
    )
    assert sum(isinstance(one, Gone) for one in some) == 4
    await asyncio.sleep(0.3)
    assert len(starts.read_text().splitlines()) == 1


async def test_its_reason_is_shown_if_it_refuses(
    project: Path,
    starts: Path,
    tmp_path: Path,
) -> None:
    _, builds = ready(project)
    (tmp_path / "says").write_text("The card has 2 GiB free, and this needs 9.")
    await click(builds, "Start with free models")
    for _ in range(100):
        if "needs 9" in text(view := builds.look()):
            break
        await asyncio.sleep(0.05)
    assert "It was not started, or it did not go on" in text(view) and not view["working"]
    assert "Start with free models" in acts(view)  # It can be tried again.
    (tmp_path / "says").write_text("Traceback (most recent call last):\n secret of the verdict")
    await click(builds, "Start with free models")
    for _ in range(100):
        if "a fault of the tool" in text(view := builds.look()):
            break
        await asyncio.sleep(0.05)
    assert "a fault of the tool" in text(view) and "secret of the verdict" not in text(view)


def pay(build: b.Build) -> None:
    paid.allow(build.folder, paid.Paid(model="claude-opus-5-5", dollars=5))


def not_free(where: Path) -> None:
    with s.config_path(where).open("a") as file:
        file.write('[models]\ncost = "best quality"\nallow_cloud = true\n')


@pytest.mark.parametrize("how", ["allowed", "mode"])
async def test_no_button_starts_or_signs_a_build_that_may_be_paid(
    project: Path,
    starts: Path,
    how: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for sign in (True, False):
        monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / f"home {sign}"))
        build, builds = ready(project, sign=sign)
        old = [act["key"] for act in acts(builds.look()).values()]
        assert old
        pay(build) if how == "allowed" else not_free(project)
        view = builds.look()
        assert not acts(view) and "no button for it here" in text(view)
        for key in old:  # Whatever the page still shows, or a program sends.
            with pytest.raises(Gone):
                await builds.do(key, {"word": "sign charter", "mode": "paid", "say": "--paid"})
    assert not starts.exists()


@pytest.mark.parametrize("how", ["allowed", "mode"])
async def test_the_command_that_it_starts_refuses_by_itself(
    project: Path,
    how: str,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Also if it became a paid one after the click."""
    build, _ = ready(project)
    pay(build) if how == "allowed" else not_free(project)

    def never(*_: object, **__: object) -> None:
        raise AssertionError("it went on")

    monkeypatch.setattr(cli, "chosen", never)
    monkeypatch.setattr(paid, "key", never)
    assert cli.main(["start", str(project), "--free-only"]) == 1
    assert "only started in the terminal" in capsys.readouterr().err
    with pytest.raises(ValueError, match="only started in the terminal"):
        await cli._start(build, project, free_only=True)
    assert cli.main(["start", str(project), "--free-only", "--paid", "x", "--limit", "1"]) == 1


async def test_nothing_starts_unsigned_or_unanswered_or_twice(
    project: Path,
    starts: Path,
) -> None:
    build, builds = ready(project, sign=False)
    assert all(label.startswith("Sign ") for label in acts(builds.look()))
    for name, what in build.unsigned():
        build.sign(name, what)
    key = acts(builds.look())["Start with free models"]["key"]
    with build.store.only_run():  # Somebody started it in the terminal meanwhile.
        assert set(acts(builds.look())) == {"Stop after this step", "Stop now"}
        with pytest.raises(Gone):
            await builds.do(key, {"word": ""})
    await go(build, project)
    assert not acts(builds.look())  # All is built.
    assert not starts.exists()


async def test_our_look_never_makes_a_build_that_starts_just_then_fail(
    project: Path,
) -> None:
    build, _ = ready(project)

    def look() -> None:
        with build.store.only_run(patience=0):
            time.sleep(0.1)

    looking = asyncio.create_task(asyncio.to_thread(look))
    await asyncio.sleep(0.03)
    assert build.running()
    await asyncio.to_thread(lambda: build.store.only_run().__enter__())
    await looking


# --- Stopping. ---


async def test_the_two_ways_to_stop_a_real_run(project: Path) -> None:
    build, builds = ready(project)
    run = asyncio.create_task(go(build, project, Worker(build.work, "two")))
    for _ in range(200):
        if (build.work / "a.py").exists() and "half" in (build.work / "a.py").read_text():
            break
        await asyncio.sleep(0.05)
    old = acts(builds.look())["Stop now"]["key"]
    assert (await click(builds, "Stop after this step"))[1] == ["It stops after this step."]
    assert set(acts(builds.look())) == {"Stop now"}
    assert (await click(builds, "Stop now"))[0]
    ended, _ = await asyncio.wait_for(run, 10)
    assert "owner" in str(ended) and list(build.standing().built) == ["S1"]
    with pytest.raises(Gone):  # An old click doesn't reach the next run.
        await builds.do(old, {"word": ""})
    assert "Go on with free models" in acts(builds.look())


# --- Signing what the build needs. ---


async def test_each_part_is_signed_by_itself_with_its_word(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[str] = []
    monkeypatch.setattr(module, "in_the_background", sent.append)
    build, builds = ready(project, sign=False)
    names = [name for name, _ in build.unsigned()]
    shown = {act["word"]: act for act in acts(builds.look()).values()}
    assert list(shown) == [f"sign {name}" for name in names]
    for name, what in build.unsigned():
        for line in build.to_sign(name, what)[1]:
            assert plain(line) in everything(builds.look())
    for word in ("", "yes", "sign", "sign S2", "SIGN S1"):
        done, told = await builds.do(shown["sign S1"]["key"], {"word": word})
        assert not done and "Nothing is signed" in told[0]
    assert len(build.unsigned()) == len(names) and not sent
    for name in names:
        act = {act["word"]: act for act in acts(builds.look()).values()}[f"sign {name}"]
        assert (await builds.do(act["key"], {"word": act["word"]}))[0]
    assert not build.unsigned() and sent == ["signed"] * len(names)
    assert [one.rsplit(", ", 1)[1] for one in trace.told(build.signed_list)] == [
        "on the page."
    ] * len(names)
    assert "Signed so far" in text(builds.look())


async def test_a_plan_that_changed_since_it_was_read_is_not_signed(
    project: Path,
) -> None:
    build, builds = ready(project, sign=False)
    old = {act["word"]: act["key"] for act in acts(builds.look()).values()}
    kept = json.loads(build.kept_text())
    kept["steps"][0]["goal"] = "Add one, and delete the rest."
    build.take_plan(json.dumps(kept))
    with pytest.raises(Gone):
        await builds.do(old["sign S1"], {"word": "sign S1"})
    assert "S1" in dict(build.unsigned())


async def test_the_whole_plan_needs_the_password_here_too(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build, builds = ready(project, sign=False)
    asked: list[str] = []

    def no(what: str) -> None:
        asked.append(what)
        raise ValueError("You closed the window")

    monkeypatch.setattr(password, "on", lambda: True)
    monkeypatch.setattr(password, "confirm", no)
    act = acts(builds.look())["Sign the plan as a whole"]
    assert "Never type it into this page" in act["before"]
    done, told = await builds.do(act["key"], {"word": "sign plan"})
    assert not done and "You closed the window" in told[0] and asked == ["plan"]
    assert "plan" in dict(build.unsigned())


def test_a_signature_in_the_terminal_is_on_the_list_as_well(
    project: Path,
) -> None:
    build, _ = ready(project, sign=False)
    assert cli.approve(build, lambda _: "yes")
    some = trace.told(build.signed_list)
    assert len(some) == 4 and all(one.endswith("in the terminal.") for one in some)


# --- More than one, none, and a broken one. ---


async def test_with_more_than_one_build_the_owner_picks(
    project: Path,
    tmp_path: Path,
) -> None:
    builds = Builds(s.home())
    assert "There is no build yet" in text(builds.look())
    ready(project)
    other = tmp_path / "other"
    other.mkdir()
    ready(other)
    view = builds.look()
    assert [card["head"] for card in view["cards"]].count("game") == 1 and len(view["cards"]) == 2
    assert not any("free" in label for label in acts(view))
    mine = next(card for card in view["cards"] if card["head"] == "other")
    await builds.do(mine["acts"][0]["key"], {"word": ""})
    assert builds.look()["cards"][0]["over"] == "other"
    await click(builds, "Show all builds")
    assert len(builds.look()["cards"]) == 2


async def test_a_broken_one_says_so_and_offers_nothing(project: Path) -> None:
    build, builds = ready(project)
    (build.folder / "store" / "history.jsonl").write_text("not ours\n")
    view = builds.look()
    assert "can't be read" in text(view) and not acts(view)


async def test_a_folder_that_says_another_project_starts_nothing(
    project: Path,
    tmp_path: Path,
    starts: Path,
) -> None:
    build, builds = ready(project)
    other = tmp_path / "other"
    other.mkdir()
    (build.folder / "config.toml").write_text(f"project = {json.dumps(str(other))}\n")
    view = builds.look()
    assert "Its project folder isn't known" in text(view) and not acts(view)


async def test_nothing_is_worked_out_again_while_nothing_changes(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build, builds = ready(project)
    first = builds.look()
    monkeypatch.setattr(b.Build, "status", lambda _: pytest.fail("looked again"))
    assert builds.look() == first
    monkeypatch.undo()
    os.environ["FACILITATOR_HOME"] = str(s.home())
    assert sys.executable and build.folder.exists()
