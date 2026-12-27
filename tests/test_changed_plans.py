"""A plan that is changed after some of it was built. See the incident SHIFTED-STEPS."""

import argparse
import json
import shutil
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any, cast

import pytest
from test_build import Says, how, planned, project
from test_session import Scripted

from facilitator import cli
from facilitator.agents.base import AgentEvent
from facilitator.core import build as b
from facilitator.core import paid, setup
from facilitator.core.coordinator import Ended
from facilitator.core.history import Choice, History
from facilitator.core.plan import EXAMPLE_ONLY, Plan, Source, WhichStep, name_steps, to_read, whole
from facilitator.core.record import Recheck
from facilitator.core.standing import Look, stands
from facilitator.core.store import Store
from facilitator.page.waiting import Waiting
from facilitator.policy.proposal import Proposal
from facilitator.verify.step import digest
from facilitator.verify.stop import Judged

__all__ = ["project"]


def step(name: str, gives: int) -> dict[str, Any]:
    return {"goal": f"Make {name}.", "requirements": [{"text": f"{name}() gives {gives}"}]}


def plan(*steps: dict[str, Any], **more: Any) -> dict[str, Any]:
    return {"tests": None, "steps": list(steps)} | more


F, G, H = step("f", 1), step("g", 2), step("h", 3)


class Builder(Scripted):
    """Writes down what it was asked to build, in a file for each step."""

    def __init__(self, work: Path) -> None:
        super().__init__(work, [])
        self.asked: list[str] = []

    async def prompt(self, session: str, text: str) -> AsyncGenerator[AgentEvent]:
        # After the last heading. What a step asked for earlier comes behind that.
        brief = text[max(text.rfind("Next step:"), text.rfind("Your step:"), 0) :]
        brief = brief[brief.index("Make ") :]
        name, rule = brief[5], brief.split("R1. ")[1].splitlines()[0]
        self.asked.append(rule)
        self.turns = [{f"{name}.py": f"# {rule}, asked {len(self.asked)}\n"}]
        async for event in super().prompt(session, text):
            yield event


async def run(build: b.Build, folder: Path) -> tuple[Ended, Builder]:
    worker, judge = Builder(build.work), cast(Any, Says())
    ended = await build.run(folder, worker.open, lambda _: judge, lambda _: "allow", every=0.02)
    assert isinstance(ended, Ended)
    return ended, worker


async def built(build: b.Build, folder: Path) -> list[str]:
    """Runs it to the end, and gives what the agent was asked to build."""
    ended, worker = await run(build, folder)
    assert ended.outcome == "steps_done", ended
    return worker.asked


async def test_a_step_that_changed_after_it_was_built_is_built_again(project: Path) -> None:
    assert await built(planned(project, plan(F, G)), project) == ["f() gives 1", "g() gives 2"]
    build = planned(project, plan(F | {"id": "S1"}, step("g", 22) | {"id": "S2"}))
    assert "not built" in how(build)[1]
    assert await built(build, project) == ["g() gives 22"]


async def test_a_new_step_in_front_is_built_and_no_other_is_built_twice(project: Path) -> None:
    await built(planned(project, plan(F, G)), project)
    build = planned(project, plan(H, F, G))
    assert await built(build, project) == ["h() gives 3"]


@pytest.mark.parametrize(
    "change",
    {
        "the last step is gone": plan(F),
        "the order": plan(G, F),
        "the files with the tests": plan(F, G, tests={"command": ["pytest"], "files": ["x.py"]}),
        "the time for the tests": plan(F, G, tests={"command": ["pytest"], "seconds": 30000}),
        "the minutes for a step": plan(F, G, minutes={"step": 18000}),
        "the minutes for a day": plan(F, G, minutes={"day": 48000}),
        "the minutes in all": plan(F, G, minutes={"whole": 240000}),
        "the minutes for our checks": plan(F, G, minutes={"checks": {"step": 18000}}),
    }.items(),
    ids=lambda one: one[0],
)
def test_each_change_of_the_plan_has_to_be_signed(
    project: Path, change: tuple[str, dict[str, Any]]
) -> None:
    before = plan(F, G)
    if change[1]["tests"]:
        before["tests"] = {"command": ["pytest"]}
    build = planned(project, before)
    assert not build.unsigned()
    build.take_plan(json.dumps(change[1]))
    assert build.unsigned(), change[0]


async def test_two_steps_with_the_same_words_are_both_judged(project: Path) -> None:
    build = planned(project, plan(F, G, F))
    await built(build, project)
    assert build.to_judge() == ["S1", "S2", "S3"]
    build.judge("S1", "right")
    assert build.to_judge() == ["S2", "S3"]
    assert how(build)[0].startswith("built, you said: right") and "hidden" in how(build)[2]


