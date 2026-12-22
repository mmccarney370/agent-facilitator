"""Every order of answers, tries and full passes around one step, from the state check.

Its starts were used up when the third version was scored, so they are free to test with.
"""

import sys
from pathlib import Path

import pytest

EXPERIMENT = Path(__file__).parents[1] / "experiments" / "2026-12-21-project-record"
sys.path.append(str(EXPERIMENT))

from orders import PRACTICE_STARTS, can_follow, orders  # noqa: E402
from projects import Project  # noqa: E402
from third_projects import STARTS  # noqa: E402

# Seven events, as in the scored run. With six, the fault that made it miss is not found.
MOST = 7


def beginnings() -> list[str]:
    """Each start with each first event, so that the tests can run side by side."""
    found = []
    for start in (PRACTICE_STARTS | STARTS).values():
        project = Project("orders")
        for event in start.split(", "):
            project.apply(event)
        found += [f"{start}, {event}" for event in dict.fromkeys(can_follow(project))]
    return found


@pytest.mark.parametrize("beginning", beginnings())
def test_every_order_gives_the_true_record(beginning: str) -> None:
    found = orders(beginning, MOST - 1)
    assert found.wrong == []
    assert found.right.total() > 100


def test_all_orders_are_there() -> None:
    assert len(beginnings()) >= 4 * len(PRACTICE_STARTS | STARTS)
