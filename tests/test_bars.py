import pytest

from facilitator.core.bars import needed, surely_above, surely_below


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
