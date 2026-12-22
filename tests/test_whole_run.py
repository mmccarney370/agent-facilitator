"""Every part together: a session, git, the history, the record and a full pass."""

import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest
from test_session import Scripted, Turn

from facilitator.core.history import OwnerSaid
from facilitator.core.record import Decision, derive, next_action
from facilitator.core.session import run_plan
from facilitator.core.store import RunChecks, Store, charter_text
from facilitator.policy.charter import Charter, Forbidden
from facilitator.testing.needs import image_exists
from facilitator.verify.evidence import (
    CheckResult,
    Outcome,
    RequirementCheck,
    run_requirement_checks,
)
from facilitator.verify.opinion import pack
from facilitator.verify.plant import Piece, faults, with_stored_checks
from facilitator.verify.step import Requirement, Step, digest, named
from facilitator.verify.stop import Evidence, Judged, OlderTests, Second
from facilitator.verify.verdict import Checked, Ran, Verdict, ending, settle
from facilitator.workspace.snapshots import Snapshots

FIRST = "import a\nassert a.one() == 1"
SECOND = "import a\nassert a.two() == 2"
PLAN = named(
    [
        Step("Add one.", (Requirement("R1", "one() gives 1", example=FIRST),)),
        Step("Add two.", (Requirement("R1", "two() gives 2", example=SECOND),)),
    ]
)


OLD_TESTS = '{"test_a.py": ""}'


def agreeing() -> Evidence:
    """Two second solutions that agree with the work, and older tests that pass."""
    kept = {digest(text): text for text in ("a script", OLD_TESTS)}
    names = []
    for number in (1, 2):
        name, more = pack({}, {"a.py": f"# {number}"})
        names.append(name)
        kept |= more
    second = Second(state="agrees", solutions=tuple(names), trials=(digest("a script"),), cases=300)
    return Evidence(second, OlderTests(state="passed", files=digest(OLD_TESTS), names=("t",)), kept)


async def still(step: Step, kept: Evidence, then: Path, now: Path) -> Evidence:
    """The full pass finds the same as the stop did."""
    return Evidence(kept.second, kept.older)


async def plainly(files: Path, checks: Sequence[RequirementCheck]) -> list[CheckResult]:
    """Without the container, for machines that have none. The checks are our own."""
    found = []
    for check in checks:
        done = subprocess.run(  # noqa: ASYNC221
            [sys.executable, "-B", "-c", f"import sys; sys.path.insert(0, '.')\n{check.code}"],
            cwd=files, capture_output=True, text=True, check=False,
        )  # fmt: skip
        why = "FAILED " + (done.stderr.strip().splitlines() or [""])[-1]
        outcome: Outcome = "failed" if done.returncode else "passed"
        found.append(CheckResult(check.requirement, outcome, why if done.returncode else ""))
    return found


class Run:
    def __init__(self, tmp_path: Path, run: RunChecks) -> None:
        self.folder, self.run = tmp_path, run
        self.work = tmp_path / "work"
        self.work.mkdir(parents=True)
        (self.work / "a.py").write_text("")
        self.snapshots = Snapshots(tmp_path / "record")
        self.snapshots.start(self.work)
        self.store = Store(tmp_path / "store")
        self.charter = Charter()
        self.passes = 0
        self.says("charter", digest(charter_text(self.charter)))
        for id, step in PLAN.items():
            self.says(id, digest(step.text()))

    def says(self, about: str, subject: str, what: str = "approve") -> None:
        said = Decision.model_validate({"about": about, "digest": subject, "says": what})
        self.store.history.add(OwnerSaid(decision=said))

    async def verify(self, step: Step, before: Path, after: Path, claimed: bool) -> Verdict:
        """The owner's example, and the same again as if a model had written it twice."""
        example = step.requirements[0].example
        codes = [example, f"{example}  # first", f"{example}  # second"]
        checks = [RequirementCheck("R1", code) for code in codes]
        old, new = await self.run(before, checks), await self.run(after, checks)
        found = tuple(
            Checked(
                Ran(
                    requirement="R1", check=digest(code), source="model" if number else "owner",
                    group=number, before=ending(a), after=ending(b),
                ),
                code,
            )
            for number, (code, a, b) in enumerate(zip(codes, old, new, strict=True))
        )  # fmt: skip
        state = settle(step, [one.ran for one in found])
        reasons = tuple(result.detail for result in new if result.outcome != "passed")
        return Judged(state, reasons, claimed and state == "not_done", found, agreeing())

    async def session(self, turns: list[Turn], plan: Sequence[Step]) -> None:
        agent = Scripted(self.work, turns, False)
        agent.calls = []
        report = await run_plan(
            plan, self.work, self.snapshots, agent.open, self.verify, lambda call: "allow",
            self.store, shadow=False, charter=self.charter,
        )  # fmt: skip
        assert report.outcome == "steps_done"

    def next(self) -> str:
        record, problems = derive(self.store.sources(self.charter, PLAN, self.snapshots))
        assert problems == []
        return next_action(record)

    async def check_everything(self) -> None:
        self.passes += 1
        start = self.folder / f"start{self.passes}"
        await self.store.check_everything(
            self.charter, PLAN, self.snapshots, start, self.run, suite=None, again=still
        )


