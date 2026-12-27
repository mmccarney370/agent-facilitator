"""Many random changes of a plan, one after the other, each followed by a build."""

import json
import random
from pathlib import Path
from typing import Any

import pytest
from test_build import how, planned, project
from test_changed_plans import built, plan, record_is_whole, signs, step

from facilitator import cli
from facilitator.core.plan import WhichStep

__all__ = ["project"]


class Plans:
    """A plan as its owner changes it. The names of old steps stay in the file, as they do there."""

    def __init__(self, seed: int) -> None:
        self.random, self.letters = random.Random(seed), iter("abcdefghijklmnopqrstuvwxyz")
        self.number, self.gone = 0, set[str]()
        self.steps = [self.new() for _ in range(self.random.randint(2, 4))]

    def next(self) -> int:
        self.number += 1
        return self.number

    def new(self) -> dict[str, Any]:
        return {"name": next(self.letters), "gives": self.next(), "id": None}

    def anywhere(self) -> int:
        return self.random.randint(0, len(self.steps))

    def takes_one(self) -> dict[str, Any]:
        return self.steps.pop(self.random.randrange(len(self.steps)))

    def change(self) -> set[str]:
        """Gives the names of what has to be built after it."""
        new = set[str]()
        for _ in range(self.random.randint(1, 3)):
            match self.random.choice(["move", "remove", "in front", "between", "other words"]):
                case "move":
                    one = self.takes_one()
                    self.steps.insert(self.anywhere(), one)
                case "remove" if len(self.steps) > 1:
                    one = self.takes_one()
                    self.gone |= {one["id"]} - {None}
                    new.discard(one["name"])
                case "in front" | "between" as where:
                    one = self.new()
                    self.steps.insert(0 if where == "in front" else self.anywhere(), one)
                    new.add(one["name"])
                case "other words":
                    one = self.random.choice(self.steps)
                    one["gives"] = self.next()
                    new.add(one["name"])
        return new

    def text(self) -> str:
        return json.dumps(plan(*(
            step(one["name"], one["gives"]) | ({"id": one["id"]} if one["id"] else {})
            for one in self.steps
        )))  # fmt: skip

    def rules(self, names: set[str]) -> list[str]:
        return [f"{s['name']}() gives {s['gives']}" for s in self.steps if s["name"] in names]


@pytest.mark.parametrize("seed", range(24))
async def test_only_what_is_new_or_changed_is_built(project: Path, seed: int) -> None:
    plans = Plans(seed)
    build = planned(project, json.loads(plans.text()))
    todo = {one["name"] for one in plans.steps}
    for turn in range(4):
        if turn:
            todo, build = plans.change(), cli._build(str(project))
            try:
                build.take_plan(plans.text())
            except WhichStep as error:  # Is this new step one that is gone? The owner says no.
                assert all(plans.steps[one.place - 1]["id"] is None for one in error.unclear)
                build.take_plan(plans.text(), {one.place: "new" for one in error.unclear})
            assert todo == set() or build.unsigned()
            signs(build)
        old = {one["id"] for one in plans.steps} | plans.gone
        for mine, there in zip(plans.steps, build.plan().steps, strict=True):
            assert mine["id"] == there.id or (mine["id"] is None and there.id not in old)
            mine["id"] = there.id
        assert await built(build, project) == plans.rules(todo)
        assert all(line.startswith("built") for line in how(build))
        for one in plans.steps:
            rule = f"{one['name']}() gives {one['gives']},"
            assert rule in (build.work / f"{one['name']}.py").read_text()
        waiting = build.to_judge()
        assert {one["id"] for one in plans.steps if one["name"] in todo} <= set(waiting)
        assert len(waiting) == len(set(waiting))
        for id in waiting:
            build.judge(id, plans.random.choice(["right", "wrong"]))
        assert build.to_judge() == []
        record_is_whole(build)
    assert await built(cli._build(str(project)), project) == []
