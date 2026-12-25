"""The answers taken together, the charter and the command. Every reply is scripted."""

import asyncio
import json
import re
import runpy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from test_planner_questions import BOTH, IDEA, Model, chosen, flat, found, letter, raw

from facilitator import cli
from facilitator.planner import charter, command
from facilitator.planner.answers import WIDTH, answer, page
from facilitator.planner.charter import Charter, NotSigned, draft, load_signed, sign, why_not
from facilitator.planner.questions import MOST, ask_about
from facilitator.planner.scripted import Scripted
from facilitator.planner.second import go_over
from facilitator.planner.talk import LEAVE, Talk

EXAMPLES = Path(__file__).parents[1] / "experiments" / "2026-12-25-planner"
THIS, THAT = "This one.", "That one."


def talk_of(replies: dict[str, Any], *options: str) -> tuple[Talk, Model]:
    """The first batch, answered with these options or words."""
    model = Model(replies)
    first = asyncio.run(ask_about(IDEA, model, "scripted"))
    typed = [
        letter(one, said) if said in one.options else said
        for one, said in zip(first.questions, options, strict=True)
    ]
    return Talk(batches=(first,), answers=chosen(first, *typed)), model


def line(text: str, *sources: tuple[int, str], example: str = "Try it.") -> dict[str, Any]:
    quotes = [{"number": n, "words": words} for n, words in sources]
    return {"text": text, "example": example, "from": quotes}


def drafted(replies: dict[str, Any], *options: str) -> Charter:
    talk, model = talk_of(replies, *options)
    return asyncio.run(draft(talk, model))


TWO = {"vague": found(raw("First?"), raw("Second?"))}


# --- The second batch. ---


def test_there_is_no_second_batch_without_a_reason() -> None:
    talk, model = talk_of(TWO | {"missing": None}, THIS, THAT)
    second = asyncio.run(go_over(talk, model))
    assert not second.questions
    assert model.asked.count("clash") == model.asked.count("opened") == 1
    assert model.asked.count("missing") == 1  # Only a very vague idea gets details there.


def test_answers_that_clash_are_asked_about() -> None:
    clash = raw("Which of the two?", (4, THIS), (5, THAT))
    talk, model = talk_of(TWO | {"clash": found(clash)}, THIS, THAT)
    second = asyncio.run(go_over(talk, model))
    (one,) = second.questions
    assert (one.id, one.kind) == ("Q3", "clash")
    shown = page(second)
    assert 'You answered (question 1): "This one."' in shown
    assert 'You answered (question 2): "That one."' in shown
    assert '4. (we asked: "First?") they answered: This one.' in model.prompts["clash"]


@pytest.mark.parametrize(
    ("kind", "row", "why"),
    [
        ("clash", raw("Which?", *BOTH), "it is not about an answer"),
        ("clash", raw("Which?", (4, THIS)), "two sides"),
        ("opened", raw("And?", (1, "my books")), "it is not about an answer"),
        ("opened", raw("And?", (4, THIS), matters="comfort"), "not important enough"),
    ],
)
def test_a_second_batch_needs_a_good_reason(kind: str, row: dict[str, Any], why: str) -> None:
    talk, model = talk_of(TWO | {kind: found(row)}, THIS, THAT)
    second = asyncio.run(go_over(talk, model))
    assert not second.questions
    assert why in second.thrown_out[0].why


def test_both_batches_together_have_at_most_ten_questions() -> None:
    many = found(*(raw(f"Case {n}?") for n in range(12)))
    opened = found(*(raw(f"New {n}?", (4, THIS)) for n in range(5)))
    talk, model = talk_of({"missing": many, "opened": opened}, *[THIS] * 8)
    second = asyncio.run(go_over(talk, model))
    assert len(talk.batches[0].questions) + len(second.questions) == MOST
    assert len(second.later) == 3
    ids = [
        one.id for batch in (talk.batches[0], second) for one in (*batch.questions, *batch.later)
    ]
    assert len(set(ids)) == len(ids)


def test_contradictions_without_room_come_first_in_the_second_batch_and_then_block() -> None:
    many = found(*(raw(f"Number {n}?", *BOTH) for n in range(12)))
    talk, model = talk_of({"contradiction": many}, *[THIS] * 8)
    first = talk.batches[0]
    assert len(first.waiting) == 4
    assert "which only you can answer" in flat(page(first))
    second = asyncio.run(go_over(talk, model))
    assert [one.kind for one in second.questions] == ["contradiction"] * 2
    whole = Talk(batches=(first, second), answers=answer(second, lambda _: "a", talk.answers))
    result = asyncio.run(draft(whole, model))
    assert sum("There was no room to ask about this" in one for one in why_not(result)) == 2


# --- The charter. ---


