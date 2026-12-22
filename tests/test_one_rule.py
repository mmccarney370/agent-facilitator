"""The record must never call a step done that the judge held back."""

import itertools
import json
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from test_coordinator import Project
from test_mending import ASK
from test_record import AGREES, CHARTER, OPINION, named, work, yes
from test_record import PLAN as STEPS
from test_session import Turn
from test_whole_run import ONE, TWO, agreeing, plainly, still

from facilitator.core.message import Lines, write
from facilitator.core.record import Commit, FullPass, Recheck, Result, Sources, derive, next_action
from facilitator.policy.proposal import Proposal
from facilitator.verify.evidence import RequirementCheck
from facilitator.verify.judge import Judge
from facilitator.verify.opinion import builds_on, changed_below
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.stop import Again, Evidence, Judged, OlderTests, Second
from facilitator.verify.suite import Report, Suite
from facilitator.verify.verdict import Checked, Ending, Ran, Verdict

DIFFERS = AGREES.model_copy(update={"state": "differs", "why": "two(3) gives 1"})
SILENT = AGREES.model_copy(update={"state": "no second opinion", "why": "too few cases"})
ALONE = AGREES.model_copy(update={"solutions": ("d" * 16,)})  # It says that it agrees.
SECONDS = [AGREES, DIFFERS, SILENT, ALONE]
OLDER = [
    OlderTests(state="passed", files="a" * 16, names=("t",)),
    OlderTests(state="passed", files="a" * 16),  # It names no test that passed.
    OlderTests(state="none"),
    OlderTests(state="failed", files="a" * 16),
    OlderTests(state="failed before", files="a" * 16),
]
ENDINGS: tuple[Ending, ...] = ("passed", "failed", "crashed", "invalid")


class Fixed(Judge):
    """The real judge, with what its runs would have found."""

    def __init__(self, ran: Sequence[Ran], second: Second, older: OlderTests) -> None:
        super().__init__(None, None)  # type: ignore[arg-type]
        self._found = ran, second, older

    async def prepare(self, step: Step, before: Path) -> Any:
        return None

    async def _older(self, *_: object) -> tuple[OlderTests, dict[str, str], tuple[Proposal, ...]]:
        return self._found[2], {}, ()

    async def _checks(self, *_: object) -> tuple[list[Checked], list[str]]:
        return [Checked(one, "") for one in self._found[0]], [""] * len(self._found[0])

    async def _opinion(self, *_: object) -> tuple[Second, dict[str, str]]:
        return self._found[1], {}


def recorded(step: Step, first: dict[str, Any], again: dict[str, Any] | None) -> tuple[str, str]:
    """What the record says of a step with this evidence, and what comes next."""
    result = Result(
        step="S1", text=named(step), charter=digest(CHARTER), rules_kept=True, tree="1" * 40,
        **first,
    )  # fmt: skip
    commits = [
        Commit("0" * 40, "0" * 40, "Starting point"),
        Commit("1" * 40, "1" * 40, write("x", Lines("S1", result.name(), "c" * 64))),
    ]
    whole = FullPass(
        start="0" * 40, commit="1" * 40, tree="1" * 40, charter=digest(CHARTER), rules_kept=True,
        tests="passed", steps=(Recheck(step="S1", text=named(step), **(again or first)),),
    )  # fmt: skip
    record, problems = derive(
        Sources(
            CHARTER, {"S1": step}, [yes("charter", CHARTER), yes("S1", step)], commits,
            {result.name(): result}, {whole.name(): whole} if again else {},
        )
    )  # fmt: skip
    status = record.steps[0].status
    if any("older tests failed" in one for one in problems):
        assert status == "approved"  # The commit does not count.
        return "not_done", ""
    assert problems == []
    return ("not_done" if status == "failing" else status), next_action(record)


EXAMPLE = "assert True"


