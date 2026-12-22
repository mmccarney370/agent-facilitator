import random

import pytest

from facilitator.core.bars import needed, surely_above, surely_below, watched


@pytest.mark.parametrize(("missed", "enough"), [(0, 59), (1, 93), (2, 124), (3, 153)])
def test_rare_mistakes_take_many_cases_to_prove(missed: int, enough: int) -> None:
    assert surely_below(missed, enough, 1 / 20)
    assert not surely_below(missed, enough - 1, 1 / 20)


@pytest.mark.parametrize(
    ("cases", "rate", "hits"),
    [(50, 0.7, 41), (100, 0.7, 78), (200, 0.7, 152), (59, 0.9, 58), (100, 0.9, 96)],
)
def test_a_share_must_be_clearly_above_the_bar(cases: int, rate: float, hits: int) -> None:
    assert needed(cases, rate) == hits
    assert not surely_above(hits - 1, cases, rate)


def test_what_looks_like_the_bar_may_be_luck() -> None:
    assert not surely_below(2, 40, 1 / 20)
    assert not surely_above(7, 10, 0.7)
    assert needed(5, 0.7) is None  # Even 5 of 5 proves nothing.
    assert not surely_above(0, 0, 0.7)


@pytest.mark.parametrize(("missed", "enough"), [(0, 74), (1, 123), (2, 167), (3, 207)])
def test_watching_a_score_takes_more_cases_than_one_look(missed: int, enough: int) -> None:
    # The misses come first, but their place does not matter.
    assert watched([1] * missed + [0] * (enough - missed), 1 / 20)
    assert not watched([1] * missed + [0] * (enough - missed - 1), 1 / 20)


@pytest.mark.parametrize(("missed", "enough"), [(0, 17), (1, 29), (2, 40), (3, 49)])
def test_a_looser_bar_takes_fewer(missed: int, enough: int) -> None:
    assert watched([1] * missed + [0] * (enough - missed), 1 / 5)
    assert not watched([1] * missed + [0] * (enough - missed - 1), 1 / 5)


def test_looking_after_every_case_does_not_make_a_lucky_pass_likely() -> None:
    rng = random.Random(1)
    runs = [[float(rng.random() < 0.05) for _ in range(300)] for _ in range(1000)]
    assert sum(watched(run, 1 / 20) for run in runs) <= 50

    def looked(run: list[float]) -> bool:
        return any(surely_below(int(sum(run[:n])), n, 1 / 20) for n in range(59, 301, 5))

    assert sum(looked(run) for run in runs[:300]) > 15  # The usual test does.


def test_cases_that_depend_on_each_other_do_not_make_a_lucky_pass_likely() -> None:
    """Misses come in runs here, but the next case is never missed less often than the bar says."""
    rng = random.Random(2)

    def run() -> list[float]:
        misses: list[float] = []
        for _ in range(300):
            again = bool(misses) and misses[-1] == 1
            misses.append(float(rng.random() < (0.6 if again else 0.05)))
        return misses

    assert sum(watched(run(), 1 / 20) for _ in range(1000)) <= 50


def test_an_average_at_the_bar_is_not_enough() -> None:
    """One draw in 20 decides that every case is missed, so 19 in 20 of these pass."""
    assert watched([0] * 300, 1 / 20)
    assert not watched([1] * 300, 1 / 20)


def test_only_shares_are_taken() -> None:
    with pytest.raises(ValueError, match="share"):
        watched([3], 1 / 20)
