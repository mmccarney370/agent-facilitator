"""The plan that the owner signs: its steps under names that stay theirs, and what has changed.

- **A step's name depends neither on its place nor on its words.** A new step gets a number that no
  step of this project ever had. What was built, judged and signed belongs to that name, and to the
  exact version that the owner signed.
- **A plan can come without names,** because the owner writes it by hand. A step gets the name of an
  old one only if the two are the same to the last letter. If it may be an old one that was changed,
  only the owner can say so, and they are asked. Nothing is guessed, not even from the place.
- **All of the plan is signed:** the charter, each step, and `whole`, which holds everything else.
"""

from __future__ import annotations

import difflib
import json
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from facilitator.core.control import Budgets, Limits
from facilitator.policy.charter import Area, Charter
from facilitator.verify.step import Requirement, Step, digest, named
from facilitator.verify.suite import Suite, how

# These steer the agent itself, and could let it allow its own commands.
AGENT_SETTINGS = Area(
    name="the settings and instructions of the coding agent",
    paths=(
        ".claude", "*/.claude", ".codex", "*/.codex", ".mcp.json", "*/.mcp.json",
        "CLAUDE.md", "*/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "*/AGENTS.md",
    ),
)  # fmt: skip
EXAMPLE_ONLY = "It is an example: no model read this idea, and its questions were written by hand."
CHARTER, WHOLE = "charter", "plan"  # Signed like the steps, so no step may be called that.
NEW = "new"
_NUMBERED = re.compile(r"S(\d+)")


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Source(_Part):
    """Where a requirement comes from, if the plan began as an idea in plain words."""

    line: int  # Of the charter that the owner signed.
    says: tuple[str, ...]  # What the owner said that it rests on, each with its place.


class Idea(_Part):
    """The idea that a plan was made from. The owner signed its charter and its steps."""

    name: str = Field(min_length=1)
    charter: str  # The signature.
    scripted: bool = False  # No model read it. Its questions and lines were written by hand.


class PlannedRequirement(_Part):
    text: str = Field(min_length=1)
    example: str = ""
    unchanged: bool = False
    source: Source | None = None


class PlannedStep(_Part):
    goal: str = Field(min_length=1)
    requirements: tuple[PlannedRequirement, ...] = Field(min_length=1)
    may_change: tuple[str, ...] = ()  # Areas of the charter that this step may touch.
    # Its name, for good. The tool gives it one if the owner did not.
    id: str = Field(default="", pattern=r"^([A-Za-z][A-Za-z0-9_-]{0,39})?$")

    def called(self, id: str) -> Step:
        """The step as it is signed and built under this name."""
        return Step(
            self.goal,
            tuple(
                Requirement(f"R{number}", item.text, item.unchanged, item.example)
                for number, item in enumerate(self.requirements, 1)
            ),
            self.may_change,
            id,
        )


def _can_be_run(command: tuple[str, ...]) -> tuple[str, ...]:
    how(command)
    return command


class Tests(_Part):
    # Only with unittest, pytest or one script: we have to see which tests ran.
    command: Annotated[tuple[str, ...], AfterValidator(_can_be_run)] = Field(min_length=1)
    files: tuple[str, ...] = Suite.files  # type: ignore[assignment]
    seconds: float = Field(default=300, gt=0)


class Longest(_Part):
    """In minutes."""

    step: float = Field(default=180, gt=0)
    day: float = Field(default=480, gt=0)
    whole: float = Field(default=2400, gt=0)

    def budgets(self) -> Budgets:
        return Budgets(self.step, self.day, self.whole)


class Minutes(Longest):
    """How long the agent may work, and apart from that how long our own checks may take."""

    checks: Longest = Field(default_factory=Longest)

    def limits(self) -> Limits:
        return Limits(self.budgets(), self.checks.budgets())