def test_each_line_says_where_it_comes_from_and_ours_stand_apart() -> None:
    rows = [
        line("It lists the books.", (1, "a list of my books")),
        line("It does this.", (4, THIS), (1, "my books")),
        line("It does that.", (5, THIS), (1, "my books")),
    ]
    result = drafted(TWO | {"charter": {"lines": rows}}, THIS, "any")
    assert [(one.text, one.group) for one in result.lines] == [
        ("It lists the books.", "yours"), ("It does this.", "yours"),
        ("It does that.", "ours"),  # One suggestion in it is enough.
    ]  # fmt: skip
    shown = flat(charter.page(result))
    assert 'From your sentence 1: "a list of my books"' in shown
    assert 'From your answer to question 1: "This one."' in shown
    assert 'From our suggestion for question 2: "This one."' in shown
    assert shown.index("YOUR WORDS") < shown.index("OUR SUGGESTIONS") < shown.index("It does that")


def test_no_answer_and_no_suggestion_gets_lost() -> None:
    """Also if the model writes no line about it, or none at all."""
    rows = {"vague": found(*(raw(f"Case {n}?", detail=True) for n in range(10)))}
    typed = ["My own words.", THAT, "any", "later", LEAVE, *[THIS] * 3]
    result = drafted(rows, *typed)
    told = {one.text: one.group for one in result.lines}
    assert told["Case 0? My own words."] == "yours"
    assert told["Case 1? That one."] == "yours"
    ours = [text for text, group in told.items() if group == "ours"]
    assert len(ours) == 7  # "any", four details left to us, and two that were never asked.
    assert "We did not ask you" in charter.page(result)
    assert result.left_open == (("Q4", "Case 3?"),)
    assert result.unused == ("1", "2", "3")
    assert charter.page(result).count("NOT CHECKED") == len(result.lines)


@pytest.mark.parametrize(
    ("row", "why"),
    [
        (line("It sends mail.", (1, "send mail")), "not in that place"),
        (line("It sends mail."), "where it comes from"),
        (line("", (1, "my books")), "says nothing"),
        (line("word " * 46, (1, "my books")), "too long"),
        ("It sends mail.", "form"),
    ],
)
def test_a_line_that_the_owner_never_said_is_thrown_out_and_shown(row: Any, why: str) -> None:
    result = drafted({"charter": {"lines": [row]}})
    assert not result.lines
    assert why in result.thrown_out[0].why
    assert "Thrown out:" in charter.page(result)


def test_what_we_added_is_marked() -> None:
    rows = [line("It lists 20 books by title.", (1, "a list of my books"))]
    added = {"lines": [{"number": 1, "words": "by title"}, {"number": 1, "words": "not there"}]}
    result = drafted({"charter": {"lines": rows}, "added": added})
    assert result.lines[0].added == ("20", "by title")  # Code finds numbers by itself.
    assert 'ADDED BY US, you never said it: "20", "by title"' in charter.page(result)


def test_a_sentence_that_an_answer_replaced_does_not_come_back() -> None:
    replies = {
        "contradiction": found(raw("Change it or not?", *BOTH)),
        "charter": {"lines": [
            line("It never changes.", (2, "It must never change")),
            line("It never changes, as you decided.", (2, "It must never change"), (4, THIS)),
        ]},
        # Nothing clashes with a sentence that no longer counts.
        "clash": found(raw("Which?", (3, "every day"), (4, THIS))),
    }  # fmt: skip
    talk, model = talk_of(replies, THIS)
    result = asyncio.run(draft(talk, model))
    assert [one.text for one in result.lines] == ["It never changes, as you decided."]
    assert "your answer to question 1 replaced" in result.thrown_out[0].why
    assert not result.unsettled
    assert "[settled by their answer to Q1]" in model.prompts["charter"]


def test_a_promise_becomes_a_line_with_its_test_only_if_it_was_chosen() -> None:
    row = raw("How?", reason="A thief reads nothing.")
    promise = {"number": 3, "promise": True, "line": "No thief can read it.", "test": "Try it."}
    replies = {"vague": found(row), "promises": {"sentences": [promise]}}
    (one,) = drafted(replies, THIS).lines[1:]
    assert (one.group, one.text, one.example) == ("promise", "No thief can read it.", "Try it.")
    assert len(drafted(replies, THAT).lines) == 1


# --- What can't be signed. ---


def test_only_a_charter_that_fits_together_can_be_signed() -> None:
    good = drafted(TWO, THIS, THAT)
    assert not good.signature
    assert sign(good).signature == good.digest()
    clash = found(raw("Which of the two?", (4, THIS), (5, THAT)))
    for replies, why in (
        ({"clash": clash}, "These don't fit together"),
        ({"clash": None}, "we did not look for: answers that don't fit together"),
        ({"charter": None}, "we did not look for: lines for what you wrote"),
    ):
        bad = drafted(TWO | replies, THIS, THAT)
        assert why in flat(charter.page(bad))
        with pytest.raises(ValueError, match="can't be signed"):
            sign(bad)


def test_a_contradiction_that_is_left_open_blocks_the_signature() -> None:
    result = drafted({"contradiction": found(raw("Change it?", *BOTH))}, "later")
    assert "both can't hold" in why_not(result)[0]


