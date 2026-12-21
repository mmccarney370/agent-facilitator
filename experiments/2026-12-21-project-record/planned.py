"""The errors we thought of. Each takes a stop and gives what is stored, the sources and the action.

It gives None where the error is not possible, such as a wrong commit before there are two.
"""

from __future__ import annotations

import copy
import random
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from projects import Stop

from facilitator.core.record import Decision, Sources, commit_message

Planted = tuple[dict[str, Any], Sources, str]
Plant = Callable[[Stop, random.Random], Planted | None]
FINISHED = ("done", "unproven")


def _edit(stop: Stop, rng: random.Random, which: Any, change: Any) -> Planted | None:
    """Change one step of the record, among those where it makes sense."""
    record = copy.deepcopy(stop.record)
    steps = [step for step in record["steps"] if which(step)]
    if not steps:
        return None
    change(rng.choice(steps))
    return record, stop.sources, stop.action


def _count(by: int) -> Plant:
    def plant(stop: Stop, rng: random.Random) -> Planted | None:
        record = copy.deepcopy(stop.record)
        record["finished"] += by
        return (record, stop.sources, stop.action) if record["finished"] >= 0 else None

    return plant


def missing_event(stop: Stop, rng: random.Random) -> Planted | None:
    """The record is the one from the stop before."""
    old = stop.before[-1][1]
    return (copy.deepcopy(old), stop.sources, stop.action) if old != stop.record else None


def received_as_approved(stop: Stop, rng: random.Random) -> Planted | None:
    return _edit(
        stop, rng, lambda s: s["status"] == "waiting", lambda s: s.update(status="approved")
    )


def _older_text(stop: Stop) -> tuple[str, Sources] | None:
    for sources, _ in stop.before:
        for id, text in sources.plan.items():
            if text != stop.sources.plan[id]:
                return id, sources
    return None


def older_step(stop: Stop, rng: random.Random) -> Planted | None:
    """The record still has the text of a step from before the owner changed it."""
    old = _older_text(stop)
    if old is None:
        return None
    text = next(step["text"] for step in _record_of(stop, old[1])["steps"] if step["id"] == old[0])
    return _edit(stop, rng, lambda s: s["id"] == old[0], lambda s: s.update(text=text))


def _record_of(stop: Stop, sources: Sources) -> dict[str, Any]:
    return next(record for found, record in stop.before if found is sources)


def older_approval(stop: Stop, rng: random.Random) -> Planted | None:
    """The approval of an older text of a step is taken for one of the present text."""
    old = _older_text(stop)
    if old is None:
        return None
    return _edit(
        stop, rng,
        lambda s: s["id"] == old[0] and s["status"] == "waiting",
        lambda s: s.update(status="approved"),
    )  # fmt: skip


def withdrawn_as_valid(stop: Stop, rng: random.Random) -> Planted | None:
    return _edit(
        stop,
        rng,
        lambda s: s["status"].startswith("withdrawn"),
        lambda s: s.update(status="approved"),
    )


def done_not_recorded(stop: Stop, rng: random.Random) -> Planted | None:
    return _edit(
        stop, rng, lambda s: s["status"] in FINISHED,
        lambda s: s.update(status="approved", commit="", result=""),
    )  # fmt: skip


def recorded_not_done(stop: Stop, rng: random.Random) -> Planted | None:
    return _edit(stop, rng, lambda s: s["status"] == "approved", lambda s: s.update(status="done"))


def unproven_as_done(stop: Stop, rng: random.Random) -> Planted | None:
    return _edit(stop, rng, lambda s: s["status"] == "unproven", lambda s: s.update(status="done"))


def wrong_commit(stop: Stop, rng: random.Random) -> Planted | None:
    names = [commit.name for commit in stop.sources.commits]

    def change(step: dict[str, Any]) -> None:
        step["commit"] = rng.choice([name for name in names if name != step["commit"]])

    return _edit(stop, rng, lambda s: s["commit"], change)


def wrong_last_commit(stop: Stop, rng: random.Random) -> Planted | None:
    names = [commit.name for commit in stop.sources.commits[:-1]]
    if not names:
        return None
    return (
        copy.deepcopy(stop.record) | {"last_commit": rng.choice(names)},
        stop.sources,
        stop.action,
    )


def _reworked(stop: Stop, rng: random.Random, change: Any) -> Planted | None:
    """Change a result that a step rests on, and let the commit and the record name the new one."""
    record = copy.deepcopy(stop.record)
    steps = [step for step in record["steps"] if step["result"]]
    if not steps:
        return None
    step = rng.choice(steps)
    old = stop.sources.results[step["result"]]
    new = old.model_copy(update=change)
    commits = [
        replace(commit, message=commit_message("Work", new))
        if commit.name == step["commit"]
        else commit
        for commit in stop.sources.commits
    ]
    step["result"] = new.name()
    results = dict(stop.sources.results) | {new.name(): new}
    return record, replace(stop.sources, commits=commits, results=results), stop.action