class Plan(_Part):
    """The file that the owner writes or corrects, and signs."""

    steps: tuple[PlannedStep, ...] = Field(min_length=1)
    charter: Charter = Charter()
    tests: Tests | None  # Has to be said, even if there are none.
    minutes: Minutes = Field(default_factory=Minutes)
    idea: Idea | None = None

    @model_validator(mode="after")
    def _names(self) -> Self:
        ids = [step.id for step in self.steps if step.id]
        if len(set(ids)) < len(ids):
            raise ValueError("two steps have the same id")
        if taken := {CHARTER, WHOLE, NEW} & set(ids):
            raise ValueError(f"no step can be called {min(taken)}")
        return self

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
        return named([step.called(step.id) for step in self.steps])

    def sources(self, id: str) -> tuple[Source | None, ...]:
        """Where each requirement of this step comes from."""
        step = next(step for step in self.steps if step.id == id)
        return tuple(one.source for one in step.requirements)

    def with_names(self, names: Sequence[str]) -> Plan:
        steps = [
            step.model_copy(update={"id": id})
            for step, id in zip(self.steps, names, strict=True)
        ]  # fmt: skip
        return self.model_copy(update={"steps": tuple(steps)})


# --- Which step is which. ---


@dataclass(frozen=True)
class Unclear:
    """A step that may be one of the old ones, changed. Only the owner can say."""

    place: int  # In the new plan, from 1.
    goal: str
    may_be: tuple[str, ...]


class WhichStep(Exception):
    """The plan was not taken, because it is not clear which of its steps are old ones."""

    def __init__(self, unclear: Sequence[Unclear]) -> None:
        super().__init__("it is not clear which steps of the plan are old ones")
        self.unclear = tuple(unclear)


def name_steps(
    plan: Plan,
    before: Mapping[str, Collection[str]],
    *,
    gone: Mapping[str, Collection[str]] | None = None,
    taken: Collection[str] = (),
    said: Mapping[int, str] | None = None,
) -> tuple[Plan, list[Unclear]]:
    """The plan with a name for every step, and the steps for which only the owner can say it.

    `before` has the steps that the owner had, in their order, each with the digests of the texts
    that count as this very step. `gone` has those that were left out earlier. `taken` are all names
    that were ever used. `said` is what the owner said about a place: an old name, or "new".
    """
    gone, said = gone or {}, said or {}
    names = [step.id for step in plan.steps]

    def same(place: int, id: str, texts: Mapping[str, Collection[str]]) -> bool:
        return digest(plan.steps[place].called(id).text()) in texts[id]

    if not any(names) and len(names) == len(before):
        if all(same(place, id, before) for place, id in enumerate(before)):
            return plan.with_names([*before]), []
    for place, id in said.items():
        if id != NEW and id not in before and id not in gone:
            raise ValueError(f"there was no step {id}")
        if id != NEW and id in names:
            raise ValueError(f"{id} is another step of this plan already")
        if id != NEW:
            names[place - 1] = id
    new = {place - 1 for place, id in said.items() if id == NEW}
    left = [place for place, id in enumerate(names) if not id and place not in new]
    fits = {
        place: [id for id in before if id not in names and same(place, id, before)]
        for place in left
    }  # fmt: skip
    for place, mine in fits.items():
        near = [other for other in left if set(fits[other]) & set(mine)]
        # As many as there were, and all alike, so none can be told from another by anybody.
        if mine and len(near) == len(mine) and all(fits[other] == mine for other in near):
            names[place] = mine[near.index(place)]
    unclear = list[Unclear]()
    rest = [id for id in before if id not in names]
    for place in left:
        if names[place]:
            continue
        may_be = [*rest, *(id for id in gone if id not in names and same(place, id, gone))]
        if may_be:
            unclear.append(Unclear(place + 1, plan.steps[place].goal, tuple(may_be)))
        else:
            new.add(place)
    used = [int(found[1]) for id in {*taken, *before, *gone, *names}
            if (found := _NUMBERED.fullmatch(id))]  # fmt: skip
    if not unclear:
        for number, place in enumerate(sorted(new), max(used, default=0) + 1):
            names[place] = f"S{number}"
    return plan.with_names(names), unclear