def test_our_own_suggestions_that_do_not_fit_block_it_until_one_is_chosen() -> None:
    unfit = {"clashes": [{"questions": [1, 2], "why": "They don't."}]}
    replies = TWO | {"fit": unfit, "fit again": unfit}
    assert "Our own suggestions don't fit" in why_not(drafted(replies, "any", "any"))[0]
    assert not why_not(drafted(replies, "any", THAT))


def test_a_change_after_signing_is_noticed(tmp_path: Path) -> None:
    path = tmp_path / "ideas" / "one.json"
    charter.save(path, sign(drafted(TWO, THIS, THAT)))
    assert load_signed(path).lines
    path.write_text(path.read_text().replace("That one.", "Another one."))
    with pytest.raises(NotSigned):
        load_signed(path)
    charter.save(path, drafted(TWO, THIS, THAT))
    with pytest.raises(NotSigned):
        load_signed(path)


# --- The command, with a made-up owner. ---


def owner(*typed: str) -> Callable[[str], str]:
    words = iter(typed)
    return lambda _: next(words)


def run(name: str, folder: Path, *typed: str) -> Path:
    assert command.run(EXAMPLES / f"{name}.json", folder, owner(*typed)) == 0
    return folder / "ideas" / f"scripted-{name}.json"


SHARED = ("a", "b", "a", "any", "a", "later", LEAVE)


def test_only_the_word_sign_signs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = run("shared-costs", tmp_path, *SHARED, "", "yes", "y", "stop")
    assert not path.exists()
    assert "Not signed. Nothing was saved." in capsys.readouterr().out
    path = run("shared-costs", tmp_path, *SHARED, "", "sign")
    assert load_signed(path).model == "scripted"
    assert path.with_suffix(".txt").read_text().rstrip().endswith(load_signed(path).signature[:16])


def test_an_answer_can_be_changed_and_a_line_reworded(tmp_path: Path) -> None:
    typed = (*SHARED, "fix 2", "It shows who owes what.", "change 4", "a", "change 77", "fix 88")
    result = load_signed(run("shared-costs", tmp_path, *typed, "fix 1", "", "sign"))
    texts = {one.text: one for one in result.lines}
    assert not texts["It shows who owes what."].sources  # It is kept after another answer changed.
    assert any("in both currencies" in text for text in texts)
    assert not any("one main currency" in text for text in texts)


def test_a_question_that_gets_a_point_by_a_change_is_asked(tmp_path: Path) -> None:
    """With the login there is no password to forget. After the change there is."""
    typed = ["a", "c", "a", "b", "a", "change 1", "b", "b", "sign"]
    result = load_signed(run("contradicts-itself", tmp_path, *typed))
    texts = " ".join(one.text for one in result.lines)
    assert "a second key opens the diary" in texts
    assert "On a new laptop" not in texts  # It was only asked because of the first answer.


def test_the_command_needs_a_person_at_a_terminal(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("facilitator.cli.at_a_terminal", lambda: False)
    assert cli.main(["idea", "--scripted", str(EXAMPLES / "very-vague.json")]) == 1
    assert "must not come from a pipe" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        cli.main(["idea"])  # No real model may be asked yet.


def test_a_file_that_is_no_script_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    path.write_text("[]")
    with pytest.raises(ValueError, match="is no script"):
        command.run(path, tmp_path, owner())


# --- The examples that the owner sees. ---


def test_the_saved_pages_are_the_ones_that_the_code_makes() -> None:
    show = runpy.run_path(str(EXAMPLES / "show.py"))
    for name in show["TYPED"]:
        for file, text in asyncio.run(show["pages"](name)).items():
            assert (EXAMPLES / file).read_text() == text, "run show.py in that folder"
            assert text.startswith("SCRIPTED EXAMPLE. No model has read this idea.")
            assert all(len(one) <= WIDTH for one in text.splitlines())


@pytest.mark.parametrize("name", ["shared-costs", "very-vague", "contradicts-itself"])
def test_every_answer_to_an_example_leads_to_a_charter(name: str) -> None:
    """Each option of each question once. No answer may lead to a crash or get lost."""
    script = json.loads((EXAMPLES / f"{name}.json").read_text())
    ask = Scripted(script["replies"])
    first = asyncio.run(ask_about(script["idea"], ask, "scripted"))
    for turn in range(4):

        def typed(prompt: str, turn: int = turn) -> str:
            number = int(re.findall(r"\d+", prompt)[0])
            return "abcd"[(turn + number) % 2] if turn < 2 else ["any", "my own words"][turn - 2]

        said = answer(first, typed, tell=lambda _: None)
        second = asyncio.run(go_over(Talk(batches=(first,), answers=said), ask))
        said = answer(second, typed, said, lambda _: None)
        talk = Talk(batches=(first, second), answers=said)
        result = asyncio.run(draft(talk, ask))
        named = {quote.source for one in result.lines for quote in one.sources}
        assert {one.source for one in talk.statements() if one.asked} <= named
        assert not why_not(result)
