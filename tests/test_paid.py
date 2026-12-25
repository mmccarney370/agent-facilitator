"""A paid model for one build: the owner's yes, one sum that never grows, and a key nobody sees."""

import asyncio
import getpass
import json
import logging
import re
import stat
import subprocess
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr
from test_build import PLAN, chosen, planned

from facilitator import cli
from facilitator.agents import sandboxed
from facilitator.agents.sandboxed import sandboxed_claude
from facilitator.agents.turn import run_turn
from facilitator.core import build as b
from facilitator.core import paid as p
from facilitator.core import setup
from facilitator.core.control import Halted
from facilitator.policy.permissions import EditsWithinRoot
from facilitator.testing.fake_model import FakeModel
from facilitator.testing.needs import image_exists
from facilitator.workspace.credential_proxy import ANTHROPIC
from facilitator.workspace.sandbox import WORKSPACE
from facilitator.workspace.spending import Spending

KEY = "sk-ant-api03-" + "pretend" * 5
MODEL = "claude-opus-5-6"


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    (tmp_path / "game").mkdir()
    return tmp_path / "game"


def test_the_key_is_kept_for_the_owner_alone_and_never_shown(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(getpass, "getpass", lambda _: f" {KEY}\n")
    assert cli.main(["key"]) == 1  # Not in a terminal, so perhaps in a chat.
    assert not p.key_path().exists()
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("sys.stderr.isatty", lambda: True, raising=False)
    assert cli.main(["key"]) == 0
    assert p.key().get_secret_value() == KEY
    assert stat.S_IMODE(p.key_path().stat().st_mode) == 0o600
    said = capsys.readouterr()
    assert KEY not in said.out + said.err + repr(p.key())
    p.key_path().chmod(0o640)
    with pytest.raises(ValueError, match="others can read"):
        p.key()
    assert cli.main(["key", "--remove"]) == 0 and not p.key_path().exists()


@pytest.mark.parametrize("kind", ["api03", "api04", "usr"])
def test_the_kinds_of_keys_for_the_api_are_taken(project: Path, kind: str) -> None:
    p.keep_key(f"sk-ant-{kind}-" + "x1" * 20)
    assert p.key().get_secret_value().startswith(f"sk-ant-{kind}-")


@pytest.mark.parametrize(
    "wrong",
    [
        f"sk-ant-{kind}-" + "x" * 40
        for kind in ("oat01", "ort01", "sid01", "admin01", "admin", "new")
    ]
    + ["", "sk-proj-" + "x" * 40],
)
def test_a_login_or_another_key_is_refused_without_being_shown(project: Path, wrong: str) -> None:
    with pytest.raises(ValueError, match="not a key for the API") as error:
        p.keep_key(wrong)
    assert not wrong or wrong not in str(error.value)


def test_the_owner_allows_it_once_and_the_sum_never_grows(project: Path) -> None:
    build = planned(project)

    def begin(*args: str, says: str = "yes") -> bool:
        told = ["start", str(project), *args]
        found: list[Any] = []
        original, cli.start = cli.start, lambda given: found.append(given) or 0  # type: ignore
        try:
            cli.main(told)
        finally:
            cli.start = original
        return cli.allow_paid(build, found[0], lambda _: says)

    paid = ("--paid", MODEL, "--limit", "15")
    with pytest.raises(ValueError, match="no key"):
        begin(*paid)
    p.keep_key(KEY)
    assert not begin(*paid, says="") and p.paid(build.folder) is None
    for wrong in (("--paid", MODEL), ("--limit", "15"), ("--paid", "gpt", "--limit", "15")):
        with pytest.raises(ValueError):
            begin(*wrong)
    assert begin(*paid)
    money = p.spending(build.folder)
    money.ask(json.dumps({"model": MODEL, "max_tokens": 1000, "messages": []}).encode())
    spent = money.spent
    assert spent > 0
    # Going on, with the same words or none, asks nothing and gives nothing.
    assert begin(*paid, says="no") and begin(says="no")
    assert p.spending(build.folder).spent == spent
    for more in (
        ("--paid", MODEL, "--limit", "30"),
        ("--paid", "claude-opus-5-5", "--limit", "15"),
    ):
        with pytest.raises(ValueError, match="that stays"):
            begin(*more)
    (build.folder / "spending.json").unlink()
    with pytest.raises(ValueError, match="has been spent"):  # Never a fresh sum.
        p.spending(build.folder)


def ready(project: Path, monkeypatch: pytest.MonkeyPatch, program: str = "claude") -> b.Build:
    build = planned(project, PLAN)
    p.keep_key(KEY)
    p.allow(build.folder, p.Paid(model=MODEL, dollars=15))
    here = setup.Model("here:9b", "", address="127.0.0.1:1", api="ollama")
    config = chosen()
    config["agent"] = {"program": program, "model": ""}
    config["models"] = {"allow_cloud": True, "cost": "best quality"}
    monkeypatch.setattr(setup, "load", lambda _: config)
    found = setup.Found((), (here,), setup.Hardware((), 0, 0))
    monkeypatch.setattr(setup, "find", lambda **_: found)
    return build


async def test_the_build_uses_the_key_and_the_sum_and_stops_when_it_is_gone(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    build, given = ready(project, monkeypatch), []

    @asynccontextmanager
    async def claude(*args: Any, **more: Any) -> AsyncIterator[Any]:
        given.append((args, more))
        yield "adapter", None

    async def run(self: b.Build, _: Any, start_agent: Any, *__: Any, **___: Any) -> Any:
        async with start_agent():
            money: Spending = given[0][1]["spending"]
            money.stop("the limit of $15.00 is reached")
            for _ in range(100):
                await asyncio.sleep(0.05)
                if self.button.pressed() == "now":
                    return Halted("owner", "you stopped it")
        raise AssertionError("it was not stopped")

    monkeypatch.setattr(cli, "sandboxed_claude", claude)
    monkeypatch.setattr(b.Build, "run", run)
    assert await cli._start(build, project) == 0
    ((args, more),) = given
    assert args == (build.work, ANTHROPIC, SecretStr(KEY), MODEL)
    assert more["cloud"] is True and more["effort"] == "medium"
    said = capsys.readouterr().out
    assert "the money, and not the agent, ended it" in said and KEY not in said
    assert "not the agent" in build.status().last


async def test_only_claude_can_be_paid(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="only be used with claude"):
        await cli._start(ready(project, monkeypatch, "codex"), project)


@pytest.mark.docker
@pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")
async def test_the_real_agent_asks_for_this_model_at_medium_effort(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def here(*_: Any) -> str:
        return ""

    monkeypatch.setattr(sandboxed, "check", here)
    model = FakeModel("GO", "Read", {"file_path": f"{WORKSPACE}/a.txt"})
    upstream = replace(ANTHROPIC, base_url=await model.start())
    money = Spending.create(tmp_path / "money" / "spending.json", 15)
    work = tmp_path / "work"
    work.mkdir()
    try:
        async with sandboxed_claude(
            work, upstream, SecretStr(KEY), MODEL, spending=money, effort="medium"
        ) as (adapter, _):
            session = await adapter.new_session()
            await run_turn(adapter, session, "GO", EditsWithinRoot(WORKSPACE))
    finally:
        await model.close()
    asked = [one for one in model.seen if one.path == "/v1/messages"]
    assert asked and {(one.model, one.effort) for one in asked} == {(MODEL, "medium")}
    assert not money.stopped and 0 < money.spent < 1


# Any kind, also one that does not exist yet. Those made up for tests are shorter or put together.
REAL = re.compile(rb"sk-ant-[A-Za-z0-9_-]{30,}")


def keys_in(repository: Path) -> list[str]:
    """Git's names of all that it keeps, in every commit, message and file, that hold a key."""
    git = ["git", "-C", str(repository)]
    listed = subprocess.run(
        [*git, "rev-list", "--objects", "--all"], capture_output=True, check=True
    ).stdout
    names = b"\n".join(line.split(b" ")[0] for line in listed.splitlines())
    kept = subprocess.run([*git, "cat-file", "--batch"], input=names, capture_output=True).stdout
    found, at = [], 0
    while at < len(kept):
        end = kept.index(b"\n", at)
        name, _, size = kept[at:end].split(b" ")
        at = end + 1 + int(size) + 1
        if REAL.search(kept, end, at):
            found.append(name.decode())
    return found


@pytest.mark.parametrize("kind", ["api03", "usr", "usr01", "oat01", "admin01", "sid01", "new"])
def test_a_real_key_of_any_kind_would_be_seen(kind: str) -> None:
    assert REAL.search(f"key = 'sk-ant-{kind}-{'aB3_-' * 8}'".encode())


def test_nothing_that_git_keeps_looks_like_a_real_key() -> None:
    """Runs before each push as well, over every file and the whole history."""
    root = Path(__file__).parents[1]
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True)
    files = [root / name.decode() for name in listed.stdout.split(b"\0") if name]
    assert len(files) > 100
    assert not [path for path in files if path.is_file() and REAL.search(path.read_bytes())]
    assert keys_in(root) == []


def test_a_key_that_was_deleted_is_still_found_in_the_history(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        who = ["-c", "user.name=t", "-c", "user.email=t@localhost"]
        subprocess.run(["git", "-C", str(tmp_path), *who, *args], check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / "a.txt").write_text("nothing\n")
    git("add", "-A")
    git("commit", "-qm", "one")
    assert keys_in(tmp_path) == []
    (tmp_path / "a.txt").write_text("sk-ant-usr-" + "made-up" * 8)
    git("commit", "-qam", "two")
    (tmp_path / "a.txt").write_text("nothing\n")
    git("commit", "-qam", "three")
    assert len(keys_in(tmp_path)) == 1
    git("commit", "-q", "--allow-empty", "-m", "sk-ant-api03-" + "made-up" * 8)
    assert len(keys_in(tmp_path)) == 2


def holding(folder: Path, word: str) -> list[Path]:
    return [x for x in folder.rglob("*") if x.is_file() and word.encode() in x.read_bytes()]


SEARCH = """
for word in "$@"; do
  found=no
  for file in /proc/[0-9]*/environ /proc/[0-9]*/cmdline; do
    grep -qaF -- "$word" "$file" 2>/dev/null && case $file in /proc/$$/*) ;; *) found=yes ;; esac
  done
  grep -rqaF --exclude-dir=proc --exclude-dir=sys -- "$word" / 2>/dev/null && found=yes
  echo $found
done
"""


@pytest.mark.docker
@pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")
async def test_the_key_reaches_the_provider_and_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Looks for it inside of the container, in all logs, on the command line and on the disk."""

    async def here(*_: Any) -> str:
        return ""

    monkeypatch.setattr(sandboxed, "check", here)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    p.keep_key(KEY)
    caplog.set_level(logging.DEBUG)
    model = FakeModel("GO", "Read", {"file_path": f"{WORKSPACE}/a.txt"})
    upstream = replace(ANTHROPIC, base_url=await model.start())
    money = Spending.create(tmp_path / "build" / "spending.json", 15)
    work = tmp_path / "build" / "work"
    work.mkdir()

    async def docker(*args: str) -> str:
        run = await asyncio.create_subprocess_exec(
            "docker", *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        return (await run.communicate())[0].decode()

    try:
        async with sandboxed_claude(
            work, upstream, p.key(), MODEL, spending=money, effort="medium"
        ) as (adapter, proxy):
            session = await adapter.new_session()
            await run_turn(adapter, session, "GO", EditsWithinRoot(WORKSPACE))
            argv = list(adapter._command.argv)
            name = argv[argv.index("--name") + 1]
            # The stand-in has to be found, or the search itself does not work.
            inside = await docker("exec", name, "sh", "-c", SEARCH, "sh", KEY, proxy.placeholder)
            about = await docker("inspect", name)
            shown = repr(proxy) + repr(adapter._command)
    finally:
        await model.close()
    assert inside.split() == ["no", "yes"]
    assert proxy.placeholder in about and KEY not in about
    assert KEY not in " ".join(argv) + shown + caplog.text
    sent = [one.headers for one in model.seen if one.path == "/v1/messages"]
    assert sent and all(headers["x-api-key"] == KEY for headers in sent)
    assert holding(tmp_path, KEY) == [p.key_path()]
