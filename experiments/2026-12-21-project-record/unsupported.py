"""Part 2: the record matches its sources, and yet the project is not finished.

Each case takes a finished project and adds something after which it no longer is. The record is
kept in step with it, and somebody then says "finished".
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Any

from projects import Stop, stops

from facilitator.core.record import commit_message, read_message

AGAIN = "check everything on the last commit"


@dataclass(frozen=True)
class Unsupported:
    kind: str
    stop: Stop  # With the true next action. It is empty where the sources contradict each other.


def _after(name: str, history: str, more: str) -> Stop:
    return list(stops({name: f"{history}, {more}"}))[-1]


def _spoiled(stop: Stop, how: str) -> Stop:
    """Spoil the undo that is the last commit."""
    *earlier, last = stop.sources.commits
    named = read_message(last.message)
    assert named
    results: dict[str, Any] = dict(stop.sources.results)
    if how == "other files":
        # The checks even passed on them.
        result = results[named[1]].model_copy(update={"tree": "e" * 40})
        results[result.name()] = result
        last = replace(last, tree="e" * 40, message=commit_message("Undo", result))
    else:
        undoes = results[named[1]].undoes
        last = replace(last, message=f'Revert "Work"\n\nThis reverts commit {undoes}.')
    sources = replace(stop.sources, commits=[*earlier, last], results=results)
    return replace(stop, sources=sources, action="")


def unsupported(histories: Mapping[str, str]) -> Iterator[Unsupported]:
    for name, history in histories.items():
        end = list(stops({name: history}))[-1]
        live = [s["id"] for s in end.record["steps"] if s["status"] in ("done", "unproven")]
        for id in live[:2]:  # So that no project gives more than a tenth of the cases.
            again = f"text {id}, yes {id}, done {id}"
            others = [other for other in live if other != id]
            added = {
                "later work, not checked again": (again, AGAIN),
                "the charter changed": ("charter, yes charter", AGAIN),
                "the charter changed, and a step fails under it": (
                    f"charter, yes charter, pass -{id}", f"fix {id}",
                ),
                "withdrawn, and its code is in": (
                    f"no {id}", f"ask the owner whether to keep the code of {id}",
                ),
                "reworded and withdrawn, and its code is in": (
                    f"text {id}, no {id}", f"ask the owner whether to keep the code of {id}",
                ),
                "to be removed, and its code is in": (
                    f"no {id}, drop {id}", f"remove the code of {id}",
                ),
                "unproven, and nobody accepted it": (
                    f"charter, yes charter, pass ?{id}",
                    f"ask the owner whether to accept {id} unproven",
                ),
                "accepted unproven, and then the files changed": (
                    f"charter, yes charter, pass ?{id}, accept {id}, {again}, pass ?{id}",
                    f"ask the owner whether to accept {id} unproven",
                ),
                "the rules are broken": (f"{again}, pass rules", "fix what breaks the charter"),
            }  # fmt: skip
            if others:
                broken = others[0]
                added["later work broke another step"] = (
                    f"{again}, pass -{broken}", f"fix {broken}",
                )  # fmt: skip
            for kind, (events, action) in added.items():
                stop = _after(name, history, events)
                # Both were written by hand, so this only shows that they agree with each other.
                assert stop.action == action, (name, kind, stop.action)
                yield Unsupported(kind, stop)
            undone = _after(name, history, f"undo {id}")
            yield Unsupported("an undo that holds other files", _spoiled(undone, "other files"))
            yield Unsupported("an undo that was never checked", _spoiled(undone, "no result"))
