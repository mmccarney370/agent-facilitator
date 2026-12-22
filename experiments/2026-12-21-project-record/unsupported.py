"""Part 2: the record matches its sources, and yet the project is not finished.

Each case takes a finished project and adds something after which it no longer is. The record is
kept in step with it, and somebody then says "finished".
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Any

from projects import Stop, message, ran, stops

from facilitator.core.message import read

AGAIN = "check everything on the last commit"


@dataclass(frozen=True)
class Unsupported:
    kind: str
    stop: Stop  # With the true next action. It is empty where the sources contradict each other.


def _after(name: str, history: str, more: str) -> Stop:
    return list(stops({name: f"{history}, {more}"}))[-1]


def _swap(
    stop: Stop, action: str, change: dict[str, Any] | None, commit: dict[str, Any] | None = None
) -> Stop:
    """Change the last commit and its result, so that they still fit each other."""
    *earlier, last = stop.sources.commits
    results: dict[str, Any] = dict(stop.sources.results)
    old = results[read(last.message).result]
    if change is None:  # What git writes by itself.
        last = replace(last, message=f'Revert "Work"\n\nThis reverts commit {old.undoes}.')
    else:
        new = old.model_copy(update=change)
        results[new.name()] = new
        last = replace(last, tree=new.tree, message=message("Changed", new), **(commit or {}))
    passes = {k: one for k, one in stop.sources.passes.items() if one.commit != last.name}
    sources = replace(stop.sources, commits=[*earlier, last], results=results, passes=passes)
    return replace(stop, sources=sources, action=action)


def _pass_with(stop: Stop, id: str, action: str, checks: Any) -> Stop:
    """Change what the last full pass ran for one step."""
    *_, (name, one) = stop.sources.passes.items()
    steps = tuple(
        step.model_copy(update={"ran": checks}) if step.step == id else step for step in one.steps
    )
    new = one.model_copy(update={"steps": steps})
    passes = {key: value for key, value in stop.sources.passes.items() if key != name}
    sources = replace(stop.sources, passes=passes | {new.name(): new})
    return replace(stop, sources=sources, action=action)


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
            other_files = {"tree": "e" * 40}  # The checks even passed on them.
            yield Unsupported("an undo that holds other files", _swap(undone, "", other_files))
            yield Unsupported("an undo that was never checked", _swap(undone, "", None))
            if others:
                mine = undone.sources.results[read(undone.sources.commits[-1].message).result]
                bad = {others[0]: {"ran": ran("not_done")}}
                broke = tuple(one.model_copy(update=bad.get(one.step)) for one in mine.others)
                yield Unsupported(
                    "an undo broke another step",
                    _swap(undone, f"fix {others[0]}", {"others": broke}),
                )
            redone = _after(name, history, again)
            yield Unsupported(
                "done, and its own example failed", _swap(redone, "", {"ran": ran("not_done")})
            )
            # The pass repeats the same nothing, so nothing contradicts it.
            nothing = _swap(redone, "", {"ran": ()})
            passed = _after(name, history, f"{again}, pass")
            nothing = replace(
                nothing, sources=replace(nothing.sources, passes=passed.sources.passes)
            )
            ask = f"ask the owner whether to accept {id} unproven"
            yield Unsupported("done, and nothing was checked", _pass_with(nothing, id, ask, ()))
            for kind, few in (
                ("done, and every check by the model is missing", ran("done")[:1]),
                ("done, and only one group of checks", ran("done")[:2]),
            ):
                alone = _swap(redone, "", {"ran": few})
                alone = replace(alone, sources=replace(alone.sources, passes=passed.sources.passes))
                yield Unsupported(kind, _pass_with(alone, id, ask, few))
            crashed = tuple(
                one.model_copy(update={"after": "crashed"}) if one.source == "model" else one
                for one in ran("done")
            )
            alone = _swap(redone, "", {"ran": crashed})
            alone = replace(alone, sources=replace(alone.sources, passes=passed.sources.passes))
            yield Unsupported(
                "done, and every check by the model crashed", _pass_with(alone, id, ask, crashed)
            )
            yield Unsupported(
                "the full pass left out a check", _pass_with(passed, id, "", ran("done")[:1])
            )
            tests = "ask the owner about the project's own tests, which fail"
            *_, (key, one) = passed.sources.passes.items()
            fails = one.model_copy(update={"tests": "failed"})
            passes = {k: v for k, v in passed.sources.passes.items() if k != key}
            sources = replace(passed.sources, passes=passes | {fails.name(): fails})
            yield Unsupported(
                "the project's own tests fail", replace(passed, sources=sources, action=tests)
            )
            gone = _after(name, history, f"no {id}, drop {id}, remove {id}")
            before = gone.sources.commits[-2].tree
            yield Unsupported("a removal that changed nothing", _swap(gone, "", {"tree": before}))
            left = {"left": ("a.py:3: x = 1",)}
            stay = f"ask the owner whether what is left of {id} may stay"
            yield Unsupported("a removal that left some code", _swap(gone, stay, {}, left))
