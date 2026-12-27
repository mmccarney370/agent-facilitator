"""From a signed idea to a build, with nothing typed twice. Model, agent and judge are scripted."""

import argparse
import json
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any, cast

import pytest
from test_build import PLAN, Says, planned, project
from test_planner_charter import CODED, EXAMPLES, KEEP, SEVEN, SHARED, owner
from test_planner_steps import cut, step
from test_planner_steps import signed as charter_of
from test_session import Scripted

from facilitator import cli
from facilitator.agents.base import AgentEvent
from facilitator.core import build as b
from facilitator.core import setup
from facilitator.core.coordinator import Ended
from facilitator.core.plan import EXAMPLE_ONLY, WHOLE
from facilitator.page.waiting import Waiting
from facilitator.planner import charter, command, desk, handover, steps
from facilitator.planner.charter import Charter
from facilitator.planner.lines import Limit
from facilitator.planner.steps import Steps

__all__ = ["project"]

NAME = "scripted-shared-costs"


@pytest.fixture
def home(project: Path) -> Path:
    (project / "a.py").unlink()  # An idea begins with an empty folder.
    return setup.home()


def idea(home: Path, *typed: str) -> int:
    return command.run(EXAMPLES / "shared-costs.json", home, owner(*typed))


def all_signed(home: Path) -> None:
    """The owner answers, and signs the charter and then each step."""
    assert idea(home, *SHARED, *KEEP, "sign", "answer 6", "a", "sign", *SEVEN, *CODED) == 0


class Agent(Scripted):
    """Adds one file for each step, and remembers what it was told."""

    async def prompt(self, session: str, text: str) -> AsyncGenerator[AgentEvent]:
        self.turns = [{f"part{len(self.prompts)}.py": f"part = {len(self.prompts)}\n"}]
        async for event in super().prompt(session, text):
            yield event


@pytest.fixture
def agent(project: Path, monkeypatch: pytest.MonkeyPatch) -> Agent:
    """`facilitator start` with a scripted agent, and an owner who types yes to all they read."""
    agent = Agent(cli._build(str(project)).work, [])

    async def begin(build: b.Build, folder: Path, **_: Any) -> int:
        judge = cast(Any, Says())
        ended = await build.run(folder, agent.open, lambda _: judge, lambda _: "allow", every=0.02)
        assert isinstance(ended, Ended) and ended.outcome == "steps_done", ended
        return 0

    def yes(prompt: str) -> str:
        print(prompt)
        return "yes"

    monkeypatch.setattr(cli, "chosen", lambda *_, **__: None)
    monkeypatch.setattr(cli, "_start", begin)
    monkeypatch.setattr(cli, "typed", yes)
    return agent


def start(project: Path, name: str = NAME) -> int:
    return cli.main(["start", str(project), "--idea", name])


def test_a_signed_idea_is_built_and_nothing_is_typed_or_signed_twice(
    home: Path, project: Path, agent: Agent, capsys: pytest.CaptureFixture[str]
) -> None:
    all_signed(home)
    assert f"facilitator start FOLDER --idea {NAME}" in capsys.readouterr().out
    assert start(project) == 0
    out = capsys.readouterr().out
    assert "You signed steps S1, S2, S3, S4, S5, S6, S7 with your idea" in out
    asked = [line for line in out.splitlines() if line.startswith("Do you approve")]
    assert asked == [
        "Do you approve charter? Type yes: ",
        "Do you approve the plan as a whole? Type yes: ",
    ]
    assert EXAMPLE_ONLY in out and "Money: none." in out
    told = [text for _, text in agent.prompts]
    assert len(told) == 7 and "For each cost you can name who is left out." in told[2]
    assert "The owner tries it like this: Start the trip Rome" in told[0]
    assert "needs nothing but Python itself" in told[0]
    assert not cli._build(str(project)).unsigned()