ONE, TWO = "def one():\n    return 1\n", "def two():\n    return 2\n"
NEEDS_IMAGE = pytest.mark.skipif(not image_exists(), reason="needs the sandbox image")
RUNNERS = [plainly, pytest.param(run_requirement_checks, marks=NEEDS_IMAGE)]


@pytest.mark.parametrize("runner", RUNNERS)
async def test_a_whole_run_ends_finished_only_after_a_full_pass(
    tmp_path: Path, runner: RunChecks
) -> None:
    run = Run(tmp_path, runner)
    assert run.next() == "work on S1"
    # The first try is wrong and is sent back.
    await run.session([{"a.py": "one = 2"}, {"a.py": ONE}, {"a.py": ONE + TWO}], [*PLAN.values()])
    assert run.next() == "check everything on the last commit"
    await run.check_everything()
    assert run.next() == "finished"
    # Another store or a lost entry does not go unnoticed.
    path = tmp_path / "store" / "history.jsonl"
    path.write_text("".join(path.read_text().splitlines(keepends=True)[:2]))
    with pytest.raises(Exception, match="gone"):
        run.next()


async def test_the_full_pass_finds_that_the_second_step_broke_the_first(tmp_path: Path) -> None:
    run = Run(tmp_path, plainly)
    await run.session([{"a.py": ONE}, {"a.py": TWO}], [*PLAN.values()])
    await run.check_everything()
    assert run.next() == "fix S1"
    await run.session([{"a.py": ONE + TWO}], [PLAN["S1"]])
    assert run.next() == "check everything on the last commit"
    await run.check_everything()
    assert run.next() == "finished"


async def test_a_signed_charter_with_a_new_rule_is_checked_against_the_finished_work(
    tmp_path: Path,
) -> None:
    run = Run(tmp_path, plainly)
    await run.session([{"a.py": ONE}, {"a.py": ONE + TWO}], [*PLAN.values()])
    await run.check_everything()
    run.charter = Charter(forbidden=(Forbidden(name="No twos", text="return 2"),))
    assert run.next() == "ask the owner about the charter"
    run.says("charter", digest(charter_text(run.charter)))
    assert run.next() == "check everything on the last commit"
    await run.check_everything()
    assert run.next() == "fix what breaks the charter"


async def test_a_check_whose_code_was_changed_is_not_run(tmp_path: Path) -> None:
    run = Run(tmp_path, plainly)
    await run.session([{"a.py": ONE}, {"a.py": ONE + TWO}], [*PLAN.values()])
    next((tmp_path / "store" / "checks").iterdir()).write_text("pass")
    with pytest.raises(Exception, match="was changed"):
        await run.check_everything()


async def test_faults_can_be_planted_in_the_work_that_the_record_calls_done(tmp_path: Path) -> None:
    run = Run(tmp_path, plainly)
    await run.session([{"a.py": ONE}, {"a.py": ONE + TWO}], [*PLAN.values()])
    first, second = run.store.verified(run.charter, PLAN, run.snapshots)
    assert (first.before["a.py"], first.after["a.py"]) == ("", ONE)
    assert (second.before["a.py"], second.after["a.py"]) == (ONE, ONE + TWO)
    # Only the step's own line is changed, and the stored checks can judge it.
    assert {fault.line for fault in faults(second.before, second.after)} == {4}
    piece = Piece(second.step, second.before, second.after, ())
    judge = with_stored_checks(second.ran, second.codes, None)
    if image_exists():
        assert await judge(piece, second.after) == "done"
        broken = {**second.after, "a.py": faults(second.before, second.after)[0].code}
        assert await judge(piece, broken) == "not_done"
    next((tmp_path / "store" / "checks").iterdir()).write_text("pass")
    with pytest.raises(Exception, match="was changed"):
        run.store.verified(run.charter, PLAN, run.snapshots)
