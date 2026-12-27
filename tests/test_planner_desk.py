"""One idea on its way: what is kept, who may open it, and what may be signed. Scripted replies."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from test_planner_charter import EXAMPLES, SEVEN, SHARED, run
from test_planner_questions import Model

from facilitator.planner import charter, command, steps
from facilitator.planner.desk import Desk, Draft, Refused, draft_path, only_one, steps_path
from facilitator.planner.scripted import Scripted
from facilitator.planner.talk import Said
from facilitator.verify.reviewer import Ask, NoAnswer

# With an answer that is taken back, a line of the owner's own, one that they choose, a step they
# object to, and a question that they had left open.
WAY = (
    *SHARED, "change 4", "a", "keep 1", "decide 2", "a", "add", "It is red.", "Look at it.",
    "keep 3", "keep 4", "sign", "sign 1", "wrong 2", "Smaller.", "answer 6", "a", "sign", *SEVEN,
    "right 9", "right 17", "leave 23", "sign",
)  # fmt: skip


class Killed(BaseException):
    """Like a computer that is switched off: nothing gets the time to clean up."""


def at_the_charter(folder: Path, name: str = "shared-costs", typed: Any = SHARED) -> Desk:
    script = json.loads((EXAMPLES / f"{name}.json").read_text())
    new = Draft(idea=script["idea"], model="scripted")
    at = Desk.opened(folder / "x.json", Scripted(script["replies"]), new)
    return walked(at, *typed)


def walked(at: Desk, *typed: str) -> Desk:
    words = iter(typed)
    while at.work or at.question:
        if at.work:
            asyncio.run(at.go_on())
        elif at.question:
            at.answer(at.question.id, next(words))
    return at


def saved(folder: Path) -> dict[str, str]:
    return {
        path.name: path.read_text()
        for path in (folder / "ideas").iterdir()
        if path.suffix in (".json", ".txt")
    }


# --- The first questions, while the rest are worked out. ---


def slow(monkeypatch: pytest.MonkeyPatch, title: str) -> threading.Event:
    """The scripted model only goes on at `title` once the event is set."""
    go = threading.Event()

    class Slow(Scripted):
        async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
            if schema["title"] == title:
                assert go.wait(20)
            return await super().__call__(prompt, schema, seed)

    monkeypatch.setattr(command, "Scripted", Slow)
    monkeypatch.setattr(command, "SOON", 0.01)
    return go


def test_the_owner_answers_while_the_model_still_looks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run("shared-costs", tmp_path / "whole", *WAY)
    capsys.readouterr()
    go, typed, seen = slow(monkeypatch, "habit"), list(WAY), list[str]()

    def owner(prompt: str) -> str:
        seen.append(prompt)
        if len(seen) == 1:
            assert "question so far." in capsys.readouterr().out and not go.is_set()
            go.set()  # The rest only comes after the first answer has begun.
        return typed.pop(0)

    assert command.run(EXAMPLES / "shared-costs.json", tmp_path / "parts", owner) == 0
    assert seen[0].startswith("Your answer to question 1")
    assert not typed
    assert saved(tmp_path / "parts") == saved(tmp_path / "whole")


def test_the_rest_is_shown_as_soon_as_it_is_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    script, seen = EXAMPLES / "contradicts-itself.json", list[str]()

    def owner(prompt: str) -> str:
        seen.append(capsys.readouterr().out)
        if len(seen) == 3:
            raise EOFError
        go.set()
        time.sleep(0.5)
        return "a"

    go = slow(monkeypatch, "habit")
    assert command.run(script, tmp_path / "slow", owner) == 0
    # Three questions are there from the start. It doesn't wait until all three are answered.
    assert ["We have looked at the rest" in one for one in seen] == [False, True, False]
    assert "3 questions so far." in seen[0] and "One moment" not in "".join(seen)
    monkeypatch.setattr(command, "SOON", 20)
    seen.clear()
    assert command.run(script, tmp_path / "quick", owner) == 0
    assert "We have looked at the rest" in seen[0]  # Whoever is quick interrupts nobody.


def test_who_answers_faster_than_the_model_is_told_to_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    go = slow(monkeypatch, "habit")
    threading.Timer(0.3, go.set).start()
    run("shared-costs", tmp_path, *WAY)
    assert "We are still looking for more. One moment." in capsys.readouterr().out


def test_other_questions_are_never_put_in_place_of_the_shown_ones(tmp_path: Path) -> None:
    script = json.loads((EXAMPLES / "shared-costs.json").read_text())
    new = Draft(idea=script["idea"], model="scripted")
    at = Desk.opened(tmp_path / "x.json", Scripted(script["replies"]), new)
    asyncio.run(at.go_on())
    before, more = at.draft, at.more()
    assert more is not None
    whole = asyncio.run(more)
    assert at.draft == before  # Working it out changes nothing.
    swapped = whole.model_copy(update={"questions": whole.questions[::-1]})
    for wrong in (swapped, before.batches[0]):
        with pytest.raises(ValueError, match="don't go on"):
            at.take(wrong)
    assert at.question
    at.answer(at.question.id, "a")
    at.take(whole)
    assert [one.question for one in at.draft.answers] == ["Q1"] and at.more() is None
    with pytest.raises(ValueError, match="don't go on"):
        at.take(whole)


# --- What is kept. ---


def test_whoever_stops_anywhere_ends_with_the_same_files(tmp_path: Path) -> None:
    """Stopped at each thing that is asked, one time after the other."""
    run("shared-costs", tmp_path / "whole", *WAY)
    whole = saved(tmp_path / "whole")
    assert "scripted-shared-costs-steps.json" in whole
    left = list(WAY)
    two = {"add"}  # Whoever stops in the middle of these has to begin them again.

    def one_at_a_time(typed: list[str]) -> Callable[[str], str]:
        def owner(prompt: str) -> str:
            if not typed:
                raise EOFError
            return typed.pop(0)

        return owner

    times = 0
    while left:
        many = 3 if left[0] in two else 2 if left[0].startswith(("decide", "wrong")) else 1
        now, left = left[:many], left[many:]
        command.run(EXAMPLES / "shared-costs.json", tmp_path / "parts", one_at_a_time(now))
        times += 1
    assert times == len(WAY) - 4
    assert saved(tmp_path / "parts") == whole


def test_a_crash_while_the_model_works_loses_no_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run("shared-costs", tmp_path / "whole", *WAY)
    many, stop_at, typed = [0], [0], list(WAY)

    class Dying(Scripted):
        async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
            many[0] += 1
            if many[0] == stop_at[0]:
                raise Killed
            return await super().__call__(prompt, schema, seed)

    monkeypatch.setattr(command, "Scripted", Dying)
    crashes = 0
    while True:
        many[0], stop_at[0] = 0, 1 + 3 * crashes  # At a different place each time.
        try:
            command.run(EXAMPLES / "shared-costs.json", tmp_path / "parts", lambda _: typed.pop(0))
            break
        except Killed:
            crashes += 1
            assert crashes < 100
    assert crashes >= 10 and not typed
    assert saved(tmp_path / "parts") == saved(tmp_path / "whole")


def test_the_kept_answers_are_for_the_owner_alone(tmp_path: Path) -> None:
    at = at_the_charter(tmp_path)
    assert draft_path(at.path).stat().st_mode & 0o777 == 0o600
    assert not at.path.exists()  # Nothing is signed, so no charter is there.


def test_beginning_again_deletes_nothing(tmp_path: Path) -> None:
    at = at_the_charter(tmp_path)
    before = draft_path(at.path).read_text()
    new = Draft(idea=at.draft.idea, model="scripted")
    assert Desk.opened(at.path, at.ask, new).resumed
    fresh = Desk.opened(at.path, at.ask, new, again=True)
    assert not fresh.resumed and fresh.work == "reading your idea"
    assert at.path.with_name("x-draft-1.json").read_text() == before
    other = Desk.opened(at.path, at.ask, Draft(idea="Another one.", model="scripted"))
    assert not other.resumed and at.path.with_name("x-draft-2.json").exists()
    draft_path(at.path).write_text("{")
    with pytest.raises(Refused, match="can't be read"):
        Desk.opened(at.path, at.ask, new)
    assert not Desk.opened(at.path, at.ask, new, again=True).resumed
    assert at.path.with_name("x-draft-3.json").read_text() == "{"


# --- One at a time. ---


def test_a_second_program_is_refused_with_the_reason(tmp_path: Path) -> None:
    path = tmp_path / "ideas" / "scripted-shared-costs.json"
    code = (
        "import sys; from pathlib import Path; from facilitator.planner import desk\n"
        "with desk.only_one(Path(sys.argv[1]), 'on the page'):\n"
        "    print('open', flush=True); sys.stdin.read()"
    )
    with subprocess.Popen(
        [sys.executable, "-c", code, str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as other:
        assert other.stdout and other.stdout.readline() == b"open\n"
        with pytest.raises(Refused, match=r"already open on the page, since \d\d:\d\d \(process"):
            with only_one(path, "in a terminal"):
                pass
        assert command.run(EXAMPLES / "shared-costs.json", tmp_path, lambda _: "a") == 1
        other.kill()  # Even then the next one gets in.
    with only_one(path, "in a terminal"):
        pass
    assert not draft_path(path).exists()


# --- A decision for each line that needs one. ---


def test_no_charter_is_signed_with_a_line_undecided(tmp_path: Path) -> None:
    at = at_the_charter(tmp_path)
    assert [one.number for one in at.undecided()] == [1, 2, 3, 4]
    for number in (1, 2, 3):
        at.keep(number)
        with pytest.raises(Refused, match="Your decision is missing for line"):
            at.sign_charter(at.charter.digest())
        with pytest.raises(ValueError, match="Your decision is missing"):
            charter.sign(at.charter)  # The code that signs checks it, whoever asks.
    at.keep(4)
    with pytest.raises(Refused, match="Line 5 doesn't ask for a decision"):
        at.keep(5)
    at.sign_charter(at.charter.digest())
    page = at.path.with_suffix(".txt").read_text()
    assert page.count("You decided: keep it.") == 4 and "PLEASE DECIDE" not in page
    assert charter.DECIDED in page


def test_a_kept_line_that_changes_has_to_be_decided_again(tmp_path: Path) -> None:
    at = at_the_charter(tmp_path)
    at.keep(1)
    now, line = at.charter, at.charter.lines[0]
    assert line not in charter.undecided(now)
    changes: list[dict[str, Any]]
    changes = [{"text": "Another."}, {"example": "Another."}, {"added": ("another",)}]
    for change in changes:
        lines = (line.model_copy(update=change), *now.lines[1:])
        assert charter.undecided(now.model_copy(update={"lines": lines}))[0].number == 1
    ours = charter.open_to(line, now)[0]
    changes = [{"option": 3 - ours.option}, {"reason": "Another."}]
    for change in changes:
        others = tuple(one.model_copy(update=change) if one == ours else one for one in now.ours)
        assert charter.undecided(now.model_copy(update={"ours": others}))[0].number == 1


def test_what_the_owner_chose_waits_until_every_line_is_decided(tmp_path: Path) -> None:
    """So that they wait for the model once, and not after each line."""
    at = at_the_charter(tmp_path)
    kept = at.charter.lines[0].text
    at.keep(1)
    at.choose(2, at.suggestions(2)[0].question.id, "a")
    works: list[str] = [at.work]
    assert [one.number for one in at.undecided()] == [3, 4]
    at.keep(3)
    at.keep(4)
    works.append(at.work)
    assert works == ["", "writing the charter"]
    with pytest.raises(Refused, match="Your decision is missing for line 2"):
        at.sign_charter(at.charter.digest())
    walked(at)
    # Nothing has to be decided twice, and what was kept now counts as the owner's own choice.
    assert not at.undecided() and not at.draft.choices
    by = {one.text: one.group for one in at.charter.lines}
    assert by[kept] == "yours"
    assert any("in either currency" in one for one in by)
    at.sign_charter(at.charter.digest())


def test_the_last_decision_about_a_line_counts(tmp_path: Path) -> None:
    at = at_the_charter(tmp_path)
    id = at.suggestions(2)[0].question.id
    at.choose(2, id, "a")
    at.keep(2)
    assert not at.draft.choices and 2 not in [one.number for one in at.undecided()]
    at.choose(2, id, "My own words.")
    assert at.draft.choices[0].said.words == "My own words." and not at.draft.kept
    assert at.choose(2, id, "later") == ["Then it stays as we suggested."]
    for nothing in ("", "yes", "x"):
        with pytest.raises(Refused):
            at.choose(2, id, nothing)


def test_a_decision_never_takes_the_place_of_another_one(tmp_path: Path) -> None:
    """Their numbers were counted. After one was taken back, the next got a number twice."""
    at = at_the_charter(tmp_path)
    # Found while the charter was drafted, so none of the batches knows them.
    questions = [
        at.suggestions(n)[0].question.model_copy(update={"id": f"U{n}"}) for n in (1, 2, 3)
    ]
    talk = at.talk
    for one in questions[:2]:
        talk = talk.decided_later(one, Said(question=one.id, how="own words", words=one.text))
    last = talk.batches[-1]
    later = tuple(one for one in last.later if one.id != "D1")  # The first one is taken back.
    talk = talk.model_copy(
        update={
            "batches": (*talk.batches[:-1], last.model_copy(update={"later": later})),
            "answers": tuple(one for one in talk.answers if one.question != "D1"),
        }
    )
    one = questions[2]
    talk = talk.decided_later(one, Said(question=one.id, how="own words", words="Third."))
    said = talk.all_said()
    assert said["D2"].words == questions[1].text and said["D3"].words == "Third."


# --- What is signed is what was shown. ---


def test_an_old_page_signs_nothing(tmp_path: Path) -> None:
    at = at_the_charter(tmp_path)
    for number in (1, 2, 3, 4):
        at.keep(number)
    old = at.charter.digest()
    at.add("It is red.", "You look at it.")
    walked(at)
    with pytest.raises(Refused, match="has changed since you read it"):
        at.sign_charter(old)
    assert not at.path.exists()
    at.sign_charter(at.charter.digest())
    walked(at)
    seen = [steps.digest(one, at.charter) for one in at.steps.steps]
    with pytest.raises(Refused, match="Step 2 has changed since you read it"):
        at.sign_step(2, seen[0])
    assert at.sign_step(2, seen[1]) == [1, 3, 4, 5, 6, 7]


def test_a_signed_charter_is_not_changed_behind_the_owners_back(tmp_path: Path) -> None:
    at = at_the_charter(tmp_path)
    for number in (1, 2, 3, 4):
        at.keep(number)
    at.sign_charter(at.charter.digest())
    for act in (
        lambda: at.keep(1), lambda: at.fix(5, "It is red.", ""), lambda: at.add("It is red.", ""),
        lambda: at.suggestions(1), lambda: at.sign_charter(at.charter.digest()),
    ):  # fmt: skip
        with pytest.raises(Refused, match="Go back to it first"):
            act()
    signed = at.path.read_text()
    at.back()
    assert not at.charter.signature and at.path.read_text() == signed
    assert not at.undecided()  # What was decided stays so.


def test_a_plan_without_a_step_is_not_done(tmp_path: Path) -> None:
    at = at_the_charter(tmp_path)
    for number in (1, 2, 3, 4):
        at.keep(number)
    at.sign_charter(at.charter.digest())

    async def silent(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        raise NoAnswer

    at.ask = silent
    walked(at)
    assert at.steps.steps == () and at.stage == "steps"
    with pytest.raises(Refused, match="something is still wrong"):
        at.sign_step(1, "")
    assert not steps_path(at.path).exists()


# --- A case that was open once. ---


def test_a_case_is_not_forgotten_when_the_charter_is_written_again(tmp_path: Path) -> None:
    """Our suggestion had settled it. The next draft is without that suggestion at first."""
    whole = at_the_charter(tmp_path)
    before = {one.text for one in whole.charter.lines}
    whole.add("It is red.", "")
    walked(whole)
    assert whole.change("Q1") == []
    walked(whole, "a")
    assert {one.text for one in whole.charter.lines} == before | {"It is red."}


def test_a_model_that_fails_leaves_everything_as_it_was(tmp_path: Path) -> None:
    at = at_the_charter(tmp_path)
    good, before = at.ask, at.draft

    async def broken(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        raise ConnectionError("the server is gone")

    at.choose(1, at.suggestions(1)[0].question.id, "b")
    for number in (2, 3, 4):
        at.keep(number)
    decided = at.draft
    at.ask = broken
    with pytest.raises(ConnectionError):
        asyncio.run(at.go_on())
    assert at.draft == decided != before
    at.ask = good
    walked(at)
    assert not at.undecided()


def test_only_the_open_question_takes_an_answer(tmp_path: Path) -> None:
    model: Ask = Model({})
    at = Desk.opened(tmp_path / "x.json", model, Draft(idea="A list.", model="scripted"))
    with pytest.raises(Refused, match="not the one that is open"):
        at.answer("Q1", "a")
    with pytest.raises(Refused, match="no charter yet"):
        at.keep(1)


# --- Small things that nobody would notice if they broke. ---


def signed_through(at: Desk) -> Desk:
    """Signed by the test, with every step."""
    for one in at.undecided():
        at.keep(one.number)
    at.sign_charter(at.charter.digest())
    walked(at)
    for step in at.steps.steps:
        if not step.needs:
            at.sign_step(step.number, steps.digest(step, at.charter))
    return at


def test_steps_for_an_older_charter_are_taken_away(tmp_path: Path) -> None:
    run("shared-costs", tmp_path, *WAY)
    path = tmp_path / "ideas" / "scripted-shared-costs.json"
    script = EXAMPLES / "shared-costs.json"
    assert steps_path(path).exists() and steps_path(path).with_suffix(".txt").exists()
    words = iter((*SHARED, "keep 1", "keep 2", "keep 3", "keep 4", "sign", "stop"))
    command.run(script, tmp_path, lambda _: next(words), again=True)
    assert path.exists() and not steps_path(path).exists()
    assert not steps_path(path).with_suffix(".txt").exists()


def test_an_answer_for_another_question_is_refused(tmp_path: Path) -> None:
    """Such as from a page that shows an older question."""
    at = at_the_charter(tmp_path)
    at.change("Q2")
    assert at.question and at.question.id == "Q2"
    with pytest.raises(Refused, match="not the one that is open"):
        at.answer("Q1", "a")
    assert at.question.id == "Q2"


def test_details_are_left_to_us_only_until_an_answer_is_taken_back(tmp_path: Path) -> None:
    at = at_the_charter(tmp_path)
    details = [id for id, one in at.talk.questions().items() if one.detail]
    left = [one.question for one in at.draft.answers if one.how == "details"]
    assert left and set(left) <= set(details)
    at.change(left[0])
    assert at.question and at.question.id == left[0]  # It is asked, and not settled at once.


def test_going_back_keeps_the_steps_that_stay_the_same(tmp_path: Path) -> None:
    at = signed_through(at_the_charter(tmp_path))
    before = steps.unsigned(at.steps, at.charter)
    at.back()
    at.sign_charter(at.charter.digest())
    walked(at)
    assert steps.unsigned(at.steps, at.charter) == before != [1, 2, 3, 4, 5, 6, 7]


def test_the_model_hears_what_is_wrong_with_a_step(tmp_path: Path) -> None:
    at, heard = signed_through(at_the_charter(tmp_path)), list[str]()
    good = at.ask

    async def listening(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        heard.append(prompt)
        return await good(prompt, schema, seed)

    at.ask = listening
    at.wrong(2, "Smaller, please.")
    walked(at)
    assert "Smaller, please." in heard[0]


def test_the_terminal_says_where_it_goes_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    keep = ("keep 1", "keep 2", "keep 3", "keep 4")
    words = iter(SHARED[:3])

    def leaves(prompt: str) -> str:
        if one := next(words, ""):
            return one
        raise EOFError

    command.run(EXAMPLES / "shared-costs.json", tmp_path, leaves)
    assert "goes on where you stopped" not in capsys.readouterr().out
    run("shared-costs", tmp_path, *SHARED[3:], *keep, "sign", "back", "stop")
    said = capsys.readouterr().out
    assert "it goes on where you stopped" in said
    assert "It is from before your last change. The new one isn't signed." in said
