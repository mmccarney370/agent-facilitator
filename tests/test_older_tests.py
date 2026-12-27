"""When a step changes what an older test expects, the owner decides about that one test."""

import json
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from test_build import Worker, project
from test_judge import folder
from test_record import SOURCES, full

from facilitator import cli
from facilitator.core import build as b
from facilitator.core.coordinator import Ended
from facilitator.core.history import Choice
from facilitator.core.message import Lines, write
from facilitator.core.record import Result, derive
from facilitator.core.store import changed_tests
from facilitator.core.waiting import shown
from facilitator.policy.proposal import Answered, Proposal
from facilitator.testing.needs import image_exists
from facilitator.verify.judge import Judge, Said
from facilitator.verify.older import changes, put_in
from facilitator.verify.reviewer import NoAnswer
from facilitator.verify.step import Step, digest
from facilitator.verify.stop import Evidence, OlderTests
from facilitator.verify.suite import Suite

__all__ = ["project"]  # A fixture.

OLD = b"""import unittest
from shop import price, total

FREE = 50

class Prices(unittest.TestCase):
    def helper(self): return 1

    @unittest.skipIf(False, "x")
    def test_free(self):
        note = '''
no margin here
'''
        self.assertEqual(price(FREE), 0)

    def test_total(self):
        self.assertEqual(total(2, 3), 5)

def test_alone(): pass
"""


def new(*swaps: tuple[str, str]) -> bytes:
    text = OLD.decode()
    for old, now in swaps:
        assert old in text
        text = text.replace(old, now)
    return text.encode()


HIGHER = ("price(FREE), 0", "price(60), 0")
FEWER = ("total(2, 3), 5", "total(2, 3), total(2, 3)")


def names(found: list[Proposal]) -> list[str]:
    return [one.name.partition("::")[2] for one in found]


def test_each_changed_or_removed_test_is_found_and_a_new_one_is_not() -> None:
    now = new(HIGHER, ("def test_alone(): pass", "def test_new(): pass"))
    found = changes("S2", {"t.py": OLD}, {"t.py": now})
    assert names(found) == ["Prices.test_free", "test_alone"]
    assert (
        "skipIf" in found[0].old and "price(FREE)" in found[0].old and "price(60)" in found[0].new
    )
    assert found[1].new == ""
    assert len(changes("S2", {"t.py": OLD}, {})) == 3  # The file is gone, and each test with it.
    moved = b"\n\n# A note\n" + OLD
    assert changes("S2", {"t.py": OLD}, {"t.py": moved}) == []


def test_only_the_allowed_test_changes() -> None:
    now = new(HIGHER, FEWER, ("FREE = 50", "FREE = 0"), ("return 1", "return 2"))
    free, total = changes("S2", {"t.py": OLD}, {"t.py": now})
    found, fitted = put_in({"t.py": OLD, "u.py": b"x"}, [free])
    assert found == {"t.py": new(HIGHER), "u.py": b"x"} and fitted == (free.digest(),)
    assert put_in({"t.py": OLD}, [free, total])[0] == {"t.py": new(HIGHER, FEWER)}


def test_an_answer_fits_only_the_test_that_the_owner_saw() -> None:
    (free,) = changes("S2", {"t.py": OLD}, {"t.py": new(HIGHER)})
    other = {"t.py": new(("price(FREE), 0", "price(FREE), 1"))}
    assert put_in(other, [free]) == (other, ())
    assert put_in({}, [free]) == ({}, ())
    twice = {"t.py": OLD + b"\ndef test_alone(): fail\n"}  # Which of the two did they see?
    assert put_in(twice, [free]) == (twice, ())


def test_a_test_may_be_removed_even_if_it_was_alone_in_its_class() -> None:
    old = b"class A:\n    def test_a(self): assert 0\n"
    (gone,) = changes("S2", {"t.py": old}, {"t.py": b"class A: pass\n"})
    assert put_in({"t.py": old}, [gone])[0] == {"t.py": b"class A:\n    pass\n"}


SHOP = "def price(n): return 0 if n >= {} else 5\ndef total(a, b): return a + b\n"
SUITE = Suite(["python3", "-m", "unittest", "discover", "-s", "tests"])
docker = pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")


