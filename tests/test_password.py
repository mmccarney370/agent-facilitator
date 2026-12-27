"""The option that a whole plan, and money, need the password of the owner's computer.

No test opens the system's real window. A made-up program answers in its place. It knows the
password, and writes down all that our tool tells it.
"""

import argparse
import json
import shlex
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, get_args

import pytest
from test_build import PLAN, go, planned
from test_notices import project, sent

from facilitator import cli
from facilitator.core import build as b
from facilitator.core import paid, password
from facilitator.core.plan import WHOLE

__all__ = ["project", "sent"]
WORD = "correct-horse-battery-7"  # Made up. It is typed into the system's window, and only there.
MODEL = "claude-opus-5-6"
SYSTEM = """#!/usr/bin/python3 -I
import json, os, sys
from pathlib import Path
here = Path(__file__).parent
with (here / "asked.jsonl").open("a") as file:
    said = {"words": sys.argv[1:], "variables": dict(os.environ), "typed": sys.stdin.read()}
    file.write(json.dumps(said) + chr(10))
quietly, after = json.loads((here / "answers.json").read_text())
if "--allow-user-interaction" not in sys.argv:
    sys.exit(quietly)
if (here / "typed").exists():  # The owner types into the window.
    after = 0 if (here / "typed").read_text() == (here / "password").read_text() else 1
sys.exit(after)
"""


class System:
    """What stands in for polkit."""

    def __init__(self, folder: Path) -> None:
        self.folder, self.program = folder, folder / "pkcheck"
        self.program.write_text(SYSTEM)
        self.program.chmod(0o755)
        (folder / "password").write_text(WORD)
        self.says(2, 0)

    def says(self, quietly: int, after: int) -> None:
        (self.folder / "answers.json").write_text(json.dumps([quietly, after]))

    def types(self, word: str) -> None:
        (self.folder / "typed").write_text(word)

    def asked(self) -> list[dict[str, Any]]:
        file = self.folder / "asked.jsonl"
        return [json.loads(row) for row in file.read_text().splitlines()] if file.exists() else []

    def windows(self) -> list[str]:
        """Which question stood in each window that opened."""
        rows = [one["words"] for one in self.asked()]
        return [row[1].rpartition(".")[2] for row in rows if "--allow-user-interaction" in row]