# --- Which step is which. ---


Asked = list[tuple[int, tuple[str, ...]]]


def names(new: Plan, *old: dict[str, Any], **more: Any) -> tuple[list[str], Asked]:
    before = {f"S{n}": {digest(Plan(**plan(one)).steps[0].called(f"S{n}").text())}
              for n, one in enumerate(old, 1)}  # fmt: skip
    found, unclear = name_steps(new, before, **more)
    return [one.id for one in found.steps], [(one.place, one.may_be) for one in unclear]


@pytest.mark.parametrize(
    ("old", "new", "found"),
    [
        ([], [F, G], ["S1", "S2"]),
        ([F, G], [F, G], ["S1", "S2"]),
        ([F, G], [G, F], ["S2", "S1"]),
        ([F, G], [H, F, G], ["S3", "S1", "S2"]),
        ([F, G], [F, H, G], ["S1", "S3", "S2"]),
        ([F, G, H], [F, H], ["S1", "S3"]),
        ([F, G, F], [F, G, F], ["S1", "S2", "S3"]),
        ([F, G, F], [H, F, G, F], ["S4", "S1", "S2", "S3"]),
        ([F, G, F], [G, F, F], ["S2", "S1", "S3"]),
    ],
)
def test_a_step_keeps_its_name_wherever_it_goes(old: Any, new: Any, found: list[str]) -> None:
    assert names(Plan(**plan(*new)), *old) == (found, [])


@pytest.mark.parametrize(
    ("old", "new", "asked"),
    [
        ([F, G], [F, step("g", 22)], [(2, ("S2",))]),  # Not even if it is in the same place.
        ([F, G], [H, G], [(1, ("S1",))]),
        ([F, F, G], [F, G], [(1, ("S1", "S2"))]),  # One of two that were alike is gone.
        ([F, G], [F, F, G], [(1, ("S1",)), (2, ("S1",))]),  # Which one is the old one?
        ([F, G], [step("f", 11), step("g", 22)], [(1, ("S1", "S2")), (2, ("S1", "S2"))]),
    ],
)
def test_what_is_not_certain_is_asked_and_never_guessed(old: Any, new: Any, asked: Any) -> None:
    assert names(Plan(**plan(*new)), *old)[1] == asked


def test_what_the_owner_says_counts_and_no_name_is_used_twice() -> None:
    new = Plan(**plan(H, step("g", 22), F))
    assert names(new, F, G, said={2: "S2"}) == (["S3", "S2", "S1"], [])
    assert names(new, F, G, said={1: "new", 2: "new"}) == (["S3", "S4", "S1"], [])
    assert names(new, F, G, said={2: "S2"}, taken=["S9", "login"])[0] == ["S10", "S2", "S1"]
    for wrong in ({2: "S7"}, {1: "S2", 2: "S2"}):
        with pytest.raises(ValueError, match=r"there was no step|another step"):
            names(new, F, G, said=wrong)
    # A step that was left out long ago is only thought of again if it comes back word for word.
    gone = {"S5": {digest(Plan(**plan(H)).steps[0].called("S5").text())}}
    assert names(Plan(**plan(F, H)), F, gone=gone)[1] == [(2, ("S5",))]
    assert names(Plan(**plan(F, step("h", 4))), F, gone=gone) == (["S1", "S6"], [])


def test_names_that_the_owner_wrote_stay_and_must_not_repeat() -> None:
    mine = plan(F | {"id": "first"}, G)
    assert [one.id for one in name_steps(Plan(**mine), {})[0].steps] == ["first", "S1"]
    for bad in ("first", "plan", "charter", "new", "?1", "a b", "S1\nS2"):
        with pytest.raises(ValueError):
            Plan(**plan(F | {"id": "first"}, G | {"id": bad}))


