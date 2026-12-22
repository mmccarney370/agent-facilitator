"""Every order of the owner's answers and the tool's tries, up to a fixed number of events.

The second version missed its bar because of an order that nobody had written down. So here code
writes them all: from each start, every event that can really happen at that point, one after the
other. What can happen is decided by the bookkeeping in `projects.py`, not by the code under test.

After each order the true record must raise no problem and the next action must be the true one.
Then work that nobody asked for is added, and that must raise one.
"""

from __future__ import annotations

import copy
import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field

from projects import Project

from facilitator.core.record import check, derive

# Step A is unproven in each of them. They differ in what stands around it.
PRACTICE_STARTS = {"alone": "yes A, unproven A, no B, no C, no D, pass ?A"}


@dataclass
class Orders:
    right: Counter[int] = field(default_factory=Counter)  # By the number of events.
    ends: Counter[str] = field(default_factory=Counter)  # By the true next action.
    refused: Counter[str] = field(default_factory=Counter)
    wrong: list[tuple[str, str]] = field(default_factory=list)
    repeated: int = 0  # With two or more full passes on the last commit.


def can_follow(project: Project) -> Iterator[str]:
    """What the owner may say now, and what the tool would do now. Only about step A."""
    state, action = project._status("A"), project.action()
    if project.record()["full_pass"] and state == "unproven":
        yield from ("accept A", "retry A")  # Also as a second answer, before the tool acts.
    if state in ("done", "unproven", "failing", "outdated", "approved"):
        yield "no A"
    if state == "waiting" or state.startswith("withdrawn"):
        yield "yes A"
    if state.endswith("undecided"):
        yield from ("keep A", "drop A")
    if state in ("unproven", "waiting"):
        yield "text A"
    if state == "unproven" and project.signed:
        yield "charter"
    if not project.signed:
        yield "yes charter"
    if action == "try again on A":
        yield from ("tried A", "done A")
    elif action in ("work on A", "fix A"):
        yield from ("done A", "unproven A")
    elif action == "remove the code of A":
        yield "remove A"
    elif action.startswith("check everything"):
        ready = "A" in project._live()
        yield from ("pass", "pass ?A", "pass -A") if ready else ("pass",)


def _look(project: Project, events: list[str], found: Orders) -> None:
    where = ", ".join(events)
    record, action = project.record(), project.action()
    said = check(json.dumps(record), project.now, action)
    if action != "finished" and not check(json.dumps(record), project.now, "finished"):
        said.append("it may say finished, and it is not")
    if said:
        found.wrong.append((where, "; ".join(said)))
    else:
        found.right[len(events)] += 1
    found.ends[action] += 1
    last = project.now.commits[-1].name
    found.repeated += sum(one.commit == last for one in project.now.passes.values()) > 1


def _refuse(project: Project, events: list[str], found: Orders) -> None:
    """A second commit of A that nobody asked for, or one that does not prove it."""
    if project._status("A") not in ("done", "unproven") or not project.signed:
        return
    answers = [say for (id, _), said in project.answers.items() if id == "A" for say in said]
    asked = "retry" in answers
    if asked and project.action() != "try again on A":
        return  # An older answer may still allow it. See the README.
    kind = "unproven" if asked else "done"
    name = "a try that did not prove it" if asked else "another commit that nobody asked for"
    after = copy.deepcopy(project)
    after.apply(f"{kind} A")
    problems = derive(after.now)[1]
    if problems:
        found.refused[name] += 1
    else:
        found.wrong.append((", ".join([*events, f"{kind} A"]), f"no problem: {name}"))


def orders(start: str, most: int) -> Orders:
    found = Orders()
    first = Project("orders")
    for event in start.split(", "):
        first.apply(event)

    def go_on(project: Project, events: list[str]) -> None:
        _look(project, events, found)
        _refuse(project, events, found)
        if len(events) == most:
            return
        for event in dict.fromkeys(can_follow(project)):
            after = copy.deepcopy(project)
            after.apply(event)
            go_on(after, [*events, event])

    go_on(first, [])
    return found