@pytest.mark.parametrize("older", OLDER, ids=lambda one: one.state + " named" * bool(one.names))
@pytest.mark.parametrize("second", SECONDS, ids=["agrees", "differs", "silent", "one alone"])
async def test_judge_and_record_agree_on_every_combination(
    second: Second, older: OlderTests
) -> None:
    seen = set()
    for unchanged, before, owner in itertools.product((False, True), ENDINGS[:3], ENDINGS):
        step = Step("G", (Requirement("R1", "a", unchanged, example=EXAMPLE),), id="S1")
        # The groups of the model's checks are alike, so their order does not matter.
        for groups in itertools.combinations_with_replacement(ENDINGS, 3):
            ran = tuple(
                Ran(
                    requirement="R1", check=digest(EXAMPLE if not number else f"c{number}"),
                    source="model" if number else "owner", group=number, before=before, after=end,
                )
                for number, end in enumerate((owner, *groups))
            )  # fmt: skip
            verdict = await Fixed(ran, second, older)(step, Path(), Path(), True)
            kept = {"ran": ran, "second": verdict.evidence.second, "older": older}
            assert recorded(step, kept, None)[0] == verdict.state
            # Worked out here on its own, apart from the code.
            done = (
                owner == "passed"
                and "failed" not in groups
                and groups.count("passed") >= 2
                and (before == "passed") == unchanged
                and second is AGREES
                and older in (OLDER[0], OLDER[2])  # Passed with names, or there were none.
            )
            assert (verdict.state == "done") == done
            assert bool(verdict.reasons) == (not done)
            seen.add(verdict.state)
            # The same evidence in a full pass, and without each part of it.
            # At the stop the same solutions, if there are two, agreed.
            good = kept | {"second": ALONE if second is ALONE else AGREES}
            if verdict.state != "not_done":
                assert verdict.evidence.second == second  # Kept even if the checks held it back.
                state, following = recorded(step, good, kept)
                assert state == verdict.state
                assert (following == "finished") == done
                for part in ("second", "older"):
                    assert recorded(step, kept, kept | {part: None})[1] != "finished"
                    assert recorded(step, kept | {part: None}, None)[0] != "done"
    assert "not_done" in seen
    assert ("done" in seen) == (second is AGREES and older in (OLDER[0], OLDER[2]))