def test_every_line_is_in_the_build_once_with_the_words_that_it_rests_on(
    home: Path, project: Path
) -> None:
    all_signed(home)
    made, *_ = handover.signed(home, NAME)
    plan = handover.take(cli._build(str(project)), project, home, NAME)
    sources = [one.source for step in plan.steps for one in step.requirements if one.source]
    assert sorted(one.line for one in sources) == [one.number for one in made.lines]
    mine = {one.words for one in made.said}
    for one in sources:
        assert one.says  # Also for a line that only follows from others.
        assert all(any(f'"{words}"' in said for words in mine) for said in one.says)
    texts = {one.text: one.source for step in plan.steps for one in step.requirements}
    (left_out,) = (one for text, one in texts.items() if "name who is left out" in text)
    assert left_out and any(said.startswith("Your sentence ") for said in left_out.says)


def test_the_owner_judges_a_step_beside_their_own_words(
    home: Path, project: Path, agent: Agent, capsys: pytest.CaptureFixture[str]
) -> None:
    small(home)
    assert start(project, "small") == 0
    item = Waiting(home).items()[0]
    assert item.title == "Is step S1 right? Lines (1, 2)"
    assert "You type 1." in item.texts[0].says
    (mine,) = (one for one in item.texts if one.head == "It rests on this")
    assert mine.says == 'Your sentence 1: "I want a list of my books."'
    capsys.readouterr()
    cli.judge(argparse.Namespace(project=str(project)), lambda _: "")
    out = capsys.readouterr().out
    assert "--- S1: Lines (1, 2) ---" in out and "They then see: It shows 1." in out
    assert '\n      Your sentence 1: "I want a list of my books."' in out


# --- Small ideas, put down as the planner does it. ---

TEXTS = ("It does one.", "It does two.", "It does three.")


def put(home: Path, made: Charter, plan: Steps, name: str = "small") -> None:
    path = home / "ideas" / f"{name}.json"
    charter.save(path, made)
    for one in plan.steps:
        plan = steps.sign(plan, one.number, made)
    steps.save(desk.steps_path(path), plan, made)


def small(home: Path, *rows: Any, texts: tuple[str, ...] = TEXTS) -> tuple[Charter, Steps]:
    made = charter_of(*texts)
    plan, _ = cut(made, *(rows or (step(1, 2), step(3))))
    put(home, made, plan)
    return made, plan


def again(made: Charter) -> Charter:
    """Signed as it is now."""
    return made.model_copy(update={"signature": made.digest()})


HOLDS = Limit(within="Up to 9.", beyond="It says so.", test="Try 10.")


@pytest.mark.parametrize(
    ("which", "change"),
    [
        ("step", {"title": "Another"}),
        ("step", {"does": "Another."}),
        ("step", {"do": "Another."}),
        ("step", {"see": "Another."}),
        ("line", {"text": "It does another."}),
        ("line", {"example": "Another."}),
        ("line", {"limit": HOLDS}),
        ("line", {"limit": HOLDS.model_copy(update={"test": "Try 11."})}),
    ],
)
def test_the_build_gets_each_letter_that_was_signed(which: str, change: dict[str, Any]) -> None:
    made = charter_of(*TEXTS)
    plan, _ = cut(made, step(1, 2, 3))
    (one,), (first, *rest) = plan.steps, made.lines
    if which == "step":
        new, other = one.model_copy(update=change), made
    else:
        lines = (first.model_copy(update=change), *rest)
        new, other = one, made.model_copy(update={"lines": lines})
    assert steps.digest(new, other) != steps.digest(one, made)
    before, now = handover._step(one, made), handover._step(new, other)
    assert before.called("S1").text() != now.called("S1").text()
    assert "nother" in now.called("S1").text() or "limit" in change


def test_what_was_not_signed_is_not_in_a_step() -> None:
    """Else the signature would stand for words that the owner didn't read there."""
    made = charter_of(*TEXTS)
    plan, _ = cut(made, step(1, 2, 3))
    text = handover._step(plan.steps[0], made).called("S1").text()
    moved = plan.steps[0].model_copy(update={"number": 5, "needs": ("Q1",)})
    assert handover._step(moved, made).called("S1").text() == text
    assert "books" not in text  # Whatever a line rests on is signed with the plan as a whole.


