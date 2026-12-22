"""Starts, stops and goes on with the build of one project, and says where it is.

Everything is kept in the tool's own folder for the project: the plan, the record, the evidence and
the copy that the agent works on. The project's own folder is only read, once, at the start.

Every build is in shadow mode: the verdicts are recorded and change nothing. That stays so until a
verifier has passed its bar on this machine.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from facilitator.agents.turn import Decide
from facilitator.core.control import Budgets, Button, Clock, Halted, controlled
from facilitator.core.coordinator import Ended, run_project
from facilitator.core.history import Choice, OwnerSaid
from facilitator.core.message import read
from facilitator.core.record import Decision
from facilitator.core.session import Prove, StartAgent
from facilitator.core.store import Store, charter_text
from facilitator.policy.charter import Charter
from facilitator.verify.evidence import run_requirement_checks
from facilitator.verify.judge import Judge, Suite
from facilitator.verify.step import Requirement, Step, digest, named
from facilitator.workspace.snapshots import Snapshots, replace_contents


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


class Tests(_Part):
    command: tuple[str, ...] = Field(min_length=1)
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


@dataclass(frozen=True)
class Status:
    steps: tuple[tuple[str, str, str], ...]  # Id, goal, and how it stands.
    running: bool
    pressed: str | None
    minutes_today: float
    minutes: float
    last: str  # How the last run ended.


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
        texts = {"charter": charter_text(plan.charter)}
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

    async def run(
        self,
        project: Path,
        start_agent: StartAgent,
        judge: Callable[[Suite | None], Judge],
        decide: Decide,
        prove: Prove | None = None,
        *,
        every: float = 1,
    ) -> Ended | Halted:
        """Start, or go on from the last commit. It ends when the owner is needed."""
        plan = self.plan()
        if unsigned := self.unsigned():
            raise ValueError(f"not approved yet: {', '.join(name for name, _ in unsigned)}")
        suite = Suite(**plan.tests.model_dump()) if plan.tests else None
        verify = judge(suite)
        if not (self.folder / "record" / "record.git").exists():
            self.snapshots.start(project)
            replace_contents(self.snapshots.verified, self.work)
        elif self._open.exists():  # The last run was cut off in the middle of some work.
            self.snapshots.recover()
            self.snapshots.restore(self.work)
        self._open.touch()
        self.button.release()
        minutes = plan.minutes
        ended = await controlled(
            run_project(
                plan.named(), self.work, self.snapshots, start_agent, verify, decide, self.store,
                run_requirement_checks, suite=verify.suite_passes if suite else None,
                again=verify.again, shadow=True, charter=plan.charter, prove=prove,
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

    def running(self) -> bool:
        try:
            with self.store.only_run():
                return False
        except RuntimeError:
            return True

    def status(self) -> Status:
        plan, clock = self.plan().named(), Clock(self.folder)
        unsigned = {name for name, _ in self.unsigned()}
        started = (self.folder / "record" / "record.git").exists()
        commits = self.snapshots.commits() if started else []
        built = {read(message).step for _, _, message in commits}
        said: dict[str, str] = {}
        for entry in self.store.history.read():
            body = entry.body
            if isinstance(body, Choice) and "verdict" in body.state:
                brief = body.state["brief"]
                about = next((id for id, one in plan.items() if one.brief() == brief), "")
                said[about] = str(body.state["verdict"]["state"]).replace("_", " ")
        steps = []
        for id, step in plan.items():
            how = "built" if id in built else "not built"
            if id in unsigned:
                how += ", waiting for you to approve it"
            elif id in said:
                how += f", the verifier says: {said[id]}"
            steps.append((id, step.goal, how))
        return Status(
            tuple(steps),
            self.running(),
            self.button.pressed(),
            clock.today() / 60,
            sum(clock.days.values()) / 60,
            self._last.read_text() if self._last.exists() else "",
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