async def older(tmp_path: Path, code: str, tests: bytes, said: Said = Said()) -> Any:  # noqa: B008
    path = Path(tempfile.mkdtemp(dir=tmp_path))
    was = {"shop.py": SHOP.format(50), "tests/test_shop.py": OLD.decode()}
    before = folder(path / "before", was)
    after = folder(path / "after", {"shop.py": code, "tests/test_shop.py": tests.decode()})
    judge = Judge(None, SUITE)  # type: ignore[arg-type]
    judge.said = lambda: said
    found, kept, asks = await judge._older(Step("G", (), id="S2"), before, after)
    judge.then = before  # type: ignore[attr-defined]
    return found, kept, asks, judge, after


@pytest.mark.docker
@docker
async def test_the_owner_is_asked_only_about_tests_that_matter_and_only_if_that_helps(
    tmp_path: Path,
) -> None:
    now = new(HIGHER, FEWER)
    found, _, asks, *_ = await older(tmp_path, SHOP.format(60), now)
    # The other test was weakened too, but in its old form it still passes, so nothing is asked.
    assert (found.state, names(asks)) == ("failed", ["Prices.test_free"])
    # A change outside of a test cannot be allowed, and something else that is broken stays so.
    found, _, asks, *_ = await older(tmp_path, SHOP.format(60), new(("FREE = 50", "FREE = 60")))
    assert (found.state, asks) == ("failed", ())
    broken = SHOP.format(60).replace("a + b", "a - b")
    found, _, asks, *_ = await older(tmp_path, broken, new(HIGHER))
    assert (found.state, asks) == ("failed", ())


@pytest.mark.docker
@docker
async def test_what_the_owner_allowed_holds_at_the_stop_and_in_the_full_pass(
    tmp_path: Path,
) -> None:
    now = new(HIGHER)
    (change,) = changes("S2", {"tests/test_shop.py": OLD}, {"tests/test_shop.py": now})
    found, kept, asks, judge, after = await older(tmp_path, SHOP.format(60), now, Said([change]))
    assert (found.state, asks, found.allowed) == ("passed", (), (change.digest(),))
    assert "allowed" not in kept and found.files in kept  # The tests as they were are kept.
    # An earlier step kept the test in its old form. It takes the change once S2 is committed.
    earlier = Evidence(None, found.model_copy(update={"allowed": ()}), kept)
    for committed, state in (((), "failed"), (("S2",), "passed")):
        judge.said = lambda committed=committed: Said([change], committed)
        again = await judge._older_again(earlier, judge.then, after)
        assert again and again.state == state
    # An answer for another step says nothing about this one.
    other = change.model_copy(update={"step": "S9"})
    found, *_ = await older(tmp_path, SHOP.format(60), now, Said([other]))
    assert found.state == "failed"


def test_the_record_does_not_believe_in_an_answer_that_the_owner_never_gave() -> None:
    name, result = next((n, r) for n, r in SOURCES.results.items() if r.step == "S1")
    assert derive(SOURCES)[1] == []
    claims = result.model_copy(update={"older": OlderTests(state="passed", allowed=("f" * 16,))})
    commits = [
        replace(one, message=one.message.replace(name, claims.name())) for one in SOURCES.commits
    ]
    results = {n: r for n, r in SOURCES.results.items() if n != name} | {claims.name(): claims}
    changed = replace(SOURCES, commits=commits, results=results, passes={})
    assert any("the owner did not allow" in one for one in derive(changed)[1])
    # The same for a full pass.
    (whole,) = full().values()
    steps = [
        one.model_copy(update={"older": one.older.model_copy(update={"allowed": ("f" * 16,)})})
        for one in whole.steps
        if one.older
    ]
    whole = whole.model_copy(update={"steps": tuple(steps)})
    again = replace(SOURCES, passes={whole.name(): whole})
    (problem,) = derive(again)[1]
    assert "changed an older test that the owner did not allow" in problem
    assert derive(replace(again, allowed_tests=frozenset({"f" * 16})))[1] == []
    fine = replace(changed, allowed_tests=frozenset({"f" * 16}))
    assert not any("did not allow" in one for one in derive(fine)[1])


