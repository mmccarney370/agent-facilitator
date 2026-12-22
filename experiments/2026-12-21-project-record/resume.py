"""Part 3: a project goes on from a record that was kept earlier.

The record is kept at one stop, and the next run starts at the same stop or a later one. What came
in between is no mistake. A past that was changed is one, whatever came later.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from mutate import mutate
from projects import Stop, stops

from facilitator.core.history import START, History, OwnerSaid, TryEnded
from facilitator.core.record import Decision, Record, Sources, Tried
from facilitator.core.store import Store

WENT_ON_EACH = 40  # For each project.
CHANGED_EACH = 5  # For each project and kind.


@dataclass(frozen=True)
class Resumed:
    kind: str
    project: str
    kept_at: int
    now_at: int
    problems: list[str]


def _write(history: History, said: Sequence[Decision], tries: Sequence[Tried]) -> str:
    """Write to a real history, and give the digest after the last entry."""
    for one in said:
        history.add(OwnerSaid(decision=one))
    for two in tries:
        history.add(TryEnded(tried=two, ended="no_better"))
    return history.head() if history.read() else START


def really_changed(kept: Stop, record: Any, point: Mapping[str, Any], now: Sources) -> bool:
    """Whether the past that the kept point knows is really another one now.

    In the second version, 19 cases only claimed to be. An entry that was added right after the
    kept point is a newer decision, and not a change to the past.
    """
    old = kept.sources
    if "record" in point and json.loads(point["record"]) != record:
        return True
    if "charter" in point and point["charter"] != old.charter:
        return True
    if "plan" in point and json.loads(point["plan"]) != json.loads(json.dumps(_plan(old))):
        return True
    return (
        list(now.commits[: len(old.commits)]) != list(old.commits)
        or list(now.decisions[: len(old.decisions)]) != list(old.decisions)
        or list(now.tries[: len(old.tries)]) != list(old.tries)
        or any(now.results.get(name) != one for name, one in old.results.items())
        or any(now.passes.get(name) != one for name, one in old.passes.items())
    )


def _changed(
    kind: str, kept: Stop, now: Stop, mine: Sequence[Stop], rng: random.Random
) -> tuple[dict[str, Any], Sources] | None:
    """What differs in the kept point, and the sources now."""
    point: dict[str, Any] = {}
    sources, said = now.sources, list(now.sources.decisions)
    old = kept.sources
    if kind == "the record was changed":
        point["record"] = json.dumps(mutate(kept.record, rng)[0])
    elif kind == "a record from another time":
        others = [one for one in mine if one.record != kept.record]
        point["record"] = json.dumps(rng.choice(others).record)
    elif kind == "the charter it knew was changed":
        point["charter"] = f"{old.charter} And one more thing."
    elif kind == "a step it knew was changed":
        plan = json.loads(json.dumps(_plan(old)))
        plan[rng.choice(sorted(plan))]["goal"] += " And one more thing."
        point["plan"] = json.dumps(plan)
    elif kind == "its last commit is gone":
        name = old.commits[-1].name
        commits = [one for one in sources.commits if one.name != name]
        sources = replace(sources, commits=commits)
    elif kind in ("a check result is gone", "a full pass is gone"):
        results, passes = dict(sources.results), dict(sources.passes)
        names = sorted(old.results if "result" in kind else old.passes)
        if not names:
            return None
        gone = rng.choice(names)
        results.pop(gone, None)
        passes.pop(gone, None)
        sources = replace(sources, results=results, passes=passes)
    elif kind == "a try is gone":
        if not old.tries:
            return None
        tries = list(sources.tries)
        del tries[rng.randrange(len(old.tries))]
        sources = replace(sources, tries=tries)
    else:
        at = rng.randrange(len(old.decisions))
        if kind == "a decision is gone":
            del said[at]
        elif kind == "a decision was added to the past":
            said.insert(at, said[at])
        elif kind == "a decision was changed":
            says = "withdraw" if said[at].says != "withdraw" else "approve"
            said[at] = said[at].model_copy(update={"says": says})
        else:
            raise ValueError(kind)
        sources = replace(sources, decisions=said)
    return point, sources


CHANGES = (
    "the record was changed",
    "a record from another time",
    "the charter it knew was changed",
    "a step it knew was changed",
    "its last commit is gone",
    "a check result is gone",
    "a full pass is gone",
    "a decision is gone",
    "a decision was added to the past",
    "a decision was changed",
)
LATER_CHANGES = (*CHANGES, "a try is gone")  # From the third version on.


def _plan(sources: Sources) -> dict[str, Any]:
    return {id: asdict(step) for id, step in sources.plan.items()}


def resumed(
    histories: Mapping[str, str], folder: Path, changes: Sequence[str] = CHANGES
) -> Iterator[Resumed]:
    """Runs the comparison. The answer is known from how each case was made, and proven first."""
    by_project: dict[str, list[Stop]] = defaultdict(list)
    for stop in stops(histories):
        by_project[stop.project].append(stop)
    number = 0
    for project, mine in by_project.items():
        rng = random.Random(f"resume {project}")
        for kind, times in (("", WENT_ON_EACH), *((one, CHANGED_EACH) for one in changes)):
            made = tried = 0
            while made < times and tried < 50 * times:
                tried += 1
                first, second = sorted(rng.choices(range(len(mine)), k=2))
                kept, now = mine[first], mine[second]
                change = _changed(kind, kept, now, mine, rng) if kind else None
                if kind and change is None:
                    continue
                point, sources = change or ({}, now.sources)
                if really_changed(kept, kept.record, point, sources) != bool(kind):
                    continue  # It is not what it claims to be.
                made += 1
                number += 1
                store = Store(folder / str(number))
                old = kept.sources
                then = _write(store.history, old.decisions, old.tries)
                store.keep_record(Record.model_validate(kept.record), old, then)
                said, tries = list(sources.decisions), list(sources.tries)
                n, m = len(old.decisions), len(old.tries)
                if said[:n] == list(old.decisions) and tries[:m] == list(old.tries):
                    # The history goes on from the one that the record was kept with.
                    said, tries = said[n:], tries[m:]
                else:
                    store.history._path.unlink()
                _write(store.history, said, tries)
                if point:
                    file = folder / str(number) / "record" / "record.json"
                    file.write_text(json.dumps(json.loads(file.read_text()) | point))
                yield Resumed(
                    kind or "nothing was changed", project, kept.number, now.number,
                    store.compare(sources),
                )  # fmt: skip