@pytest.fixture
def system(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> System:
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    folder = tmp_path / "system"
    folder.mkdir()
    made = System(folder)
    monkeypatch.setattr(password, "PKCHECK", made.program)
    monkeypatch.setattr(password, "INSTALLED", folder / password.POLICY.name)
    shutil.copy(password.POLICY, password.INSTALLED)
    return made


@pytest.fixture
def on(system: System) -> System:
    password.switch().parent.mkdir(exist_ok=True)
    password.switch().touch()
    return system


# --- Only a clear yes counts. ---


def test_no_test_can_open_the_real_window() -> None:
    assert not password.PKCHECK.exists() and password.PKCHECK != Path("/usr/bin/pkcheck")
    with pytest.raises(password.NotConfirmed, match="has no polkit"):
        password.ask("plan")


def test_with_the_option_off_nobody_is_asked(system: System) -> None:
    for what in get_args(password.What):
        password.confirm(what)
    assert not system.asked()


@pytest.mark.parametrize("what", get_args(password.What))
def test_it_asks_the_system_twice_and_the_second_time_with_a_window(
    on: System, what: password.What
) -> None:
    password.confirm(what)
    password.confirm(what)  # It never remembers a yes.
    assert on.windows() == [password.ACTIONS[what].rpartition(".")[2]] * 2
    assert ["--allow-user-interaction" in one["words"] for one in on.asked()] == [False, True] * 2


@pytest.mark.parametrize("after", [1, 2, 3, 4, 126, 127])
def test_whatever_is_not_a_yes_is_a_no(on: System, after: int) -> None:
    on.says(2, after)
    with pytest.raises(password.NotConfirmed, match="nothing was signed"):
        password.confirm("plan")


@pytest.mark.parametrize("quietly", [0, 1, 3, 126, 127])
def test_a_system_that_does_not_have_to_ask_gets_no_window(on: System, quietly: int) -> None:
    """A yes without a window means that nobody typed anything."""
    on.says(quietly, 0)
    with pytest.raises(password.NotConfirmed) as said:
        password.confirm("money")
    assert ("without asking" in str(said.value)) == (quietly == 0) and not on.windows()


def test_without_the_right_file_or_program_it_is_a_no(on: System) -> None:
    installed = password.INSTALLED
    installed.write_text(installed.read_text().replace("auth_self", "auth_self_keep"))
    with pytest.raises(password.NotConfirmed, match="isn't the one that belongs to this tool"):
        password.confirm("plan")
    installed.unlink()
    with pytest.raises(password.NotConfirmed, match="isn't in the system's folder yet"):
        password.confirm("plan")
    shutil.copy(password.POLICY, installed)
    on.program.chmod(0o600)  # It can't be started.
    with pytest.raises(password.NotConfirmed):
        password.confirm("plan")
    assert not on.asked()


# --- Where it stands: at the one signature without which nothing is built or paid. ---


def rest(build: b.Build) -> tuple[str, str]:
    """Signs all but the plan as a whole, and returns that."""
    for name, text in build.unsigned():
        if name != WHOLE:
            build.sign(name, text)
    [left] = build.unsigned()
    return left


async def test_no_whole_plan_without_a_yes_whoever_calls(project: Path, on: System) -> None:
    build = planned(project, sign=False)
    name, text = rest(build)
    assert not on.asked()  # The charter and the single steps need no password.
    on.says(2, 3)
    with pytest.raises(password.NotConfirmed, match="You closed the window"):
        build.sign(name, text)
    assert build.unsigned() == [(name, text)]
    with pytest.raises(ValueError, match="not approved yet: the plan as a whole"):
        await go(build, project)
    on.says(2, 0)
    build.sign(name, text)
    assert not build.unsigned() and on.windows() == ["sign-plan", "sign-plan"]


def test_a_changed_plan_needs_it_again_and_so_does_money(project: Path, on: System) -> None:
    build = planned(project, sign=False)
    build.sign(*rest(build))
    build.take_plan(json.dumps(PLAN | {"minutes": {"day": 7}}))
    build.sign(*rest(build))
    paid.allow(build.folder, paid.Paid(model=MODEL, dollars=15))
    on.says(2, 1)
    with pytest.raises(password.NotConfirmed, match="Your system said no"):
        build.sign(*rest(build))
    assert [name for name, _ in build.unsigned()] == [WHOLE]  # So nothing can be spent either.
    assert on.windows() == ["sign-plan", "sign-plan", "allow-money"]


def test_what_changes_while_the_window_is_open_is_not_signed(
    project: Path, on: System, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = planned(project, sign=False)
    name, text = rest(build)
    answer = password._answer

    def meanwhile(what: password.What, *, window: bool) -> int:
        if window:
            build.take_plan(json.dumps(PLAN | {"minutes": {"day": 999}}))
        return answer(what, window=window)

    monkeypatch.setattr(password, "_answer", meanwhile)
    with pytest.raises(ValueError, match="has changed since you read it"):
        build.sign(name, text)
    assert WHOLE in dict(build.unsigned())


def test_a_start_ends_without_a_yes_and_says_why(
    project: Path, on: System, sent: Any, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(PLAN))
    args = argparse.Namespace(
        project=str(project), plan=str(plan), idea=None, paid=None, limit=None, no_notices=False,
        no_reminders_between=None, quiet=False, quiet_card_percent=None, free_only=False,
    )  # fmt: skip
    on.types("wrong")
    with pytest.raises(password.NotConfirmed, match="Your system said no"):
        cli.start(args, lambda _: "yes")
    assert "your system asks for your password, in a window of its own" in capsys.readouterr().out
    assert [one for one in sent.read() if "Something was signed" in one]
    assert len(sent.read()) == 1  # One for all that was signed, and nothing has begun.
    build = cli._build(str(project))
    assert [name for name, _ in build.unsigned()] == [WHOLE] and not build.begun()


# --- The password itself is nowhere in our tool. ---


def test_our_tool_never_gets_the_password(
    project: Path,
    on: System,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("DBUS_SYSTEM_BUS_ADDRESS", "unix:path=/elsewhere")
    on.types(WORD)
    build = planned(project, sign=False)
    build.sign(*rest(build))
    assert not build.unsigned()
    assert cli.main(["password", "off"]) == 0 == cli.main(["password", "on"])
    for one in on.asked():
        assert one["typed"] == "" and "DBUS_SYSTEM_BUS_ADDRESS" not in one["variables"]
        words = one["words"]
        assert words[0] == "--action-id" and words[1] in password.ACTIONS.values()
        assert words[2] == "--process" and words[4:] in ([], ["--allow-user-interaction"])
        assert all(part.isdigit() for part in words[3].split(","))
    ours = [
        path for path in tmp_path.rglob("*") if path.is_file() and on.folder not in path.parents
    ]
    assert len(ours) > 5
    assert not [path for path in ours if WORD.encode() in path.read_bytes()]
    assert WORD not in "".join(capfd.readouterr())


# --- Turning it on and off. ---


def test_the_command_turns_it_on_and_off_with_the_password_each_time(
    system: System, capsys: pytest.CaptureFixture[str]
) -> None:
    system.says(2, 3)
    assert cli.main(["password", "on"]) == 1 and not password.on()
    system.says(2, 0)
    assert cli.main(["password", "on"]) == 0 and password.on()
    assert password.switch().stat().st_mode & 0o777 == 0o600
    system.says(2, 1)
    assert cli.main(["password", "off"]) == 1 and password.on()
    assert f"delete this file yourself: {password.switch()}" in capsys.readouterr().err
    system.says(2, 0)
    assert cli.main(["password", "off"]) == 0 and not password.on()
    assert system.windows() == ["change-option"] * 4
    assert cli.main(["password", "off"]) == 0 and "off already" in capsys.readouterr().out
    assert len(system.windows()) == 4


def test_it_says_what_to_do_first(system: System, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["password"]) == 0
    assert "To turn it on: facilitator password on" in capsys.readouterr().out
    password.INSTALLED.unlink()
    assert cli.main(["password"]) == 0
    text = capsys.readouterr().out
    assert str(password.POLICY) in text and password.install() in text
    assert text.count("sudo") == 2  # Named once, and in the command itself.
    assert not system.asked()


def test_the_command_to_copy_works_in_a_folder_with_spaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    there = tmp_path / "Agent Facilitator" / password.POLICY.name
    monkeypatch.setattr(password, "POLICY", there)
    assert shlex.split(password.install()) == [
        "sudo", "install", "-m", "644", str(there), str(password.INSTALLED)
    ]  # fmt: skip


def test_the_file_for_the_system_gives_no_right_to_anything() -> None:
    root = ET.fromstring(password.POLICY.read_text())
    assert [one.tag for one in root] == ["vendor", "vendor_url", *["action"] * 3]
    actions = root.findall("action")
    assert {one.get("id") for one in actions} == set(password.ACTIONS.values())
    said = set[str]()
    for one in actions:
        assert [part.tag for part in one] == ["description", "message", "defaults"]
        rights = {part.tag: part.text for part in one.find("defaults") or []}
        assert rights == {"allow_any": "no", "allow_inactive": "no", "allow_active": "auth_self"}
        said.add(one.findtext("message") or "")
    assert len(said) == 3 and len([one for one in said if "COST YOU MONEY" in one]) == 1
