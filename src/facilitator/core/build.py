"""Starts, stops and goes on with the build of one project, and says where it is.

Everything is kept in the tool's own folder for the project: the plan, the record, the evidence and
the copy that the agent works on. The project's own folder is only read, once, at the start.

Every build is in shadow mode: the verdicts are recorded and change nothing. That stays so until a
verifier has passed its bar on this machine.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Any, Literal, get_args

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from facilitator.agents.turn import Decide
from facilitator.core.control import Budgets, Button, Clock, Halted, controlled
from facilitator.core.coordinator import Ended, run_project
from facilitator.core.history import Choice, ModeSet, Outcome, OwnerSaid
from facilitator.core.message import read
from facilitator.core.record import Decision
from facilitator.core.session import Prove, StartAgent
from facilitator.core.store import Store, charter_text
from facilitator.policy.charter import Area, Charter
from facilitator.policy.proposal import ABOUT_TESTS, Answered, Proposal, allowed, latest
from facilitator.verify.evidence import run_requirement_checks
from facilitator.verify.judge import Judge, Said
from facilitator.verify.step import Requirement, Step, digest, named
from facilitator.verify.stop import OlderTests
from facilitator.verify.suite import Suite, how
from facilitator.workspace.fresh_copy import find_secrets
from facilitator.workspace.snapshots import Snapshots, all_files, replace_contents

# These steer the agent itself, and could let it allow its own commands.
AGENT_SETTINGS = Area(
    name="the settings and instructions of the coding agent",
    paths=(
        ".claude", "*/.claude", ".codex", "*/.codex", ".mcp.json", "*/.mcp.json",
        "CLAUDE.md", "*/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "*/AGENTS.md",
    ),
)  # fmt: skip


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PlannedRequirement(_Part):
    text: str = Field(min_length=1)
    example: str = ""
    unchanged: bool = False


class PlannedStep(_Part):
    goal: str = Field(min_length=1)
    requirements: tuple[PlannedRequirement, ...] = Field(min_length=1)
    may_change: tuple[str, ...] = ()  # Areas of the charter that this step may touch.


def _can_be_run(command: tuple[str, ...]) -> tuple[str, ...]:
    how(command)
    return command


class Tests(_Part):
    # Only with unittest, pytest or one script: we have to see which tests ran.
    command: Annotated[tuple[str, ...], AfterValidator(_can_be_run)] = Field(min_length=1)
    files: tuple[str, ...] = Suite.files  # type: ignore[assignment]
    seconds: float = Field(default=300, gt=0)


class Minutes(_Part):
    step: float = Field(default=180, gt=0)
    day: float = Field(default=480, gt=0)
    whole: float = Field(default=2400, gt=0)


class Plan(_Part):
    """The file that the owner writes or corrects, and signs."""

    steps: tuple[PlannedStep, ...] = Field(min_length=1)
    charter: Charter = Charter()
    tests: Tests | None  # Has to be said, even if there are none.
    minutes: Minutes = Field(default_factory=Minutes)

    def rules(self) -> Charter:
        """The charter with what holds for every build. The owner signs this one."""
        commands = [*(self.charter.commands or ())]
        if self.tests and self.tests.command not in commands:
            commands.append(self.tests.command)
        return Charter.model_validate(
            self.charter.model_dump()
            | {
                "commands": tuple(commands),
                "dependencies": self.charter.dependencies or (),
                "blocked": (AGENT_SETTINGS, *self.charter.blocked),
            }
        )

    def named(self) -> dict[str, Step]:
        return named(
            [
                Step(
                    step.goal,
                    tuple(
                        Requirement(f"R{number}", item.text, item.unchanged, item.example)
                        for number, item in enumerate(step.requirements, 1)
                    ),
                    step.may_change,
                )
                for step in self.steps
            ]
        )


Judgement = Literal["right", "wrong", "unsure"]
JUDGEMENTS: tuple[Judgement, ...] = get_args(Judgement)


@dataclass(frozen=True)
class Verdict:
    """What the verifier said about a step, and what the owner said without having seen that."""

    entry: int  # Where the history holds it.
    state: str
    older: str = ""
    owner: str = ""  # Empty until the owner has judged the step.


@dataclass(frozen=True)
class Summary:
    """A run in numbers. "The checks passed" and "proven" are two things, and stay apart.

    The verifier's verdicts count only for steps that the owner has judged. The others are hidden,
    here as well, because a sum would give them away.
    """

    steps: int
    built: int
    hidden: int  # Steps whose verdict waits for the owner's own judgement.
    passed: int  # Of the judged ones: the verifier's checks passed.
    proven: int  # Of those: the owner also said that the step is right.
    doubt: int  # Of the judged ones: the verifier or the owner did not say so.
    questions: int

    def told(self) -> list[str]:
        lines = [f"Built: {self.built} of {self.steps} steps"]
        judged = self.passed + self.doubt
        if judged:
            lines += [
                f"Judged by you: {judged}",
                f"  The verifier's checks passed: {self.passed}",
                f'  Proven, which needs the checks and your own "right": {self.proven}',
                f"  In doubt: {self.doubt}",
            ]
        if self.hidden:
            lines.append(
                f"Waiting for your judgement: {self.hidden}. The verifier's verdict on them is "
                "hidden until then: facilitator judge"
            )
        if self.questions:
            lines.append(f"Waiting for your answer: {self.questions}. To answer: facilitator start")
        return lines


@dataclass(frozen=True)
class Status:
    steps: tuple[tuple[str, str, str], ...]  # Id, goal, and how it stands.
    running: bool
    pressed: str | None
    minutes_today: float
    minutes: float
    last: str  # How the last run ended.
    questions: tuple[Proposal, ...] = ()  # What waits for the owner's answer.
    summary: Summary = Summary(0, 0, 0, 0, 0, 0, 0)


class Build:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.work = folder / "work"
        self._plan, self._last, self._open = (
            folder / "plan.json", folder / "ended.txt", folder / "unfinished",
        )  # fmt: skip
        self.store = Store(folder / "store")
        self.snapshots = Snapshots(folder / "record")
        self.button = Button(folder)

    def plan(self) -> Plan:
        if not self._plan.exists():
            raise ValueError("this project has no plan yet: give one with --plan")
        return Plan.model_validate_json(self._plan.read_text())

    def take_plan(self, text: str) -> None:
        """Keep a plan. One that is not valid is refused, and the old one stays."""
        Plan.model_validate_json(text)
        with self.store.only_run():
            self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            part = self._plan.with_suffix(".part")
            part.write_text(text)
            part.replace(self._plan)

    def unsigned(self) -> list[tuple[str, str]]:
        """What the owner has not approved, or not in this version: its name and its text."""
        plan = self.plan()
        texts = {"charter": charter_text(plan.rules())}
        texts |= {id: step.text() for id, step in plan.named().items()}
        latest: dict[str, Decision] = {}
        for one in self.store.history.decisions()[0]:
            if one.says in ("approve", "withdraw"):
                latest[one.about] = one
        return [
            (name, text)
            for name, text in texts.items()
            if name not in latest
            or latest[name].says != "approve"
            or latest[name].digest != digest(text)
        ]

    def sign(self, name: str, text: str) -> None:
        """Only for the owner's own command, after the owner has read this text."""
        said = Decision(about=name, digest=digest(text), says="approve")
        self.store.history.add(OwnerSaid(decision=said))

    def _asked(self) -> tuple[list[Proposal], list[Answered]]:
        """What the last stop needed the owner for, and what they said since then.

        An older answer does not count: the session may have done again what was refused.
        """
        answers: list[Answered] = []
        for entry in reversed(self.store.history.read()):
            if isinstance(entry.body, Answered):
                answers.insert(0, entry.body)
            if isinstance(entry.body, Choice) and "verdict" in entry.body.state:
                return [Proposal(**one) for one in entry.body.state.get("asks", ())], answers
        return [], answers

    def questions(self) -> list[Proposal]:
        """What waits for the owner's answer."""
        asked, answers = self._asked()
        said = {one.proposal.digest() for one in answers}
        return [one for one in asked if one.digest() not in said]

    def answered(self) -> list[Proposal]:
        """What the last stop needed the owner for, and has an answer now."""
        waits = self.questions()
        return [one for one in self._asked()[0] if one not in waits]

    def answer(self, proposal: Proposal, *, allow: bool) -> None:
        """Only for the owner's own command, after the owner has read this very proposal."""
        if proposal not in self.questions():
            raise ValueError(f"nobody asked about this: {proposal.name}")
        self.store.history.add(Answered(proposal=proposal, says="allow" if allow else "refuse"))

    def origin(self, proposal: Proposal) -> Step | None:
        """The step that wrote an older test as it is now. None if it was there from the start."""
        path = proposal.name.partition("::")[0]
        plan, found = self.plan().named(), None
        with TemporaryDirectory(prefix="facilitator-origin-") as temp:
            for number, (_, tree, message) in enumerate(self.snapshots.commits()):
                folder = Path(temp, str(number))
                folder.mkdir()
                self.snapshots.write_tree(tree, folder)
                file = folder / path
                there = file.is_file() and proposal.old in file.read_text(errors="replace")
                if there and found is None:
                    found = read(message).step if number else ""
                elif not there:
                    found = None
        return plan.get(found) if found else None

    def _built(self) -> set[str]:
        started = (self.folder / "record" / "record.git").exists()
        return {read(text).step for _, _, text in self.snapshots.commits()} if started else set()

    def _said(self) -> Said:
        answered = self.store.history.decisions().answered
        return Said(allowed(answered, *ABOUT_TESTS), self._built())

    def _answers_told(self) -> str:
        """For the session that goes on with the work: what the owner said about it."""
        lines = []
        for one in latest(self._asked()[1]):
            what = f"the {one.proposal.about} {one.proposal.name}"
            if one.says == "allow":
                lines.append(f"- Allowed: {what}, exactly as it is now.")
            elif one.proposal.about == "older test":
                lines.append(f"- Not allowed: changing {what}. Put it back, and make it pass.")
            elif one.proposal.about == "test settings":
                lines.append(f"- Not allowed: changing {what}. Put it back as it was.")
            else:
                lines.append(f"- Not allowed: {what}. Do without it.")
        if not lines:
            return ""
        return (
            "\n\nYou may find work on this step in the files already. "
            "The owner was asked about it and says:\n" + "\n".join(lines)
        )

    def begun(self) -> bool:
        """The project was copied. From then on, only that copy is used."""
        return (self.folder / "record" / "record.git").exists()

    def no_secrets(self, project: Path) -> None:
        """An agent can read all that it is given, and a model elsewhere may be told of it."""
        if found := [] if self.begun() else find_secrets(project, all_files(project)):
            raise ValueError(
                "Nothing was copied or started. This looks like a key or another secret:\n  "
                + "\n  ".join(found)
                + "\nMove it out of the project, and start again. If it is real and others could "
                "read it, make a new one."
            )

    async def run(
        self,
        project: Path,
        start_agent: StartAgent,
        judge: Callable[[Suite | None], Judge],
        decide: Decide,
        prove: Prove | None = None,
        *,
        every: float = 1,
        gate: Callable[[], Awaitable[None]] | None = None,
    ) -> Ended | Halted:
        """Start, or go on from the last commit. It ends when the owner is needed.

        `gate` is quiet mode's. Each run of checks waits there before it begins, as each request
        of the agent does at its proxy. What is under way is never cut off.
        """
        plan = self.plan()
        if unsigned := self.unsigned():
            raise ValueError(f"not approved yet: {', '.join(name for name, _ in unsigned)}")
        suite = Suite(**plan.tests.model_dump()) if plan.tests else None
        if open_ := self.questions():
            raise ValueError(f"not answered yet: {', '.join(one.name for one in open_)}")
        verify = judge(suite)
        verify.said = self._said
        if not self.begun():
            self.no_secrets(project)
            self.snapshots.start(project)
            replace_contents(self.snapshots.verified, self.work)
        elif self._open.exists():  # The last run was cut off in the middle of some work.
            self.snapshots.recover()
            self.snapshots.restore(self.work)
        self._open.touch()
        self.button.release()
        minutes = plan.minutes

        async def checks(*args: Any, **more: Any) -> Any:
            if gate is not None:
                await gate()
            return await run_requirement_checks(*args, **more)

        ended = await controlled(
            run_project(
                plan.named(), self.work, self.snapshots, start_agent, verify, decide, self.store,
                checks, suite=verify.suite_passes if suite else None,
                again=verify.again, shadow=True, charter=plan.rules(), prove=prove,
                note=self._answers_told(),
            ),
            self.button,
            Clock(self.folder),
            Budgets(minutes.step, minutes.day, minutes.whole),
            self.snapshots.head,
            every=every,
        )  # fmt: skip
        self._last.write_text(ended.why if isinstance(ended, Halted) else told(ended))
        if isinstance(ended, Ended):
            self._open.unlink()
        return ended

    def ended_by(self, why: str) -> None:
        """What `status` says about the last run, if more is known than the run itself knew."""
        self._last.write_text(why)

    def running(self) -> bool:
        try:
            with self.store.only_run():
                return False
        except RuntimeError:
            return True

    def mode_changes(self) -> list[tuple[str, ModeSet]]:
        """Every change of what a build may use, with its time, the oldest first."""
        return [
            (entry.time, entry.body)
            for entry in self.store.history.read()
            if isinstance(entry.body, ModeSet)
        ]

    def record_mode(self, new: str, *, by_setup: bool) -> ModeSet | None:
        """Write a change of the mode into the history. None if it is what was recorded last.

        `by_setup`: the owner's own command made it. Otherwise the saved choice was found changed,
        and nobody knows who did that.
        """
        changes = self.mode_changes()
        old = changes[-1][1].new if changes else ""
        if old == new:
            return None
        if by_setup:
            by = "the owner, with `facilitator setup`"
        elif old:
            by = "not known: the saved choice was changed outside `facilitator setup`"
        else:
            by = "not known: it was first seen when a build started"
        change = ModeSet(old=old, new=new, by=by)
        self.store.history.add(change)
        return change

    def verdicts(self) -> dict[str, Verdict]:
        """The last verdict on each step, with the owner's own judgement of it if there is one."""
        plan, found, judged = self.plan().named(), dict[str, Verdict](), dict[int, str]()
        for entry in self.store.history.read():
            body = entry.body
            if isinstance(body, Choice) and "verdict" in body.state:
                brief = body.state["brief"]
                about = next((id for id, one in plan.items() if one.brief() == brief), "")
                older = body.state["verdict"].get("evidence", {}).get("older")
                found[about] = Verdict(
                    entry.number,
                    str(body.state["verdict"]["state"]).replace("_", " "),
                    OlderTests(**older).told() if older else "",
                )
            elif isinstance(body, Outcome) and body.confirmed_by == "owner":
                judged[body.of] = body.ended
        return {
            id: Verdict(one.entry, one.state, one.older, judged.get(one.entry, ""))
            for id, one in found.items()
        }

    def to_judge(self) -> list[str]:
        """The built steps whose verdict the owner has not judged yet, in the plan's order."""
        verdicts, built = self.verdicts(), self._built()
        return [
            id for id in self.plan().named()
            if id in built and id in verdicts and not verdicts[id].owner
        ]  # fmt: skip

    def judge(self, step: str, said: Judgement) -> Verdict:
        """Only for the owner's own command. Returns the verdict, which may be shown from now on."""
        if step not in self.to_judge():
            raise ValueError(f"{step} has no verdict that waits for you")
        if said not in JUDGEMENTS:
            raise ValueError(f"say one of: {', '.join(JUDGEMENTS)}")
        verdict = self.verdicts()[step]
        self.store.history.add(
            Outcome(of=verdict.entry, ended=said, failed=said == "wrong", confirmed_by="owner")
        )
        return self.verdicts()[step]

    def change(self, step: str) -> str:
        """The command that shows what a step changed. Empty if it is not built."""
        names = [name for name, _, text in self.snapshots.commits() if read(text).step == step]
        where = self.folder / "record" / "record.git"
        return f"git --git-dir='{where}' show {names[-1]}" if names else ""

    def status(self) -> Status:
        plan, clock = self.plan().named(), Clock(self.folder)
        unsigned = {name for name, _ in self.unsigned()}
        built = self._built()
        verdicts = self.verdicts()
        steps = []
        for id, step in plan.items():
            how = "built" if id in built else "not built"
            said = verdicts.get(id)
            if id in unsigned:
                how += ", waiting for you to approve it"
            elif said and not said.owner:
                # The owner judges first. A verdict that is seen before can no longer be checked.
                how += ", waiting for you to judge it. The verifier's verdict is hidden until then"
            elif said:
                how += f", you said: {said.owner}. The verifier says: {said.state}"
                how += f"\n      Older tests: {said.older}" if said.older else ""
            steps.append((id, step.goal, how))
        judged = [one for id, one in verdicts.items() if one.owner and id in plan]
        passed = [one for one in judged if one.state == "done"]
        proven = sum(one.owner == "right" for one in passed)
        questions = tuple(self.questions())
        summary = Summary(
            len(plan), len(built & set(plan)), len(self.to_judge()),
            len(passed), proven, len(judged) - proven, len(questions),
        )  # fmt: skip
        return Status(
            tuple(steps),
            self.running(),
            self.button.pressed(),
            clock.today() / 60,
            sum(clock.days.values()) / 60,
            self._last.read_text() if self._last.exists() else "",
            questions,
            summary,
        )


def told(ended: Ended) -> str:
    """How a run ended, in plain words."""
    words: dict[str, str] = {
        "steps_done": "every step is built",
        "needs_owner": "it needs you",
        "stuck": "it is stuck on a step",
        "blocked": "a change was blocked by the charter",
        "finished": "finished",
        "no_better": "another try gave nothing better",
    }
    return words[ended.outcome] + (f":\n{ended.question}" if ended.question else "")