def test_a_refusal_and_an_answer_about_something_else_allow_no_test() -> None:
    test, other = (Proposal(about=a, step="S1", name="x") for a in ("older test", "dependency"))
    given = [Answered(proposal=test, says="refuse"), Answered(proposal=other, says="allow")]
    assert changed_tests(given) == frozenset()
    given.append(Answered(proposal=test, says="allow"))
    assert changed_tests(given) == {test.digest()}


def test_the_old_rule_comes_from_the_step_that_wrote_the_test_as_it_is(project: Path) -> None:
    build = start(project)
    build.snapshots.start(folder(build.folder / "s0", {"a.py": "", "t.py": "def test_a(): 1\n"}))
    for step, text in (("S1", "def test_a(): 2\n"), ("S2", "def test_a(): 2\n# more\n")):
        work = folder(build.folder / step, {"a.py": step, "t.py": text})
        version = digest(build.plan().named()[step].text())

        def signed(tree: str, step: str = step, version: str = version) -> str:
            made = Result(step=step, text=version, charter="", rules_kept=True, tree=tree)
            return write("x", Lines(step, build.store.keep(made), "c" * 64))

        build.snapshots.accept(work, signed)

    def origin(old: str) -> str:
        found = build.origin(Proposal(about="older test", step="S2", name="t.py::test_a", old=old))
        return f"{found.id} {found.requirements[0].text}" if found else ""

    assert origin("def test_a(): 2\n") == "S1 free from 50"
    assert origin("def test_a(): 3\n") == ""  # Nobody wrote that.
    # The rule is the one that the step had when it wrote the test, and not what it says now.
    changed = json.loads(json.dumps(PLAN))
    changed["steps"][0]["requirements"][0]["text"] = "free from 40"
    build.take_plan(json.dumps(changed), {1: "S1"})
    assert origin("def test_a(): 2\n") == "S1 free from 50"
    for kept in (build.folder / "store/signed").iterdir():
        kept.unlink()  # As in a build from before such texts were kept.
    assert "words weren't kept" in origin("def test_a(): 2\n")


PLAN: dict[str, Any] = {
    "tests": {"command": SUITE.command, "files": ["tests/*"]},
    "steps": [
        {"goal": "Add one.", "requirements": [{"text": "free from 50"}]},
        {"goal": "Add two.", "requirements": [{"text": "free from 60"}]},
    ],
}


class Shop(Worker):
    """Writes the shop with its test, and then changes both. `extra` is added to the second."""

    extra = ""
    obeys = False

    async def prompt(self, session: str, text: str) -> Any:
        two = text.rfind("Add two.") > text.rfind("Add one.")
        back = self.obeys and "Not allowed" in text
        self.turns = [
            {
                "shop.py": (self.extra if two else "")
                + SHOP.format(60 if two and not back else 50),
                "tests/test_shop.py": (new(HIGHER) if two and not back else OLD).decode(),
            }
        ]
        (self.work / "tests").mkdir(exist_ok=True)
        async for event in super(Worker, self).prompt(session, text):
            yield event


