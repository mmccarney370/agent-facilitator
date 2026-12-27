"""Starting, stopping and going on with a build, with a scripted agent and a scripted judge."""

import asyncio
import json
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import pytest
from test_coordinator import quickly
from test_session import Scripted
from test_whole_run import FIRST, ONE, SECOND, TWO

from facilitator import cli
from facilitator.agents.base import AgentEvent
from facilitator.agents.sandboxed import CodeWouldLeave
from facilitator.core import build as b
from facilitator.core import setup
from facilitator.core.control import Halted
from facilitator.core.coordinator import Ended
from facilitator.core.plan import WhichStep
from facilitator.verify.stop import Evidence, Judged, OlderTests

PLAN: dict[str, Any] = {
    "tests": None,
    "steps": [
        {"goal": "Add one.", "requirements": [{"text": "one() gives 1", "example": FIRST}]},
        {"goal": "Add two.", "requirements": [{"text": "two() gives 2", "example": SECOND}]},
    ],
}


class Says:
    """In place of the judge."""

    def __init__(self, state: Any = "unproven") -> None:
        self.state = state

    async def __call__(self, *_: Any) -> Judged:
        return Judged(self.state, ("not shown",), False)

    async def again(self, *_: Any) -> Evidence:
        return Evidence()

    async def suite_passes(self, files: Path) -> bool:
        return True


class Worker(Scripted):
    """Does the step it was asked for. It hangs in the middle of `hangs_on`."""

    def __init__(self, work: Path, hangs_on: str = "") -> None:
        super().__init__(work, [])
        self.hangs_on = hangs_on

    async def prompt(self, session: str, text: str) -> AsyncGenerator[AgentEvent]:
        two = text.rfind("Add two.") > text.rfind("Add one.")
        if self.hangs_on and self.hangs_on == ("two" if two else "one"):
            (self.work / "a.py").write_text("half of it")
            self.prompts.append((self.started, text))
            await asyncio.sleep(60)
        self.turns = [{"a.py": ONE + TWO if two else ONE}]
        async for event in super().prompt(session, text):
            yield event


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(b, "run_requirement_checks", quickly)
    folder = tmp_path / "game"
    folder.mkdir()
    (folder / "a.py").write_text("")
    return folder


def planned(project: Path, plan: Any = PLAN, *, sign: bool = True) -> b.Build:
    build = cli._build(str(project))
    build.take_plan(json.dumps(plan))
    for name, text in build.unsigned() if sign else []:
        build.sign(name, text)
    return build


async def go(
    build: b.Build, project: Path, worker: Worker | None = None, state: str = "unproven"
) -> tuple[Ended | Halted, Worker]:
    worker = worker or Worker(build.work)
    judge: Any = Says(state)
    ended = await build.run(
        project, worker.open, lambda suite: judge, lambda call: "allow", every=0.02
    )
    return ended, worker


def how(build: b.Build) -> list[str]:
    return [one[2] for one in build.status().steps]


@pytest.mark.parametrize("state", ["unproven", "not_done"])
async def test_a_build_runs_to_the_end_whatever_the_verdicts(project: Path, state: str) -> None:
    build = planned(project)
    assert how(build) == ["not built", "not built"]
    ended, _ = await go(build, project, state=state)
    assert isinstance(ended, Ended) and ended.outcome == "steps_done"
    hidden = "built, waiting for you to judge it. The verifier's verdict is hidden until then"
    assert how(build) == [hidden] * 2
    assert state.replace("_", " ") not in str(build.status())
    for id in build.to_judge():
        build.judge(id, "right")
    said = f"built, you said: right. The verifier says: {state.replace('_', ' ')}"
    assert how(build) == [said] * 2
    assert (build.work / "a.py").read_text() == ONE + TWO
    assert (project / "a.py").read_text() == ""  # The project's own folder is only read.
    assert not build.running() and build.status().last == "every step is built"
    _, worker = await go(build, project)
    assert worker.started == 0  # There is nothing left to do.