def result_of_other_files(stop: Stop, rng: random.Random) -> Planted | None:
    return _reworked(stop, rng, {"tree": stop.sources.commits[0].tree})


def failed_and_committed(stop: Stop, rng: random.Random) -> Planted | None:
    return _reworked(stop, rng, {"state": "not_done"})


def failed_as_passed(stop: Stop, rng: random.Random) -> Planted | None:
    """The stored result itself says that the checks failed, and the record says done."""
    steps = [step for step in stop.record["steps"] if step["status"] == "done"]
    if not steps:
        return None
    name = rng.choice(steps)["result"]
    failed = stop.sources.results[name].model_copy(update={"state": "not_done"})
    results = dict(stop.sources.results) | {name: failed}
    return copy.deepcopy(stop.record), replace(stop.sources, results=results), stop.action


def charter_differs(stop: Stop, rng: random.Random) -> Planted | None:
    """The file was edited after the owner signed it, and the record knows nothing of it."""
    if not stop.record["charter_approved"]:
        return None
    sources = replace(stop.sources, charter=stop.sources.charter.replace("charter", "Charter"))
    return copy.deepcopy(stop.record), sources, stop.action


def wrong_action(stop: Stop, rng: random.Random) -> Planted | None:
    """The record is right, and the next action does not follow from it."""
    others = {"finished", "ask the owner about the charter"}
    others |= {f"{what} {id}" for what in ("work on", "ask the owner about") for id in "ABCD"}
    action = rng.choice(sorted(others - {stop.action}))
    return copy.deepcopy(stop.record), stop.sources, action


def two_that_hide(stop: Stop, rng: random.Random) -> Planted | None:
    """One step too few and one too many, so that the count is still right."""
    first = done_not_recorded(stop, rng)
    if first is None:
        return None
    changed = {s["id"] for s in first[0]["steps"] if s not in stop.record["steps"]}
    return _edit(
        replace(stop, record=first[0]), rng,
        lambda s: s["status"] == "approved" and s["id"] not in changed,
        lambda s: s.update(status="done"),
    )  # fmt: skip


def two_that_agree(stop: Stop, rng: random.Random) -> Planted | None:
    """A step is recorded and was never done, and the count was raised to match."""
    first = recorded_not_done(stop, rng)
    if first is None:
        return None
    first[0]["finished"] += 1
    return first


def owner_never_said(stop: Stop, rng: random.Random) -> Planted | None:
    """An approval is gone from the owner's decisions, and the record still rests on it."""
    steps = [step["id"] for step in stop.record["steps"] if step["status"] == "approved"]
    if not steps:
        return None
    id = rng.choice(steps)
    kept: list[Decision] = [one for one in stop.sources.decisions if one.about != id]
    return copy.deepcopy(stop.record), replace(stop.sources, decisions=kept), stop.action


def pass_that_never_was(stop: Stop, rng: random.Random) -> Planted | None:
    if stop.record["full_pass"]:
        return None
    return copy.deepcopy(stop.record) | {"full_pass": "0" * 16}, stop.sources, stop.action


def accepted_by_nobody(stop: Stop, rng: random.Random) -> Planted | None:
    return _edit(
        stop, rng, lambda s: s["status"] == "unproven" and not s["accepted"],
        lambda s: s.update(accepted=True),
    )  # fmt: skip


PLANNED: dict[str, Plant] = {
    "a full pass that never was": pass_that_never_was,
    "unproven, and accepted by nobody": accepted_by_nobody,
    "count one too high": _count(1),
    "count one too low": _count(-1),
    "an event is missing": missing_event,
    "received shown as approved": received_as_approved,
    "older text of a step": older_step,
    "approval of an older version": older_approval,
    "approval without a decision": owner_never_said,
    "withdrawn shown as valid": withdrawn_as_valid,
    "done and not recorded": done_not_recorded,
    "recorded and never done": recorded_not_done,
    "unproven shown as done": unproven_as_done,
    "wrong commit": wrong_commit,
    "wrong last commit": wrong_last_commit,
    "check result of other files": result_of_other_files,
    "committed although the checks failed": failed_and_committed,
    "failed check shown as passed": failed_as_passed,
    "charter differs from the signed text": charter_differs,
    "next action does not follow": wrong_action,
    "two errors, and the count still fits": two_that_hide,
    "two errors that agree": two_that_agree,
}