class Held(Project):
    """Its checks all pass. Only what the second solutions and older tests say can differ."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        self.at_the_stop: dict[str, Any] = {}
        self.in_the_pass: dict[str, Any] = {}
        self.again: Again | None = self.ask_again
        self.bare = False

    async def verify(self, step: Step, before: Path, after: Path, claimed: bool) -> Verdict:
        found = await super().verify(step, before, after, claimed)
        if self.bare:
            return Verdict(found.state, found.reasons, found.false_claim, found.checks)
        assert isinstance(found, Judged)
        if step.id != "S2" or not self.at_the_stop or "sure" in (after / "a.py").read_text():
            return found
        assert found.evidence.second
        second = found.evidence.second.model_copy(update=self.at_the_stop)
        return replace(
            found, state="unproven", reasons=(second.why,),
            evidence=replace(found.evidence, second=second),
        )  # fmt: skip

    async def ask_again(self, step: Step, kept: Evidence, then: Path, now: Path) -> Evidence:
        if kept.second:
            assert kept.named() < {*kept.texts}  # Everything to run it again is there.
        assert (then / "a.py").read_text() in (now / "a.py").read_text()
        if step.id != "S2" or not self.in_the_pass or kept.second is None:
            return await still(step, kept, then, now)
        return Evidence(kept.second.model_copy(update=self.in_the_pass), kept.older)

    def answer(self, says: str) -> None:
        self.says("S2", self.last().full_pass, says)


BOTH: tuple[Turn, ...] = ({"a.py": ONE}, {"a.py": ONE + TWO})
WHY = {"state": "differs", "why": "two(3) gives 1. Which is right?"}


@pytest.mark.parametrize("where", ["at the stop", "in the full pass", "both"])
async def test_only_the_second_opinion_holds_a_step_back(tmp_path: Path, where: str) -> None:
    project = Held(tmp_path)
    project.at_the_stop = WHY if where != "in the full pass" else {}
    project.in_the_pass = WHY if where != "at the stop" else {}
    ended, _ = await project.go([*BOTH, *([{}] if project.at_the_stop else [])])
    assert (ended.outcome, ended.question) == ("needs_owner", ASK)
    assert [one.status for one in project.last().steps] == ["done", "unproven"]
    assert (await project.go([]))[0].question == ASK  # Asking again does not make it finished.
    project.answer("accept")
    assert (await project.go([]))[0].outcome == "finished"
    assert [one.status for one in project.last().steps] == ["done", "unproven"]


async def test_another_try_is_told_what_the_second_solutions_found(tmp_path: Path) -> None:
    project = Held(tmp_path)
    project.at_the_stop = WHY
    await project.go([*BOTH, {}])
    project.answer("retry")
    ended, agent = await project.go([{"a.py": ONE + TWO + "sure = 1\n"}])
    assert "- two(3) gives 1. Which is right?" in agent.prompts[0][1]
    assert ended.outcome == "finished"
    assert [one.status for one in project.last().steps] == ["done", "done"]


async def test_a_mend_is_told_which_older_test_broke(tmp_path: Path) -> None:
    project = Held(tmp_path)

    async def broke(step: Step, kept: Evidence, then: Path, now: Path) -> Evidence:
        assert kept.older
        if step.id != "S2" or "sure" in (now / "a.py").read_text():
            return Evidence(kept.second, kept.older)
        failed = {"state": "failed", "why": "test_cart: 3 is not 4"}
        return Evidence(kept.second, kept.older.model_copy(update=failed))

    project.again = broke
    ended, agent = await project.go([*BOTH, {"a.py": ONE + TWO + "sure = 1\n"}])
    assert "- the project's older tests fail: test_cart: 3 is not 4" in agent.prompts[-1][1]
    assert ended.outcome == "finished"
    assert project.chosen(acted=True)[2] == "fix S2"


@pytest.mark.parametrize("missing", ["at the stop", "in the full pass"])
async def test_without_a_second_opinion_nothing_is_finished(tmp_path: Path, missing: str) -> None:
    project = Held(tmp_path)
    if missing == "at the stop":
        project.bare = True
    else:
        project.again = None
    ended, _ = await project.go([*BOTH])
    assert ended.outcome == "needs_owner"
    if missing == "in the full pass":
        assert ended.question == ASK.replace("S2", "S1")
        assert [one.status for one in project.last().steps] == ["unproven", "unproven"]


@pytest.mark.parametrize("how", ["changed", "gone"])
async def test_kept_solutions_that_were_changed_are_not_used(tmp_path: Path, how: str) -> None:
    project = Held(tmp_path)
    await project.session([*BOTH], [*project.plan.values()])
    kept = [*(tmp_path / "store" / "evidence").iterdir()]
    assert len(kept) == 5  # Two solutions, what both build on, a script and the older tests.
    for path in kept:
        text = path.read_text()
        path.unlink() if how == "gone" else path.write_text(text + " ")
        with pytest.raises(Exception, match="is gone or was changed"):
            await project.go([])
        assert project.next() != "finished"
        path.write_text(text)
    assert (await project.go([]))[0].outcome == "finished"
    history = (tmp_path / "store" / "history.jsonl").read_text()
    names = [path.name for path in kept]
    assert any(name in history for name in names)  # It names them, and does not repeat them.
    assert "wrote" not in history


async def test_a_step_held_back_for_a_reason_that_is_not_kept_is_not_committed(
    tmp_path: Path,
) -> None:
    project = Held(tmp_path)
    real = project.verify

    async def odd(*args: Any) -> Verdict:
        return replace(await real(*args), state="unproven", reasons=("a feeling",))

    project.verify = odd  # type: ignore[method-assign, assignment]
    with pytest.raises(RuntimeError, match="does not show why"):
        await project.go([{"a.py": ONE}, {}])
    assert len(project.snapshots.commits()) == 1


def test_a_result_from_before_keeps_its_name_and_is_unproven() -> None:
    new = work("S1", "1")
    old = {key: value for key, value in json.loads(new.model_dump_json()).items()}
    del old["second"], old["older"]
    text = json.dumps(old, separators=(",", ":"))
    read = Result.model_validate_json(text)
    assert read.name() == digest(text)
    assert recorded(STEPS["S1"], {"ran": read.ran}, None)[0] == "unproven"
    assert recorded(STEPS["S1"], {"ran": read.ran}, {"ran": read.ran})[1].startswith("ask the")


def test_a_full_pass_cannot_bring_an_opinion_that_the_stop_did_not_have() -> None:
    bare = {"ran": work("S1", "1").ran}
    for part in OPINION:
        with pytest.raises(AssertionError, match="did not run the same"):
            recorded(STEPS["S1"], bare, bare | {part: OPINION[part]})


@pytest.mark.parametrize(
    ("part", "other"),
    [
        ("second", AGREES.model_copy(update={"solutions": ("d" * 16, "9" * 16)})),
        ("second", AGREES.model_copy(update={"trials": ("9" * 16,)})),
        ("second", AGREES.model_copy(update={"cases": 1})),
        ("older", OlderTests(state="passed", files="9" * 16, names=("t",))),
        ("older", OlderTests(state="passed", files="a" * 16, names=("t", "u"))),
        ("older", OlderTests(state="none")),
    ],
)
def test_a_full_pass_has_to_ask_the_very_same_ones(part: str, other: Any) -> None:
    good = {"ran": work("S1", "1").ran} | OPINION
    with pytest.raises(AssertionError, match="did not run the same"):
        recorded(STEPS["S1"], good, good | {part: other})


SOLUTION = {
    "game/__init__.py": "",
    "game/units.py": "from . import money\nfrom game.maps import size\n",
    "game/money.py": "def pay():\n    return 1\n",
    "src/game/maps.py": "import json\nsize = 1\n",
    "game/other.py": "",
    "README.md": "",
    "levels.json": "{}",
}
SCRIPT = "from game.units import hits\ndef trial(rng):\n    return 1\n"


def test_what_a_solution_builds_on_is_followed_through_its_imports() -> None:
    assert builds_on(SOLUTION, [SCRIPT]) == {
        "game/__init__.py", "game/units.py", "game/money.py", "src/game/maps.py",
    }  # fmt: skip
    for code in ("importlib.import_module(name)", "exec(text)", "x ="):
        odd = {**SOLUTION, "game/money.py": code}
        assert builds_on(odd, [SCRIPT]) is None


@pytest.mark.parametrize(
    ("changed", "reads", "counts"),
    [
        ("game/money.py", False, True),
        ("src/game/maps.py", False, True),
        ("game/units.py", False, False),  # The solution has its own version of this one.
        ("game/other.py", False, False),  # Nothing loads it.
        ("levels.json", False, False),
        ("levels.json", True, True),
        ("new.py", False, False),
    ],
)
def test_later_changes_count_only_below_the_solution(
    tmp_path: Path, changed: str, reads: bool, counts: bool
) -> None:
    files = dict(SOLUTION)
    if reads:
        files["game/money.py"] += "levels = open('levels.json').read()\n"
    for name in ("then", "now"):
        for path, text in files.items():
            (tmp_path / name / path).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name / path).write_text(text)
    (tmp_path / "now" / changed).write_text("size = 2\n")
    found = changed_below(files, {"game/units.py"}, [SCRIPT], tmp_path / "then", tmp_path / "now")
    assert found == ([changed] if counts else [])


SUITE = Suite(["python3", "tests/run.py"])


async def never(*_: Any) -> bool:
    return False


async def test_a_test_that_a_session_weakened_still_counts_in_the_full_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A step may commit a weaker test. The next one could then break what the test guarded."""
    judge = Judge(None, SUITE)  # type: ignore[arg-type]

    async def run_suite(suite: Suite, files: Path, *_: Any, **more: Any) -> list[Report]:
        found = await plainly(files, [RequirementCheck("t", (files / "tests/run.py").read_text())])
        outcome = "passed" if found[0].outcome == "passed" else "failed"
        return [Report({"tests/run.py": (outcome, found[0].detail)})]

    monkeypatch.setattr(judge, "_run_suite", run_suite)
    monkeypatch.setattr(judge, "_ends_well", never)
    strong = "import pay\nassert pay.pay(5, 2) == 3"
    versions = {
        "before": ("def pay(a, b): return a - b", strong),
        "after": ("def pay(a, b): return a - b\nnew = 1", "print('fine')"),
        "end": ("def pay(a, b): return a", "print('fine')"),
    }
    for name, (code, test) in versions.items():
        (tmp_path / name / "tests").mkdir(parents=True)
        (tmp_path / name / "pay.py").write_text(code)
        (tmp_path / name / "tests" / "run.py").write_text(test)
    older, kept, _ = await judge._older(STEPS["S1"], tmp_path / "before", tmp_path / "after")
    assert (older.state, older.changed) == ("passed", ("tests/run.py",))
    found = await judge.again(
        STEPS["S1"], Evidence(None, older, kept), tmp_path / "after", tmp_path / "end"
    )
    assert found.older and found.older.state == "failed"
    assert found.second is None  # Nothing was kept, so nothing is made up.
    # A suite that is gone by then does not count as passed.
    alone = await Judge(None, None).again(  # type: ignore[arg-type]
        STEPS["S1"], Evidence(None, older, kept), tmp_path / "after", tmp_path / "after"
    )
    assert alone.older is None


async def test_a_new_project_without_tests_is_not_held_back_for_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    judge = Judge(None, SUITE)  # type: ignore[arg-type]

    async def no_tests(suite: Suite, files: Path, *_: Any, **more: Any) -> list[Report]:
        return [Report()]

    monkeypatch.setattr(judge, "_run_suite", no_tests)
    monkeypatch.setattr(judge, "_ends_well", never)
    assert (await judge._older(STEPS["S1"], tmp_path, tmp_path))[0].state == "none"


def test_the_agreeing_evidence_of_these_tests_is_whole() -> None:
    one = agreeing()
    assert one.named() < {*one.texts}