async def test_status_says_how_many_older_tests_protect_a_step(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    older = OlderTests(state="passed", names=("t.py::a", "t.py::b"), unseen=("t.py::c",))

    async def judged(self: Says, *_: Any) -> Judged:
        return Judged("unproven", (), False, evidence=Evidence(older=older))

    monkeypatch.setattr(Says, "__call__", judged)
    build = planned(project)
    await go(build, project)
    assert "Older tests" not in how(build)[0]  # Hidden with the verdict that it belongs to.
    build.judge("S1", "unsure")
    assert "Older tests: 2 protect this step. 1 passed with your own command" in how(build)[0]
    assert "t.py::c" in how(build)[0]


async def test_it_goes_on_with_the_step_that_was_cut_off(project: Path) -> None:
    build = planned(project)
    worker = Worker(build.work, "two")

    async def press() -> None:
        while not build.work.exists() or (build.work / "a.py").read_text() != "half of it":
            await asyncio.sleep(0.02)
        assert build.running()
        assert await asyncio.to_thread(cli.main, ["stop", str(project), "--now"]) == 0

    presser = asyncio.create_task(press())
    ended, _ = await go(build, project, worker)
    await presser
    assert isinstance(ended, Halted) and ended.by == "owner"
    assert how(build)[1] == "not built" and build.to_judge() == ["S1"]
    assert build.judge("S1", "wrong").state == "unproven"
    seen = []

    class Looks(Worker):
        async def prompt(self, session: str, text: str) -> AsyncGenerator[AgentEvent]:
            seen.append((self.work / "a.py").read_text())
            async for event in super().prompt(session, text):
                yield event

    ended, worker = await go(cli._build(str(project)), project, Looks(build.work))
    assert isinstance(ended, Ended) and ended.outcome == "steps_done"
    assert seen == [ONE]  # Only the second step, from the last commit and not from half of it.


async def test_nothing_starts_without_the_owner(project: Path) -> None:
    build = planned(project, sign=False)
    with pytest.raises(ValueError, match="not approved yet: charter, S1, S2, the plan as a whole"):
        await go(build, project)
    assert not build.work.exists()
    planned(project)
    changed = json.loads(json.dumps(PLAN))
    changed["steps"][1]["requirements"][0]["text"] = "two() gives 22"
    with pytest.raises(WhichStep):  # Only the owner knows whether this is still the second step.
        build.take_plan(json.dumps(changed))
    assert not build.unsigned()  # The old plan is still the one.
    build.take_plan(json.dumps(changed), {2: "S2"})
    assert [name for name, _ in build.unsigned()] == ["S2"]
    assert "waiting for you" in how(build)[1]


def test_the_owner_is_asked_about_each_text_and_no_means_no(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    build = planned(project, sign=False)
    asked: list[str] = []

    def answer(question: str) -> str:
        asked.append(question)
        return "yes" if len(asked) < 3 else ""

    assert not cli.approve(build, answer)
    assert len(asked) == 3 and [name for name, _ in build.unsigned()] == ["S2", "plan"]
    assert "a.two() == 2" in capsys.readouterr().out
    assert cli.approve(build, lambda _: "yes") and not build.unsigned()


@pytest.mark.parametrize(
    "wrong",
    [
        {"steps": PLAN["steps"]},  # It does not say whether there are tests.
        PLAN | {"steps": []},
        PLAN | {"minutes": {"day": 0}},
        PLAN | {"shadow": False},
    ],
)
def test_a_plan_that_is_not_valid_is_refused_and_the_old_one_stays(
    project: Path, wrong: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    build = planned(project)
    bad = project.parent / "plan.json"
    bad.write_text(json.dumps(wrong))
    assert cli.main(["start", str(project), "--plan", str(bad)]) == 1
    assert "cannot be used" in capsys.readouterr().err
    assert len(build.plan().steps) == 2


async def test_a_used_up_day_stops_it_and_status_says_so(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    build = planned(project, PLAN | {"minutes": {"day": 0.3 / 60}})
    ended, _ = await go(build, project, Worker(build.work, "one"))
    assert isinstance(ended, Halted) and ended.by == "budget"
    cli.main(["status", str(project)])
    said = capsys.readouterr().out
    assert "Not running" in said and "that the agent may work in one day are used up" in said


def test_a_model_elsewhere_is_refused() -> None:
    cloud = setup.Model("big", "Anthropic (cloud)", cloud=True)
    for key in ("big", "gone"):
        with pytest.raises(ValueError, match="this machine"):
            cli._local(key, [cloud])
    with pytest.raises(ValueError, match="No model is chosen for this build"):
        cli._local("", [cloud])
    lan = setup.Model("big", "Ollama at box.lan:1", address="box.lan:1", api="ollama")
    with pytest.raises(ValueError, match="only that is allowed"):
        cli._local("big", [lan])


ROLES = ("check_writer", "reviewer", "proofreader")


def chosen(agent: str = "here:9b", **roles: str) -> dict[str, Any]:
    picked = {role: {"model": roles.get(role, "here:9b"), "where": ""} for role in ROLES}
    return {"agent": {"program": "claude", "model": agent}, "roles": picked}


@pytest.mark.parametrize("role", ["agent", *ROLES])
async def test_no_role_may_use_a_cloud_model_behind_a_local_address(
    role: str, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = {"address": "127.0.0.1:1", "api": "ollama"}
    here = setup.Model("here:9b", "", **at)  # type: ignore[arg-type]
    far = setup.Model("far:cloud", "", cloud=True, **at)  # type: ignore[arg-type]
    monkeypatch.setattr(setup, "load", lambda _: chosen(**{role: "far:cloud"}))
    found = setup.Found((), (here, far), setup.Hardware((), 0, 0))
    monkeypatch.setattr(setup, "find", lambda **_: found)
    with pytest.raises(ValueError, match=r"far:cloud"):
        await cli._start(planned(project), project)


async def test_the_check_writer_is_looked_at_again_before_each_question(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    here = setup.Model("here:9b", "", address="127.0.0.1:1", api="ollama")
    found = setup.Found((), (here,), setup.Hardware((), 0, 0))
    monkeypatch.setattr(setup, "load", lambda _: chosen())
    monkeypatch.setattr(setup, "find", lambda **_: found)
    said, asked = ["", "it runs elsewhere"], []

    async def check(url: str, model: str, digest: str) -> str:
        return said.pop(0)

    def writer(*_: Any, **__: Any) -> Any:
        async def ask(*args: Any) -> dict[str, Any]:
            asked.append(args)
            return {}

        return ask

    async def run(_: Any, __: Any, ___: Any, judge: Any, *____: Any, **_____: Any) -> Any:
        await judge(None)._ask("one", {}, 1)
        await judge(None)._ask("two", {}, 1)

    monkeypatch.setattr(cli, "still", check)
    monkeypatch.setattr(cli, "ollama", writer)
    monkeypatch.setattr(b.Build, "run", run)
    with pytest.raises(CodeWouldLeave, match="here:9b is not used"):
        await cli._start(planned(project), project)
    assert asked == [("one", {}, 1)]


def test_the_commands_say_what_is_missing(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["status", str(project)]) == 1
    assert "no plan yet" in capsys.readouterr().err
    assert cli.main(["stop", str(project)]) == 0
    assert "Nothing is running" in capsys.readouterr().out


MADE_UP = {
    "notes/key.txt": ("sk-ant-usr-" + "aB3" * 20, "Anthropic key"),
    "b.py": ("k = 'sk-proj-" + "aB3" * 20 + "'", "API key"),
    ".env": ("A=1", "secret by name"),
    "settings.ini": ("DB_PASSWORD=" + "aB3" * 8, "unquoted secret"),
    "id_rsa": ("x", "secret by name"),
}


@pytest.mark.parametrize("name", MADE_UP)
def test_a_project_with_a_secret_is_not_copied(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    text, kind = MADE_UP[name]
    build = planned(project)
    (project / name).parent.mkdir(exist_ok=True)
    (project / name).write_text(text)
    # Git ignores it, but the copy would not.
    (project / ".gitignore").write_text(name)

    def never(*_: Any) -> str:
        raise AssertionError("a question was asked")

    monkeypatch.setattr("builtins.input", never)
    capsys.readouterr()
    assert cli.main(["start", str(project)]) == 1
    said = capsys.readouterr()
    assert f"{name}: {kind}" in said.err and (len(text) < 5 or text not in said.out + said.err)
    assert "aB3aB3" not in said.out + said.err
    assert not build.begun() and not build.work.exists()


async def test_it_is_looked_at_again_when_it_is_copied(project: Path) -> None:
    """The file can come while the owner answers the questions."""
    build = planned(project)
    build.no_secrets(project)
    (project / "key.txt").write_text(MADE_UP["notes/key.txt"][0])
    with pytest.raises(ValueError, match=r"key\.txt: Anthropic key"):
        await go(build, project)
    assert not build.begun() and not build.work.exists()


def test_only_what_would_be_copied_is_looked_at(project: Path, tmp_path: Path) -> None:
    build, secret = planned(project), MADE_UP["notes/key.txt"][0]
    (tmp_path / "outside").write_text(secret)
    (project / "link").symlink_to(tmp_path / "outside")  # Only the link itself is copied.
    (project / ".venv").mkdir()
    (project / ".venv" / "a").write_text(secret)
    build.no_secrets(project)
    (project / "wide.txt").write_bytes(secret.encode("utf-16"))
    with pytest.raises(ValueError, match=r"wide\.txt: Anthropic key"):
        build.no_secrets(project)


def test_what_stops_a_build_is_said_before_the_first_question(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The owner once approved a charter and four steps for a build that could not start."""

    def never(_prompt: str) -> str:
        raise AssertionError("a question was asked for a build that cannot start")

    monkeypatch.setattr("builtins.input", never)
    planned(project, sign=False)
    assert cli.main(["start", str(project)]) == 1
    assert "run `facilitator setup` for this project first" in capsys.readouterr().err
    local = setup.Model("small", "Ollama", address="127.0.0.1:11434", api="ollama")
    monkeypatch.setattr(setup, "find", lambda **kw: setup.Found((), (local,), None))  # type: ignore[arg-type]
    monkeypatch.setattr(setup, "machine", lambda: "here")
    roles = {"check_writer": setup.choice(local, "check_writer", [], "here")}
    for program, model, said in (
        ("claude", "", "No model is chosen for this build. For a local one, run"),
        ("claude", "", "For a paid one, add --paid MODEL --limit DOLLARS."),
        ("claude", "gone", "the model gone is not on this machine"),
        ("goose", "small", "goose cannot be run in the container yet"),
    ):  # fmt: skip
        setup.save(setup.Setup(program, model, "simple", roles), setup.config_path(project))
        assert cli.main(["start", str(project)]) == 1
        assert said in capsys.readouterr().err
