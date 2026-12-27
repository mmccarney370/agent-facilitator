"""What wrong grades that say "right" could do to the score, on made-up results."""

import itertools
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import lost_checks
import sealed_verifier as v
import wrong_rights as w

RULE = v.RULES[0]
AGENTS, AUTHORS = w.KINDS


def test_the_range_is_the_published_one() -> None:
    said = {(1, 20): "0.1 24.9", (1, 60): "0.0 8.9", (2, 60): "0.4 11.5", (3, 60): "1.0 13.9",
            (0, 20): "0.0 16.8", (20, 20): "83.2 100.0"}  # fmt: skip
    for (hits, cases), text in said.items():
        assert " ".join(f"{100 * end:.1f}" for end in w.between(hits, cases)) == text


@pytest.mark.parametrize("failed", itertools.product(range(5), range(4)))
def test_both_ends_are_what_trying_every_case_gives(failed: tuple[int, int]) -> None:
    pieces = {AGENTS: ["not_done", "unproven", "done", "done"],
              AUTHORS: ["not_done", "not_done", "done"]}  # fmt: skip
    found = {kind: Counter(some) for kind, some in pieces.items()}
    found["wrong"] = Counter(not_done=5, done=1)
    alarms, missed = set(), set()
    for one in itertools.combinations(range(4), failed[0]):
        for two in itertools.combinations(range(3), failed[1]):
            out = [pieces[AGENTS][n] for n in one] + [pieces[AUTHORS][n] for n in two]
            alarms.add(3 - out.count("not_done"))
            missed.add(1 + out.count("done"))
    end = w.ends(found, dict(zip(w.KINDS, failed, strict=True)))
    assert end["alarms"] == (min(alarms), max(alarms))
    assert end["missed"][1] == max(missed)
    # The fewest are what the score has: a wrong grade can only add to the missed ones.
    assert end["missed"][0] == 1 and (end["right"], end["wrong"]) == (
        7 - sum(failed),
        6 + sum(failed),
    )


def test_only_the_small_tasks_count_and_the_authors_answers_stand_apart() -> None:
    key = {
        "a": {"large": False, "correct": True, "source": "qwen"},
        "b": {"large": False, "correct": True, "source": "written"},
        "c": {"large": False, "correct": False, "source": "planted"},
        "d": {"large": True, "correct": True, "source": "written"},
    }
    work = {name: {"states": {RULE: "done"}} for name in key}
    found = w.counted([{"name": "t"}], key, [{"task": "t", "work": work}])
    assert found == {AGENTS: Counter(done=1), AUTHORS: Counter(done=1), "wrong": Counter(done=1)}
    with pytest.raises(SystemExit, match="do not fit"):
        w.counted([{"name": "other"}], key, [{"task": "t", "work": work}])


def test_the_first_line_is_the_score_and_the_others_say_when_a_limit_would_fall() -> None:
    found = {AGENTS: Counter(not_done=3, unproven=33, done=83),
             AUTHORS: Counter(not_done=5, unproven=85, done=210),
             "wrong": Counter(not_done=340, unproven=95, done=8)}  # fmt: skip
    lines = w.told(found, {AGENTS: (38, 1), AUTHORS: (20, 0)})
    assert "0.1% to 13.8%" in lines[0] and "0.0% to 16.8%" in lines[1]
    rows = [line for line in lines if line.count("|") == 6 and "yes" in line]
    assert "| 8 of 419 | yes | 8 of 443 | yes |" in rows[0]
    assert "agents' pieces: 17 | 5 to 8 of 402 | yes | 8 to 25 of 460 | yes, or NO |" in rows[4]
    # None of the authors' was found wrong, so there it is the score itself.
    assert "authors' answers: 0 | 8 of 419 | yes | 8 of 443 | yes |" in rows[2]
    assert len(rows) == 7


def test_what_one_check_found_says_nothing_about_the_other_kind() -> None:
    found = {AGENTS: Counter(done=100), AUTHORS: Counter(done=300), "wrong": Counter(not_done=400)}
    out = "\n".join(w.told(found, {AGENTS: (40, 0), AUTHORS: (20, 2)}))
    assert "of the agents' pieces: 0 |" in out and "of the authors' answers: 30 |" in out
    assert "of both: 30 |" in out


def test_it_refuses_before_the_score(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(lost_checks, "HERE", tmp_path)
    with pytest.raises(SystemExit, match="no score yet"):
        w.main()