def test_a_test_of_the_step_counts_where_the_charter_has_none() -> None:
    made = charter_of(*TEXTS)
    lines = (made.lines[0].model_copy(update={"example": ""}), *made.lines[1:])
    made = again(made.model_copy(update={"lines": lines}))
    plan, _ = cut(made, step(1, 2, 3, tests=[{"line": 1, "test": "Count them."}]))
    first, second, _ = handover._step(plan.steps[0], made).requirements
    assert first.text == "It does one. The owner sees it like this: Count them."
    assert second.text == "It does two. The owner sees it like this: Try it."


def test_only_the_very_same_words_are_signed_here_too(home: Path, project: Path) -> None:
    small(home)
    build = cli._build(str(project))
    new = handover.take(build, project, home, "small")
    other = json.loads(new.model_dump_json())
    other["steps"][1]["goal"] += " And more."
    build.take_plan(json.dumps(other))
    assert handover.carry(build, new) == ["S1"]
    assert [name for name, _ in build.unsigned()] == ["charter", "S2", WHOLE]
    build.take_plan(json.dumps(PLAN), {1: "new", 2: "new"})  # Not from this idea at all.
    assert handover.carry(build, new) == []


def test_a_changed_idea_changes_its_plan_and_nothing_else(
    home: Path, project: Path, agent: Agent, capsys: pytest.CaptureFixture[str]
) -> None:
    small(home)
    assert start(project, "small") == 0
    build = cli._build(str(project))
    mine = json.loads(build.kept_text())  # The owner gave it less time, and another test command.
    mine["minutes"]["step"], mine["tests"]["seconds"] = 20, 30
    mine["charter"]["judged"].append("It never prints a name.")
    build.take_plan(json.dumps(mine))
    for name, text in build.unsigned():
        build.sign(name, text)
    small(home, step(1, 2), step(3), step(4), texts=(*TEXTS, "It does four."))
    agent.prompts.clear()
    capsys.readouterr()
    assert start(project, "small") == 0
    assert len(agent.prompts) == 1 and "It does four." in agent.prompts[0][1]
    out = capsys.readouterr().out
    assert "You signed step S3 with your idea" in out
    assert "Do you approve charter?" not in out  # What the agent may do is as it was.
    assert "+ Step S3: Lines (4,)" in out and "Step S1: Lines" not in out  # Only what is new.
    plan = build.plan()
    assert plan.tests and (plan.minutes.step, plan.tests.seconds) == (20, 30)
    assert plan.charter.judged[-1] == "It never prints a name."
    assert [step.id for step in plan.steps] == ["S1", "S2", "S3"]


def test_if_a_step_may_be_an_old_one_the_owner_is_asked_and_it_is_built_again(
    home: Path, project: Path, agent: Agent, monkeypatch: pytest.MonkeyPatch
) -> None:
    small(home)
    assert start(project, "small") == 0
    small(home, texts=(*TEXTS[:2], "It does three, and four."))
    typed = ["", "S2", "yes", "yes"]  # First they leave it for later.
    monkeypatch.setattr(cli, "typed", lambda _: typed.pop(0))
    assert start(project, "small") == 1 and len(typed) == 3
    assert (
        cli._build(str(project)).plan().steps[1].requirements[0].text.startswith("It does three.")
    )
    agent.prompts.clear()
    assert start(project, "small") == 0
    (told,) = agent.prompts
    assert "It does three, and four." in told[1]
    assert [step.id for step in cli._build(str(project)).plan().steps] == ["S1", "S2"]


