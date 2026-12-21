import json
import multiprocessing
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from facilitator.core.history import (
    START,
    Answer,
    Broken,
    Choice,
    History,
    Outcome,
    OwnerSaid,
    anchored,
    anchors,
    recorded,
)
from facilitator.core.record import Decision
from facilitator.verify.reviewer import NoAnswer

YES = OwnerSaid(decision=Decision(about="S1", digest="a" * 16, says="approve"))
NO = OwnerSaid(decision=Decision(about="S1", digest="a" * 16, says="withdraw"))
GO = Choice(state={"step": "S1"}, options=("go on", "stop"), chose="go on", by="rules")


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "deep" / "history.jsonl"


def test_it_keeps_everything_in_order_and_private(path: Path) -> None:
    history = History(path)
    assert (history.read(), history.head()) == ([], START)
    assert [history.add(body) for body in (YES, GO, NO)] == [1, 2, 3]
    assert [entry.body for entry in history.read()] == [YES, GO, NO]
    assert history.decisions() == [YES.decision, NO.decision]
    assert path.stat().st_mode & 0o777 == 0o600


def lines(path: Path) -> list[str]:
    return path.read_text().splitlines(keepends=True)


@pytest.mark.parametrize("change", ["removed", "edited", "swapped", "repeated", "cut short"])
def test_a_change_anywhere_before_the_end_is_found(path: Path, change: str) -> None:
    history = History(path)
    # The first is replaced by the third, so the project's record looks the same without it.
    for body in (NO, YES, NO, GO):
        history.add(body)
    rows = lines(path)
    if change == "removed":
        rows.pop(0)
    elif change == "edited":
        rows[0] = rows[0].replace("withdraw", "approve")
    elif change == "swapped":
        rows[0], rows[1] = rows[1], rows[0]
    elif change == "repeated":
        rows.insert(1, rows[0])
    else:
        rows[-1] = rows[-1][:-9]
    path.write_text("".join(rows))
    with pytest.raises(Broken):
        history.read()
    with pytest.raises(Broken):
        history.add(YES)  # Nothing is built on a history that does not hold.
    assert lines(path) == rows


def test_entries_cut_off_the_end_are_found_by_a_digest_kept_elsewhere(path: Path) -> None:
    history = History(path)
    history.add(YES)
    first = history.head()
    history.add(NO)
    seen = [first, history.head()]
    assert len(history.read(seen)) == 2
    path.write_text(lines(path)[0])
    assert len(history.read([first])) == 1  # The chain alone cannot show it.
    with pytest.raises(Broken, match="gone"):
        history.read(seen)
    path.unlink()
    with pytest.raises(Broken, match="gone"):
        history.read(seen)


def test_an_outcome_needs_a_choice_and_somebody_else_to_confirm_it(path: Path) -> None:
    history = History(path)
    history.add(YES)
    number = history.add(GO)
    for of, by in ((1, "owner"), (9, "owner"), (number, "rules")):
        with pytest.raises(Broken):
            history.add(Outcome(of=of, ended="done", failed=False, confirmed_by=by))
    history.add(Outcome(of=number, ended="stuck", failed=True, confirmed_by="owner"))
    with pytest.raises(Broken):
        history.add(GO.model_copy(update={"answers": (1,)}))
    assert len(history.read()) == 3


def test_text_that_looks_like_an_entry_stays_text(path: Path) -> None:
    history = History(path)
    prompt = "one\n" + json.dumps({"number": 2}) + "\n\u2028\r\n\x00 é"
    history.add(Answer(purpose="p", model="m", settings={}, prompt=prompt, seed=1, answer="\n"))
    history.add(YES)
    first = history.read()[0].body
    assert isinstance(first, Answer)
    assert first.prompt == prompt


async def test_every_question_to_a_model_is_kept_also_the_failed_ones(path: Path) -> None:
    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        if seed:
            raise NoAnswer("nothing usable")
        return {"yes": True}

    history = History(path)
    kept = recorded(ask, history, "check writer", "a-model", {"think": True})
    assert await kept("Is it?", {}, 0) == {"yes": True}
    with pytest.raises(NoAnswer):
        await kept("Is it?", {}, 1)
    good, bad = (entry.body for entry in history.read())
    assert isinstance(good, Answer)
    assert isinstance(bad, Answer)
    assert (good.answer, good.error) == ({"yes": True}, "")
    assert "nothing usable" in bad.error


def _add_some(path: Path) -> None:
    for _ in range(10):
        History(path).add(GO)


def test_two_programs_can_write_at_once(path: Path) -> None:
    others = [
        multiprocessing.get_context("spawn").Process(target=_add_some, args=(path,))
        for _ in range(3)
    ]
    for other in others:
        other.start()
    for other in others:
        other.join()
    assert len(History(path).read()) == 30


def test_a_goal_cannot_pass_for_a_digest(path: Path) -> None:
    history = History(path)
    history.add(YES)
    goal = f"Do it\n\nHistory: {'f' * 64}"
    assert anchors([anchored(goal, history), "Starting point"]) == {history.head()}


def test_a_decision_must_be_one_that_exists() -> None:
    with pytest.raises(ValidationError):
        Decision.model_validate({"about": "S1", "digest": "a", "says": "maybe"})