async def nothing(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
    if "checks" in schema["properties"]:
        return {"checks": []}
    raise NoAnswer


async def go(build: b.Build, project: Path, **more: Any) -> tuple[Ended, Shop]:
    worker = Shop(build.work)
    for name, value in more.items():
        setattr(worker, name, value)
    ended = await build.run(
        project, worker.open, lambda suite: Judge(nothing, suite), lambda call: "allow", every=0.02
    )
    assert isinstance(ended, Ended)
    return ended, worker


def start(project: Path) -> b.Build:
    build = cli._build(str(project))
    build.take_plan(json.dumps(PLAN))
    for name, text in build.unsigned():
        build.sign(name, text)
    return build


@pytest.mark.docker
@docker
async def test_the_whole_way_from_the_question_to_the_commit(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    build = start(project)
    ended, _ = await go(build, project)
    assert ended.outcome == "needs_owner" and "Prices.test_free" in ended.question
    assert "older tests fail" not in ended.question  # What the verifier found is not told.
    assert "S1" in build._said().committed and "S2" not in build._said().committed
    (asked,) = build.questions()
    text = shown(build, asked)
    assert text.index("S1 R1. free from 50") < text.index("price(FREE), 0")
    assert text.index("price(FREE), 0") < text.index("S2 R1. free from 60")
    assert text.index("S2 R1. free from 60") < text.index("price(60), 0")
    with pytest.raises(ValueError, match="not answered yet"):
        await go(build, project)
    assert not cli.answer(build, lambda _: "") and build.questions()  # Later is no answer.
    assert cli.answer(build, lambda _: "yes") and not build.questions()

    ended, worker = await go(build, project)
    assert ended.outcome == "steps_done"
    assert "Allowed: the older test" in worker.prompts[0][1]
    rows = [e.body.state for e in build.store.history.read()
            if isinstance(e.body, Choice) and "verdict" in e.body.state]  # fmt: skip
    last = rows[-1]["verdict"]["evidence"]["older"]
    assert (last["state"], last["allowed"]) == ("passed", [asked.digest()])
    # The old version is still in the history, word for word.
    answers = build.store.history.decisions().answered
    assert [(one.says, one.proposal) for one in answers] == [("allow", asked)]
    plan = build.plan()
    sources = build.store.sources(plan.rules(), plan.named(), build.snapshots)
    assert derive(sources)[1] == []
    capsys.readouterr()


@pytest.mark.docker
@docker
async def test_a_no_holds_until_the_test_is_back(project: Path) -> None:
    build = start(project)
    await go(build, project)
    assert cli.answer(build, lambda _: "no")
    ended, worker = await go(build, project)  # It does the same again.
    assert "Not allowed: changing" in worker.prompts[0][1]
    assert ended.outcome == "needs_owner" and len(build.questions()) == 1
    assert "S2" not in build._said().committed
    assert cli.answer(build, lambda _: "no")
    ended, _ = await go(build, project, obeys=True)
    assert ended.outcome == "steps_done"
    assert (build.work / "tests/test_shop.py").read_bytes() == OLD


@pytest.mark.docker
@docker
async def test_a_new_dependency_waits_for_the_owner(project: Path) -> None:
    build = start(project)
    extra = "try:\n    import pygame\nexcept ImportError:\n    pygame = None\n"
    ended, _ = await go(build, project, extra=extra)
    assert ended.outcome == "needs_owner"
    assert [one.about for one in build.questions()] == ["dependency", "older test"]
    assert "pygame" in shown(build, build.questions()[0])
    said = iter(["no", "yes"])
    assert cli.answer(build, lambda _: next(said))
    ended, worker = await go(build, project, extra=extra)
    assert "Not allowed: the dependency pygame" in worker.prompts[0][1]
    (left,) = build.questions()
    assert left.name == "pygame"
    build.answer(left, allow=True)
    ended, _ = await go(build, project, extra=extra)
    assert ended.outcome == "steps_done"


async def test_only_what_was_asked_can_be_answered(project: Path) -> None:
    build = start(project)
    with pytest.raises(ValueError, match="nobody asked"):
        build.answer(Proposal(about="dependency", step="S1", name="x"), allow=True)
    build.store.history.add(
        Answered(proposal=Proposal(about="dependency", step="S1", name="x"), says="allow")
    )
    assert build._said().allowed == []  # It is no answer about a test.


def test_the_agents_own_settings_are_blocked_in_every_build(project: Path, tmp_path: Path) -> None:
    rules = start(project).plan().rules()
    before = folder(tmp_path / "b", {"a.py": ""})
    for name in (".claude/settings.json", "x/CLAUDE.md", ".mcp.json", "AGENTS.md"):
        after = folder(tmp_path / name.replace("/", "-"), {"a.py": "", name: "{}"})
        assert rules.off_limits(before, after)[0], name
    (build := start(project)).work.mkdir()
    (build.work / "CLAUDE.md").write_text("x")
    assert cli.container(build).locked == ("CLAUDE.md",)  # Read-only for the agent.
    assert rules.commands == (tuple(SUITE.command),) and rules.dependencies == ()