def test_the_owner_is_asked_one_after_the_other_and_enter_decides_nothing(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    build = planned(project, plan(F, G))
    new, said = json.dumps(plan(H, step("g", 22), F)), ["S7", "s2", "new", "S2"]
    assert not cli.which(build, new, lambda _: "")
    assert len(build.plan().steps) == 2 and not build.unsigned()
    capsys.readouterr()
    assert cli.which(build, new, lambda _: said.pop(0)) and not said
    text = capsys.readouterr().out
    assert "S2: Make g." in text and "S1" not in text  # S1 is certain, so it is no choice.
    assert [*build.plan().named()] == ["S3", "S2", "S1"]
    assert [name for name, _ in build.unsigned()] == ["S3", "S2", "plan"]


# --- What is signed, and what is shown of it. ---


def signs(build: b.Build) -> dict[str, str]:
    """Signs what waits, and gives what was shown."""
    seen = {}
    for name, text in build.unsigned():
        heading, lines = build.to_sign(name, text)
        seen[name] = "\n".join([heading, *lines])
        build.sign(name, text)
    return seen


def test_only_the_difference_is_shown_and_signed(project: Path) -> None:
    build = planned(project, plan(F, G), sign=False)
    first = signs(build)
    assert [*first] == ["charter", "S1", "S2", "plan"]
    for part in ("Step S1: Make f.", "tests: none", "180 minutes", "480", "2400", "Money: none"):
        assert part in first["plan"]
    build.take_plan(json.dumps(plan(F, step("g", 22), minutes={"day": 48000})), {2: "S2"})
    seen = signs(build)
    assert [*seen] == ["S2", "plan"]
    assert seen["S2"].splitlines()[1:] == [
        "- It has to hold: g() gives 2", "+ It has to hold: g() gives 22",
    ]  # fmt: skip
    assert seen["plan"].splitlines()[1:] == [
        "- Longest time of the agent for one day: 480 minutes",
        "+ Longest time of the agent for one day: 48000 minutes",
    ]  # fmt: skip
    assert not build.unsigned()


def test_everything_that_can_be_different_is_seen_by_the_owner() -> None:
    """Otherwise they would say yes to something that the page doesn't show."""
    tests = {"command": ["pytest", "-q"], "files": ["a.py", "b.py"], "seconds": 60}
    money = {"model": "claude-x", "dollars": 5.0}
    idea = {"name": "costs", "charter": "0" * 64}
    source = Source(line=3, says=('Your sentence 1: "f"',))
    named = Plan(**plan(F, G, tests=tests, idea=idea)).with_names(["S1", "S2"])
    first = named.steps[0].requirements[0].model_copy(update={"source": source})
    steps = (named.steps[0].model_copy(update={"requirements": (first,)}), named.steps[1])
    text = whole(named.model_copy(update={"steps": steps}), ["S3"], money)
    places = [("order", 0), ("order", 1), ("left out", 0), ("tests", "command", 1),
              ("tests", "files", 1), ("tests", "seconds"), ("minutes", "step"),
              ("minutes", "day"), ("minutes", "whole"), ("minutes", "checks", "step"),
              ("minutes", "checks", "day"), ("minutes", "checks", "whole"), ("money", "model"),
              ("money", "dollars"), ("idea", "name"), ("idea", "charter"),
              ("idea", "from", "S1", 0, "line"), ("idea", "from", "S1", 0, "says", 0),
    ]  # fmt: skip
    kept = json.loads(text)
    assert {one[0] for one in places} == set(kept)  # A new part needs a line here.
    assert kept["idea"].pop("scripted") is False  # A line of its own says so, see below.
    for one in ("tests", "minutes", "money", "idea"):
        assert {two[1] for two in places if two[0] == one} == set(kept[one])
    for *way, last in places:
        changed = json.loads(text)
        at = changed
        for key in way:
            at = at[key]
        at[last] = "x" + at[last] if isinstance(at[last], str) else at[last] + 0.25
        lines = to_read("plan", json.dumps(changed), text, {})
        assert sum(one.startswith("+ ") for one in lines) == 1, (way, last)
        assert any(one.startswith("- ") for one in lines), (way, last)
    example = json.loads(text)
    example["idea"]["scripted"] = True
    assert to_read("plan", json.dumps(example), text, {}) == [f"+ {EXAMPLE_ONLY}"]
    called = Plan(**plan(F)).steps[0].called("S1").text()
    for part, value in {"goal": "x", "approved": ["area"], "requirements": [
        {"id": "R1", "text": "f() gives 1", "unchanged": True, "example": ""},
    ]}.items():  # fmt: skip
        assert to_read("S1", json.dumps(json.loads(called) | {part: value}), called, {}), part


def test_nothing_is_signed_that_has_changed_since_it_was_read(project: Path) -> None:
    build = planned(project, plan(F, G), sign=False)
    old = dict(build.unsigned())
    build.take_plan(json.dumps(plan(F, G, minutes={"day": 48000})))
    with pytest.raises(ValueError, match="the plan as a whole has changed since you read it"):
        build.sign("plan", old["plan"])
    assert "plan" in dict(build.unsigned())


def test_a_sum_of_money_is_part_of_what_is_signed(project: Path) -> None:
    build = planned(project, plan(F))
    paid.allow(build.folder, paid.Paid(model="claude-x", dollars=5))
    ((name, text),) = build.unsigned()
    assert name == "plan" and build.to_sign(name, text)[1] == [
        "- Money: none. Only models on this computer.", "+ Money: up to $5.00 for claude-x",
    ]  # fmt: skip


# --- What was built before the change. ---


def record_is_whole(build: b.Build) -> None:
    """No entry of the history says that the record and its sources contradict each other."""
    for entry in build.store.history.read():
        if isinstance(entry.body, Choice) and "record" in entry.body.state:
            assert entry.body.reasons == ()


async def test_later_steps_are_marked_and_looked_at_again(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    build = planned(project, plan(F, G, H))
    await built(build, project)
    for id in build.to_judge():
        build.judge(id, "right")
    build = cli._build(str(project))
    build.take_plan(json.dumps(plan(F, step("g", 22), H)), {2: "S2"})
    signs(build)
    now = how(build)
    assert now[0].startswith("built, you said: right")
    assert now[1].startswith("not built as it says now. An earlier version of it is built")
    assert (
        now[2]
        == "built, check again: changed before it since then: S2. You said before that: right"
    )
    said = build.status().summary.told()
    assert said[:3] == [
        "Built: 2 of 3 steps",
        "To check again: 1, because a step before changed after it was built",
        "Judged by you: 1",  # What they said about S3 was about other files than there will be.
    ]
    assert build.to_judge() == []
    looked = []

    async def look(self: Any, step: Any, *rest: Any) -> Any:
        looked.append(step.id)
        return Recheck(step=step.id, text=digest(step.text()), ran=())

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Store, "look_again", look)
        assert await built(build, project) == ["g() gives 22"]
        assert looked == ["S3"] and build.to_judge() == ["S2", "S3"]
        assert await built(build, project) == [] and looked == ["S3"]  # Once is enough.
    shown = {one.title: one.texts[0] for one in Waiting(setup.home()).items()}
    assert "You said before that: right" in shown["Is step S3 right? Make h."].says
    assert shown["Is step S2 right? Make g."].head == "It has to hold"
    capsys.readouterr()
    cli.judge(argparse.Namespace(project=str(project)), lambda _: "wrong")
    text = capsys.readouterr().out
    assert "S2 comes before this step" in text and "You said before that: right" in text
    assert build.to_judge() == [] and "you said: wrong" in how(build)[2]
    record_is_whole(build)


async def test_what_will_be_looked_at_again_is_not_judged_before(project: Path) -> None:
    build = planned(project, plan(F, G, H))
    await built(build, project)
    build.take_plan(json.dumps(plan(F, step("g", 22), H)), {2: "S2"})
    assert build.to_judge() == ["S1"]


async def test_a_look_at_another_version_shows_nothing(project: Path) -> None:
    build = planned(project, plan(F, G))
    await built(build, project)
    steps, rows = build.plan().named(), build._rows()
    steps = {"S2": steps["S2"], "S1": steps["S1"]}
    last, now = rows[-1].commit.name, digest(steps["S1"].text())
    assert stands(steps, rows).again == {"S1": ("S2",)}
    assert stands(steps, rows, [Look("S1", now, last)]).again == {}
    assert stands(steps, rows, [Look("S1", "another", last)]).again == {"S1": ("S2",)}
    assert stands(steps, rows, [Look("S1", now, rows[0].commit.name)]).again == {"S1": ("S2",)}
    state = {"id": "S1", "text": "another", "commit": last, "again": ["S2"], "brief": "",
             "verdict": {"state": "done"}}  # fmt: skip
    before = build.verdicts()["S1"]
    build.store.history.add(Choice(state=state, options=("a",), chose="a", by="rules"))
    assert build.verdicts()["S1"] == before


async def test_the_agent_is_told_what_the_step_asked_for_before(project: Path) -> None:
    build = planned(project, plan(F, G))
    await built(build, project)
    build.take_plan(json.dumps(plan(step("f", 11), G)), {1: "S1"})
    signs(build)
    _, worker = await run(build, project)
    ((_, text),) = worker.prompts
    assert "R1. f() gives 11" in text and "The owner" not in text.split("R1.")[0]
    assert "It asked for this then:\nMake f.\n- f() gives 1" in text


async def test_a_step_that_goes_back_to_its_old_words_is_built_once_more(project: Path) -> None:
    build = planned(project, plan(F, G))
    await built(build, project)
    for gives in (22, 2):
        build.take_plan(json.dumps(plan(F, step("g", gives))), {2: "S2"})
        signs(build)
        assert await built(build, project) == [f"g() gives {gives}"]
    record_is_whole(build)


async def test_a_step_that_was_taken_out_is_named_and_its_name_never_comes_back(
    project: Path,
) -> None:
    build = planned(project, plan(F, G))
    await built(build, project)
    build.take_plan(json.dumps(plan(F)))
    text = signs(build)["plan"]
    assert "- Step S2: Make g." in text and "+ No longer in the plan: S2" in text
    assert "Built before, and no longer in the plan: S2. What was built stays" in text
    assert await built(build, project) == []
    build.take_plan(json.dumps(plan(F, H)))
    signs(build)
    assert [*build.plan().named()] == ["S1", "S3"]
    assert await built(build, project) == ["h() gives 3"]
    record_is_whole(build)
    with pytest.raises(WhichStep) as error:  # Is this the old one again? Its code is still there.
        build.take_plan(json.dumps(plan(F, H, G)))
    assert error.value.unclear[0].may_be == ("S2",)


async def test_a_question_about_an_older_version_is_no_question_any_more(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ask = Proposal(about="older test", step="S1", name="t.py::a", old="1", new="2")

    async def asks(self: Says, *_: Any) -> Judged:
        return Judged("not_done", (), False, asks=(ask,))

    build = planned(project, plan(F, G))
    with monkeypatch.context() as patch:
        patch.setattr(Says, "__call__", asks)
        ended, _ = await run(build, project)
    assert ended.outcome == "needs_owner"
    assert build.questions() == [ask] and (build.work / "f.py").exists()
    build.take_plan(json.dumps(plan(H, G)), {1: "new"})
    signs(build)
    assert build.questions() == []
    assert await built(build, project) == ["h() gives 3", "g() gives 2"]
    assert not (build.work / "f.py").exists()  # Nobody accepted that, and nothing asks for it.


# --- Builds from before the names were kept. ---


async def built_before(project: Path, patch: pytest.MonkeyPatch, *steps: dict[str, Any]) -> b.Build:
    """A finished build with the files as the tool wrote them until 26 December 2026."""
    add, unsigned = History.add, b.Build.unsigned

    def older(self: History, body: Any) -> int:
        if isinstance(body, Choice) and "told" in body.state:
            state = {key: one for key, one in body.state.items() if key not in ("id", "text")}
            body = body.model_copy(update={"state": state})
        number: int = add(self, body)
        return number

    with patch.context() as then:
        then.setattr(History, "add", older)
        then.setattr(b.Build, "unsigned", lambda self: [
            one for one in unsigned(self) if one[0] != "plan"
        ])  # fmt: skip
        build = planned(project, plan(*steps))
        await built(build, project)
    kept = json.loads(build.kept_text())
    for one in kept["steps"]:
        del one["id"]
    (build.folder / "plan.json").write_text(json.dumps(kept))
    shutil.rmtree(build.folder / "store/signed")
    return cli._build(str(project))


async def test_an_older_build_is_read_as_it_was_and_only_the_rest_is_signed(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = await built_before(project, monkeypatch, F, G, F)
    assert build.to_judge() == ["S1", "S2", "S3"] and not build.unclear()
    build.judge("S3", "right")
    assert [name for name, _ in build.unsigned()] == ["plan"]
    assert build.to_sign(*build.unsigned()[0])[0] == "the plan as a whole"


async def test_an_older_build_whose_steps_had_moved_asks_which_is_which(
    project: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """As the old code left it: a changed plan was signed, and nothing was built for it."""
    build = await built_before(project, monkeypatch, F, G)
    kept = json.loads(build.kept_text())
    kept["steps"] = [H, F, step("g", 22)]
    (build.folder / "plan.json").write_text(json.dumps(kept))
    build = cli._build(str(project))
    asked = [(one.place, one.may_be) for one in build.unclear()]
    assert asked == [(1, ("S2",)), (3, ("S2",))]  # The middle one is S1, to the last letter.
    assert [*build.plan().named()] == ["?1", "S1", "?3"]
    assert "Only you can say which" in how(build)[0] and how(build)[1].startswith("built")
    assert cli.main(["status", str(project)]) == 0 and "?3" in capsys.readouterr().out
    with pytest.raises(WhichStep):
        await build.run(project, None, None, None)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="nobody has said yet"):
        build.sign(*next(one for one in build.unsigned() if one[0] == "?1"))
    said = ["new", "S2"]
    assert cli.which(build, build.kept_text(), lambda _: said.pop(0))
    assert [*build.plan().named()] == ["S3", "S1", "S2"] and not build.unclear()
    signs(build)
    assert await built(build, project) == ["h() gives 3", "g() gives 22"]
    record_is_whole(build)