def test_a_change_that_is_not_signed_yet_is_not_built(home: Path, project: Path) -> None:
    all_signed(home)
    build = cli._build(str(project))
    assert handover.take(build, project, home, NAME)
    path = home / "ideas" / f"{NAME}.json"
    draft = desk.look(desk.draft_path(path))
    draft.back()  # Only looked at, so nothing is written yet.
    desk.draft_path(path).write_text(draft.draft.model_dump_json())
    with pytest.raises(ValueError, match="have not signed all of it again"):
        handover.take(build, project, home, NAME)


def test_an_idea_never_takes_the_place_of_another_plan(home: Path, project: Path) -> None:
    small(home)
    build = planned(project)
    with pytest.raises(ValueError, match="has a plan already, from a file of yours"):
        handover.take(build, project, home, "small")
    made, plan, _ = handover.signed(home, "small")
    put(home, made, plan, "other")
    text = handover.plan("small", made, plan).model_dump_json()
    build.take_plan(text, {1: "new", 2: "new"})
    with pytest.raises(ValueError, match='has a plan already, from the idea "small"'):
        handover.take(build, project, home, "other")
    assert handover.take(build, project, home, "small").idea


@pytest.mark.parametrize(
    ("file", "fits"),
    [
        ("README.md", True), ("LICENSE", True), (".gitignore", True), (".github/x.yml", True),
        ("a.py", False), ("src/readme.md", False), ("notes.txt", False),
    ],
)  # fmt: skip
def test_an_idea_begins_only_where_no_program_is_yet(
    home: Path, project: Path, file: str, fits: bool
) -> None:
    small(home)
    (project / file).parent.mkdir(exist_ok=True)
    (project / file).write_text("x = 1\n")
    if fits:
        assert handover.take(cli._build(str(project)), project, home, "small").idea
        return
    with pytest.raises(ValueError, match=f"There are files in .* already, such as {file}"):
        handover.take(cli._build(str(project)), project, home, "small")


def test_a_project_has_one_plan(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    given = ["start", str(project), "--idea", "small", "--plan", "plan.json"]
    assert cli.main(given) == 1 and "give either --plan or --idea" in capsys.readouterr().err
    assert start(project, "none") == 1 and "There are: none." in capsys.readouterr().err


def test_the_words_behind_a_step_are_signed_too(home: Path, project: Path) -> None:
    """They stand in the plan as a whole, so a change there has to be signed again."""
    small(home)
    build = cli._build(str(project))
    build.take_plan(handover.take(build, project, home, "small").model_dump_json())
    for name, text in build.unsigned():
        build.sign(name, text)
    changed = json.loads(build.kept_text())
    changed["steps"][0]["requirements"][1]["source"]["says"] = ['Your sentence 9: "No."']
    build.take_plan(json.dumps(changed))
    ((name, text),) = build.unsigned()
    _, lines = build.to_sign(name, text)
    assert name == WHOLE and any(one.startswith("+ ") and "sentence 9" in one for one in lines)


def test_a_plan_without_an_idea_says_nothing_of_one(project: Path) -> None:
    build = planned(project, sign=False)
    text = dict(build.unsigned())[WHOLE]
    assert "idea" not in json.loads(text) and build.says("S1") == [()]


@pytest.mark.parametrize(
    ("spoil", "why"),
    [
        (lambda path: path.unlink(), 'No idea called "small" has'),
        (lambda path: desk.steps_path(path).unlink(), 'No idea called "small" has'),
        (lambda path: replace(path, "It does one", "It does ten"), "is not as you signed it"),
        (lambda path: replace(desk.steps_path(path), "You type 1", "You type 2"), "is not as you"),
        (lambda path: replace(desk.steps_path(path), '"signed": [', '"signed": ["", '), ""),
    ],
)
def test_what_is_not_signed_begins_nothing(home: Path, project: Path, spoil: Any, why: str) -> None:
    small(home)
    spoil(home / "ideas" / "small.json")
    build = cli._build(str(project))
    if not why:  # A signature that fits nothing takes nothing away either.
        assert handover.take(build, project, home, "small").idea
        return
    with pytest.raises((ValueError, OSError), match=why):
        handover.take(build, project, home, "small")


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))
