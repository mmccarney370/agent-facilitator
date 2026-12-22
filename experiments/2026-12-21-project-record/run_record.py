"""Tests whether plain code finds errors in the project's record. See the README.

`practice` uses one project that is never scored. `count` shows how many cases there are, without
running the check. `score` runs it. `again` is the second version, with a third part and twelve
other projects. `third` is the third version, with a fourth part and twelve more.
`fourth` is the fourth version, with twelve more again.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from fourth_projects import HISTORIES as FOURTH
from fourth_projects import STARTS as FOURTH_STARTS
from more_projects import HISTORIES as UNSEEN
from mutate import mutate
from orders import Orders, orders
from planned import PLANNED
from projects import HISTORIES, PRACTICE, stops
from pydantic import TypeAdapter
from resume import CHANGES, LATER_CHANGES, Resumed, resumed
from third_projects import HISTORIES as THIRD
from third_projects import STARTS
from unsupported import Unsupported, unsupported

from facilitator.core.bars import surely_below
from facilitator.core.record import (
    Commit,
    Decision,
    FullPass,
    Result,
    Sources,
    Tried,
    check,
    derive,
    next_action,
)
from facilitator.verify.step import Step

STEP = TypeAdapter(Step)
RANDOM_EACH = 50  # For each project.
LONGEST = 7  # Events in an order, for the fourth part.


@dataclass(frozen=True)
class Case:
    group: str
    kind: str
    project: str
    stop: int
    stored: str
    sources: Sources
    action: str


def as_json(sources: Sources) -> dict[str, Any]:
    return {
        "charter": sources.charter,
        "plan": {id: asdict(step) for id, step in sources.plan.items()},
        "decisions": [one.model_dump(mode="json") for one in sources.decisions],
        "commits": [vars(one) for one in sources.commits],
        "passes": {name: one.model_dump(mode="json") for name, one in sources.passes.items()},
        "results": {name: one.model_dump(mode="json") for name, one in sources.results.items()},
        "tries": [one.model_dump(mode="json") for one in sources.tries],
    }


def from_json(data: dict[str, Any]) -> Sources:
    texts = [data["charter"]]
    texts += [value for one in data["commits"] for value in one.values() if value != ()]
    if not all(isinstance(text, str) for text in texts):
        raise TypeError("not a text")
    return Sources(
        data["charter"],
        {id: STEP.validate_python(step) for id, step in data["plan"].items()},
        [Decision.model_validate(one) for one in data["decisions"]],
        [Commit(**one) for one in data["commits"]],
        {name: Result.model_validate(one) for name, one in data["results"].items()},
        {name: FullPass.model_validate(one) for name, one in data["passes"].items()},
        [Tried.model_validate(one) for one in data["tries"]],
    )


def cases(histories: Mapping[str, str]) -> list[Case]:
    found = []
    every = list(stops(histories))
    for stop in every:
        where = (stop.project, stop.number)
        clean = json.dumps(stop.record)
        found.append(Case("clean", "clean", *where, clean, stop.sources, stop.action))
        for kind, plant in PLANNED.items():
            if planted := plant(stop, random.Random(f"{where} {kind}")):
                record, sources, action = planted
                found.append(Case("planned", kind, *where, json.dumps(record), sources, action))
    for project in histories:
        mine = [stop for stop in every if stop.project == project]
        rng = random.Random(f"random {project}")
        for _ in range(RANDOM_EACH):
            stop = rng.choice(mine)
            where = (project, stop.number)
            record, what = mutate(stop.record, rng)
            found.append(
                Case("random", what, *where, json.dumps(record), stop.sources, stop.action)
            )
            # Not judged: the same kind of change to a source, with the record left as it was.
            while True:
                data, what = mutate(as_json(stop.sources), rng)
                try:
                    changed = from_json(data)
                except (ValueError, TypeError, KeyError, AttributeError):
                    continue  # It cannot even be read, which nobody could overlook.
                if changed != stop.sources:  # A removed default, for example, changes nothing.
                    break
            found.append(
                Case("source", what, *where, json.dumps(stop.record), changed, stop.action)
            )
    return found


def count(found: list[Case]) -> bool:
    enough = True
    for group in ("clean", "planned", "random", "source"):
        some = [case for case in found if case.group == group]
        projects = Counter(case.project for case in some)
        most = max(projects.values()) / len(some)
        print(f"{group}: {len(some)} cases, {len(projects)} projects, at most {most:.0%} from one")
        enough &= len(some) >= 59 and len(projects) >= 10 and most <= 0.1
    kinds = Counter(case.kind for case in found if case.group == "planned")
    print("planned:", ", ".join(f"{kind} {kinds[kind]}" for kind in PLANNED))
    return enough and all(kinds[kind] >= 5 for kind in PLANNED)


def score(found: list[Case]) -> None:
    print("\n| Cases | Found | Of | 95% sure under 1 in 20 missed |\n|---|---|---|---|")
    wrong: list[tuple[Case, str]] = []
    for group in ("planned", "random", "source"):
        some = [case for case in found if case.group == group]
        missed = 0
        for case in some:
            try:
                if not check(case.stored, case.sources, case.action):
                    missed += 1
                    wrong.append((case, "missed"))
            except Exception as error:
                missed += 1
                wrong.append((case, f"crashed: {error!r}"))
        sure = "yes" if surely_below(missed, len(some), 1 / 20) else "NO"
        print(f"| {group} | {len(some) - missed} | {len(some)} | {sure} |")
    clean = [case for case in found if case.group == "clean"]
    alarms = [(case, said) for case in clean if (said := check(*_given(case)))]
    print(f"\nFalse alarms: {len(alarms)} of {len(clean)}")
    for case, said in alarms:
        print(f"- {case.project}, stop {case.stop}: {said}")
    for case, why in wrong:
        print(f"- {why}: {case.group}, {case.kind}, {case.project}, stop {case.stop}")
    judged = [case for case, _ in wrong if case.group != "source"]
    print(f"\nPart 1, the record matches its sources: {'MISSED' if judged or alarms else 'met'}")


def count_second(found: list[Unsupported]) -> bool:
    kinds = Counter(case.kind for case in found)
    projects = Counter(case.stop.project for case in found)
    most = max(projects.values()) / len(found)
    print(
        f"not finished: {len(found)} cases, {len(projects)} projects, at most {most:.0%} from one"
    )
    print("not finished:", ", ".join(f"{kind} {number}" for kind, number in kinds.items()))
    return len(found) >= 59 and len(projects) >= 10 and min(kinds.values()) >= 5 and most <= 0.1


def score_second(found: list[Unsupported], histories: Mapping[str, str]) -> None:
    right: Counter[str] = Counter()
    wrong: list[Any] = []
    for case in found:
        stop = case.stop
        record, problems = derive(stop.sources)
        if stop.action:
            good = not problems and next_action(record) == stop.action
        else:
            good = bool(problems)
        # Somebody says "finished", with a record that is up to date.
        good &= bool(check(json.dumps(stop.record), stop.sources, "finished"))
        right[case.kind] += good
        if not good:
            wrong.append((case.kind, stop.project, next_action(record), problems))
    print("\n| Not finished, because | Noticed | Of |\n|---|---|---|")
    for kind, number in Counter(case.kind for case in found).items():
        print(f"| {kind} | {right[kind]} | {number} |")
    ends = {stop.project: stop for stop in stops(histories)}
    late = [
        name
        for name, stop in ends.items()
        if stop.action != "finished" or check(json.dumps(stop.record), stop.sources, "finished")
    ]
    print(f"\nReally finished, and allowed to say so: {len(ends) - len(late)} of {len(ends)}")
    for row in [*wrong, *late]:
        print("- wrong:", row)
    print(f"\nPart 2, the sources support the claim: {'MISSED' if wrong or late else 'met'}")


def score_fourth(found: dict[str, Orders]) -> None:
    print("\n| Every order from | Orders | Wrong | Unasked commits refused |\n|---|---|---|---|")
    for start, one in found.items():
        print(f"| {start} | {one.right.total()} | {len(one.wrong)} | {one.refused.total()} |")
    for start, one in found.items():
        print(f"{start}: {one.repeated} of them have two or more full passes on the last commit")
        print(f"{start}: by next action {dict(one.ends)}, refused {dict(one.refused)}")
        for row in one.wrong[:50]:
            print("- wrong:", row)
    missed = any(one.wrong for one in found.values())
    print(f"\nPart 4, every order of answers and tries: {'MISSED' if missed else 'met'}")


def score_third(found: list[Resumed], changes: tuple[str, ...]) -> None:
    print("\n| Going on from a kept record | Right | Of |\n|---|---|---|")
    wrong = []
    for kind in ("nothing was changed", *changes):
        some = [case for case in found if case.kind == kind]
        bad = [case for case in some if bool(case.problems) != (kind in changes)]
        wrong += bad
        print(f"| {kind} | {len(some) - len(bad)} | {len(some)} |")
    changed = [case for case in found if case.kind in changes]
    missed = sum(not case.problems for case in changed)
    sure = surely_below(missed, len(changed), 1 / 20)
    print(f"\n95% sure under 1 in 20 changes missed: {'yes' if sure else 'NO'}")
    for case in wrong:
        print("- wrong:", case)
    print(
        f"\nPart 3, a project goes on, and stops if its past was changed: "
        f"{'MISSED' if wrong or not sure else 'met'}"
    )


def _given(case: Case) -> tuple[str, Sources, str]:
    return case.stored, case.sources, case.action


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["practice", "count", "score", "again", "third", "fourth"])
    stage = parser.parse_args().stage
    used = {"practice": PRACTICE, "count": FOURTH, "again": UNSEEN, "third": THIRD}
    used["fourth"] = FOURTH
    histories = used.get(stage, HISTORIES)
    found = cases(histories)
    second = list(unsupported(histories))
    first_enough, second_enough = count(found), count_second(second)
    enough = first_enough and second_enough
    if stage == "count":
        print("enough" if enough else "NOT ENOUGH")
    else:
        if stage != "practice" and not enough:
            raise SystemExit("too few cases for the bar")
        score(found)
        score_second(second, histories)
        if stage != "score":
            with TemporaryDirectory(prefix="facilitator-resume-") as temp:
                changes = CHANGES if stage == "again" else LATER_CHANGES
                score_third(list(resumed(histories, Path(temp), changes)), changes)
        if stage in ("third", "fourth"):
            starts = STARTS if stage == "third" else FOURTH_STARTS
            with ProcessPoolExecutor(3) as pool:
                every = pool.map(orders, starts.values(), [LONGEST] * len(starts))
                score_fourth(dict(zip(starts, every, strict=True)))


if __name__ == "__main__":
    main()
