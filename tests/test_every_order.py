"""Every order of answers, tries and full passes around one step, from the state check.

Its starts were used up when the third and fourth versions were scored, so tests may use them.
"""

import json
import sys
from pathlib import Path

import pytest

EXPERIMENT = Path(__file__).parents[1] / "experiments" / "2026-12-21-project-record"
sys.path.append(str(EXPERIMENT))

from fourth_projects import HISTORIES as FOURTH_PROJECTS  # noqa: E402
from fourth_projects import STARTS as FOURTH  # noqa: E402
from more_projects import HISTORIES as MORE  # noqa: E402
from orders import PRACTICE_STARTS, can_follow, orders  # noqa: E402
from projects import HISTORIES, SHOWN_BY, Project, stops  # noqa: E402
from third_projects import HISTORIES as THIRD  # noqa: E402
from third_projects import STARTS  # noqa: E402

from facilitator.core.record import check, derive, next_action  # noqa: E402

# Seven events, as in the scored run. With six, the fault that made it miss is not found.
MOST = 7


def beginnings() -> list[str]:
    """Each start with each first event, so that the tests can run side by side."""
    found = []
    for start in (PRACTICE_STARTS | STARTS | FOURTH).values():
        project = Project("orders")
        for event in start.split(", "):
            project.apply(event)
        found += [f"{start}, {event}" for event in dict.fromkeys(can_follow(project))]
    return found


@pytest.mark.parametrize("shown_by", ["checks", "opinion"])
@pytest.mark.parametrize("beginning", beginnings())
def test_every_order_gives_the_true_record(
    beginning: str, shown_by: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(SHOWN_BY, "now", shown_by)
    found = orders(beginning, MOST - 1)
    assert found.wrong == []
    assert found.right.total() > 50


@pytest.mark.parametrize("histories", [HISTORIES, MORE, THIRD, FOURTH_PROJECTS])
def test_every_stop_of_the_used_projects(histories: dict[str, str]) -> None:
    # Written before the owner could answer "try again", which this one would need now.
    histories = {name: one for name, one in histories.items() if name != "unproven, then proven"}
    for stop in stops(histories):
        assert check(json.dumps(stop.record), stop.sources, stop.action) == []


def test_an_older_full_pass_does_not_hide_a_newer_failure() -> None:
    project = Project("orders")
    start = "yes A, done A, no B, no C, no D, pass, charter, yes charter, pass, "
    for event in (start + "no A, keep A, pass rules, yes A").split(", "):
        project.apply(event)
    record, problems = derive(project.now)
    assert (record.full_pass, record.rules_broken, problems) == ("", True, [])
    assert next_action(record) == project.action() == "fix what breaks the charter"


def test_all_orders_are_there() -> None:
    assert len(beginnings()) >= 4 * len(PRACTICE_STARTS | STARTS | FOURTH)