# --- What the owner reads and signs. ---


def whole(plan: Plan, left_out: Collection[str], money: Mapping[str, Any] | None) -> str:
    """Everything in a plan that is neither the charter nor a step."""
    idea = plan.idea and {
        **plan.idea.model_dump(),
        "from": {
            step.id: [one and one.model_dump(mode="json") for one in plan.sources(step.id)]
            for step in plan.steps
        },
    }
    return json.dumps(
        {
            **({"idea": idea} if idea else {}),
            "order": [step.id for step in plan.steps],
            "left out": sorted(left_out),
            "tests": plan.tests.model_dump(mode="json") if plan.tests else None,
            "minutes": plan.minutes.model_dump(mode="json"),
            "money": money,
        },
        sort_keys=True,
    )


def title(name: str) -> str:
    return "the plan as a whole" if name == WHOLE else name


def _lines(name: str, text: str, goals: Mapping[str, str]) -> list[str]:
    """A signed text laid out to be read, one thing on each line. Nothing is left out."""
    found = json.loads(text)
    if name == CHARTER:
        return json.dumps(found, indent=2, ensure_ascii=False).splitlines()
    if name != WHOLE:
        # Without the numbers of the requirements: they only count them, and all move on together.
        lines = [f"Goal: {found['goal']}"]
        for item in found["requirements"]:
            lines.append(f"It has to hold: {item['text']}")
            lines += ["  It holds already, and has to stay so."] if item["unchanged"] else []
            lines += [f"  Example: {line}" for line in item["example"].splitlines()]
        return lines + [f"It may change: {area}" for area in found["approved"]]
    tests, minutes, money = found["tests"], found["minutes"], found["money"]
    idea, lines = found.get("idea"), list[str]()
    if idea:
        lines.append(f"Made from your idea: {idea['name']}, charter {idea['charter'][:16]}")
        lines += [EXAMPLE_ONLY] if idea["scripted"] else []
    for id in found["order"]:
        lines.append(f"Step {id}: {goals.get(id, '')}".rstrip(": "))
        for one in idea["from"].get(id, ()) if idea else ():
            if one:
                lines.append(f"  {id} has line {one['line']} of your charter")
                lines += [f"    {said}" for said in one["says"]]
    lines += [f"No longer in the plan: {id}" for id in found["left out"]]
    if tests:
        lines += [
            f"The project's own tests: {' '.join(tests['command'])}",
            f"Protected as tests: {', '.join(tests['files'])}",
            f"Longest time for the tests: {tests['seconds']:g} seconds",
        ]
    else:
        lines.append("The project's own tests: none")
    names = {"step": "one step", "day": "one day", "whole": "the whole project"}
    if checks := minutes.get("checks"):
        for who, some in (("the agent", minutes), ("our checks", checks)):
            lines += [f"Longest time of {who} for {name}: {some[key]:g} minutes"
                      for key, name in names.items()]  # fmt: skip
    else:  # Signed before the two were counted apart.
        lines += [f"Longest time of the agent and our checks together, for {name}: "
                  f"{minutes[key]:g} minutes" for key, name in names.items()]  # fmt: skip
    lines.append(
        f"Money: up to ${money['dollars']:.2f} for {money['model']}"
        if money
        else "Money: none. Only models on this computer."
    )
    return lines


def to_read(name: str, text: str, before: str | None, goals: Mapping[str, str]) -> list[str]:
    """What the owner reads before signing: all of it, or only what is different from `before`."""
    now = _lines(name, text, goals)
    if before is None:
        return now
    old = _lines(name, before, goals)
    changed = [one for one in difflib.ndiff(old, now) if one[0] in "+-"]
    if not changed:  # Something that these lines don't show. Never ask for a yes to nothing.
        return ["This was signed in another form. All of it:", *now]
    return changed
