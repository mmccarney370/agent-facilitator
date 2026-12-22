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

from facilitator.core.history import START, History, OwnerSaid
from facilitator.core.record import Decision, Record, Sources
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


def _say(folder: Path, decisions: Sequence[Decision]) -> list[str]:
    """Write the owner's decisions to a real history. Gives the digest after each one."""
    history = History(folder / "history.jsonl")
    digests = [START]
    for one in decisions:
        history.add(OwnerSaid(decision=one))
        digests.append(history.head())
    return digests


def _changed(
    kind: str, kept: Stop, now: Stop, mine: Sequence[Stop], rng: random.Random
) -> tuple[dict[str, Any], Sources, list[Decision]] | None:
    """What differs in the kept point, the sources now and the owner's decisions now."""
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
    return point, sources, said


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


def _plan(sources: Sources) -> dict[str, Any]:
    return {id: asdict(step) for id, step in sources.plan.items()}


def resumed(histories: Mapping[str, str], folder: Path) -> Iterator[Resumed]:
    """Runs the comparison. The answer is known from how each case was made."""
    by_project: dict[str, list[Stop]] = defaultdict(list)
    for stop in stops(histories):
        by_project[stop.project].append(stop)
    number = 0
    for project, mine in by_project.items():
        rng = random.Random(f"resume {project}")
        for kind, times in (("", WENT_ON_EACH), *((one, CHANGED_EACH) for one in CHANGES)):
            made = tried = 0
            while made < times and tried < 50 * times:
                tried += 1
                first, second = sorted(rng.choices(range(len(mine)), k=2))
                kept, now = mine[first], mine[second]
                change = _changed(kind, kept, now, mine, rng) if kind else None
                if kind and change is None:
                    continue
                made += 1
                number += 1
                store = Store(folder / str(number))
                digests = _say(folder / str(number) / "then", kept.sources.decisions)
                store.keep_record(Record.model_validate(kept.record), kept.sources, digests[-1])
                point, sources, said = change or ({}, now.sources, list(now.sources.decisions))
                # The history goes on from the one that the record was kept with, entry by entry.
                same = said[: len(kept.sources.decisions)] == list(kept.sources.decisions)
                if same:
                    path = folder / str(number) / "then" / "history.jsonl"
                    said = said[len(kept.sources.decisions) :]
                    store.history._path.write_bytes(path.read_bytes() if path.exists() else b"")
                for one in said:
                    store.history.add(OwnerSaid(decision=one))
                if point:
                    file = folder / str(number) / "record" / "record.json"
                    file.write_text(json.dumps(json.loads(file.read_text()) | point))
                yield Resumed(
                    kind or "nothing was changed", project, kept.number, now.number,
                    store.compare(sources),
                )  # fmt: skip
