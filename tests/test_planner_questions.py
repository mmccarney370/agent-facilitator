"""The questions about an idea. All replies are scripted: this shows nothing about a real model."""

import asyncio
import json
import random
import runpy
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from facilitator.planner import answers, questions
from facilitator.planner.answers import answer, applies, page, understood
from facilitator.planner.idea import LONGEST, Quote, real, sentences
from facilitator.planner.questions import BASICS, MOST, Batch, Question, ask_about
from facilitator.verify.reviewer import NoAnswer

EXAMPLES = Path(__file__).parents[1] / "experiments" / "2026-12-25-planner-questions"
IDEA = "I want a list of my books. It must never change. I want to change it every day."


class Model:
    """Gives the replies that were written for it. What is not written: it finds nothing."""

    def __init__(self, replies: Mapping[str, Any], idea: str = IDEA) -> None:
        said = {"name": "", "sentence": 1, "words": sentences(idea)[0]}
        self.replies = {"basics": {"basics": [said | {"name": name} for name in BASICS]}, **replies}
        self.asked: list[str] = []
        self.prompts: dict[str, str] = {}

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        title = schema["title"]
        self.asked.append(title)
        self.prompts[title] = prompt
        reply = self.replies.get(title, {next(iter(schema["properties"])): []})
        if reply is None:
            raise NoAnswer("nothing usable")
        assert isinstance(reply, dict)
        return reply


def raw(text: str = "Which one?", *about: tuple[int, str], **more: Any) -> dict[str, Any]:
    quotes = [{"sentence": n, "words": words} for n, words in about or [(1, "my books")]]
    return {
        "question": text, "options": ["This one.", "That one."], "suggested": 1,
        "reason": "It fits what you wrote.", "matters": "wrong", "about": quotes,
    } | more  # fmt: skip


BOTH = ((2, "It must never change"), (3, "change it every day"))


def found(*rows: dict[str, Any]) -> dict[str, Any]:
    return {"questions": list(rows)}


def ask(replies: Mapping[str, Any], idea: str = IDEA) -> Batch:
    return asyncio.run(ask_about(idea, Model(replies, idea), "scripted"))


# --- The idea. ---


def test_an_idea_is_cut_into_sentences_and_no_word_is_lost() -> None:
    idea = (
        "# My idea\nFriends share costs, e.g. Ana\npays 3.33 for Ben. Is that clear? Yes!\n\n"
        "- no full stop\n- (Another one.) And more\n2. a number"
    )
    assert sentences(idea) == (
        "My idea", "Friends share costs, e.g. Ana pays 3.33 for Ben.", "Is that clear?", "Yes!",
        "no full stop", "(Another one.)", "And more", "a number",
    )  # fmt: skip


@pytest.mark.parametrize("nothing", ["", " \n ", "...", "a" * (LONGEST + 1)])
def test_an_empty_or_endless_idea_is_refused(nothing: str) -> None:
    with pytest.raises(ValueError, match="the idea"):
        sentences(nothing)


def test_a_quote_is_only_real_in_its_own_sentence() -> None:
    idea = sentences(IDEA)
    assert real(Quote(sentence=2, words="must NEVER change."), idea)
    for number, words in ((1, "must never change"), (0, "books"), (4, "books"), (1, ""), (1, "?!")):
        assert not real(Quote(sentence=number, words=words), idea)


# --- Contradictions. ---


def test_a_contradiction_comes_first_with_both_sentences() -> None:
    batch = ask({
        "contradiction": found(raw("Change it or not?", *BOTH, matters="comfort")),
        "missing": found(raw("What if there are none?", matters="useless")),
    })  # fmt: skip
    assert [one.kind for one in batch.questions] == ["contradiction", "missing"]
    shown = page(batch)
    assert 'You wrote (2): "It must never change."' in shown
    assert 'You wrote (3): "I want to change it every day."' in shown


def test_a_contradiction_can_be_neither_folded_nor_taken_as_answered() -> None:
    """Otherwise a side would be picked and the owner would not hear of it."""
    model = Model({
        "contradiction": found(raw("Change it or not?", *BOTH)),
        "vague": found(raw("How often does it change?", (3, "every day"))),
        "same": {"groups": [[1, 2]]},
        "said": {"answers": [{"question": 1, "sentence": 3, "words": "I want to change it"}]},
    })  # fmt: skip
    batch = asyncio.run(ask_about(IDEA, model, "scripted"))
    assert [one.text for one in batch.questions] == ["Change it or not?"]
    assert [one.text for one in batch.folded] == ["How often does it change?"]
    two = ask({
        "contradiction": found(raw("One?", *BOTH), raw("Two?", *BOTH)),
        "same": {"groups": [[1, 2]]},
    })  # fmt: skip
    assert len(two.questions) == 2


@pytest.mark.parametrize(
    "fault", [{"options": []}, {"suggested": 9}, {"question": "No question"}, {"reason": ""}]
)
def test_an_unusable_question_about_a_contradiction_is_asked_in_our_words(
    fault: dict[str, Any],
) -> None:
    batch = ask({"contradiction": found(raw("Which?", *BOTH) | fault)})
    (one,) = batch.questions
    assert one.kind == "contradiction"
    assert one.suggested is None
    assert set(one.options) == {'"It must never change"', '"change it every day"'}
    assert "We suggest nothing here." in page(batch)
    # Without a suggestion, "any" would leave it to the tool.
    assert isinstance(understood(one, "any"), str)


def test_a_contradiction_with_words_the_owner_never_wrote_is_thrown_out() -> None:
    made_up = raw("Which?", (1, "my books"), (2, "it must always change"))
    batch = ask({"contradiction": found(made_up)})
    assert not batch.questions
    assert "it quotes words" in batch.thrown_out[0].why


def test_contradictions_beyond_the_tenth_are_named_as_still_open() -> None:
    batch = ask({"contradiction": found(*(raw(f"Number {n}?", *BOTH) for n in range(12)))})
    assert len(batch.questions) == MOST
    assert not batch.later  # Its suggestion would be taken without asking.
    assert len(batch.still_open) == 2
    assert "a contradiction" in page(batch)


# --- What else is asked, and what is not. ---


def test_a_very_vague_idea_gets_only_basic_questions() -> None:
    open_ones = found(*(raw(f"What about {name}?", name=name) for name in BASICS))
    model = Model({"basics": {"basics": []}, "open": open_ones})
    batch = asyncio.run(ask_about(IDEA, model, "scripted"))
    assert model.asked[:3] == ["basics", "open", "contradiction"]
    assert not {"vague", "missing", "habit"} & set(model.asked)
    assert batch.questions[0].basic == "purpose"
    assert {one.basic for one in batch.questions} == set(BASICS)
    assert "Too early to look for" in page(batch)


def test_a_basic_thing_counts_as_said_only_with_real_words() -> None:
    claims = [{"name": name, "sentence": 1, "words": "it is clear"} for name in BASICS]
    batch = ask({"basics": {"basics": claims}, "open": None})
    assert batch.still_open == tuple(BASICS.values())
    assert "no good question for it: who will use it" in page(batch)


def test_more_than_ten_are_listed_with_what_we_would_take() -> None:
    rows = [raw(f"Case {n}?", matters="comfort" if n else "useless") for n in range(13)]
    batch = ask({"missing": found(*rows[1:], rows[0])})
    assert len(batch.questions) == MOST
    assert batch.questions[0].text == "Case 0?"  # What matters most comes first.
    assert len(batch.later) == 3
    assert page(batch).count("We would take: This one.") == 3


def test_what_the_owner_already_wrote_is_not_asked() -> None:
    rows = found(raw("Which books?"), raw("How often?"))

    def said(*claims: tuple[int, int, str]) -> Batch:
        listed = [{"question": q, "sentence": s, "words": w} for q, s, w in claims]
        return ask({"missing": rows, "said": {"answers": listed}})

    batch = said((2, 3, "every day"))
    assert [one.text for one in batch.questions] == ["Which books?"]
    assert batch.answered[0].why == '"every day"'
    # Invented words, the words that raised the question, and numbers that do not exist.
    empty = said((1, 1, "all of them"), (2, 1, "my books"), (9, 3, "day"), (0, 3, "day"))
    assert len(empty.questions) == 2


def test_the_same_decision_is_asked_once_and_the_page_says_so() -> None:
    batch = ask({
        "vague": found(raw("Which shelf?", matters="comfort")),
        "missing": found(raw("On which shelf?")),
        "same": {"groups": [[1, 2, 7], [1], "nonsense"]},
    })  # fmt: skip
    assert [one.text for one in batch.questions] == ["On which shelf?"]
    assert "Which shelf? It is the same decision as question 1." in page(batch).replace(
        "\n    ", " "
    )


@pytest.mark.parametrize("title", ["basics", "contradiction", "vague", "missing", "same", "said"])
def test_a_model_that_gives_no_reply_is_no_sign_that_nothing_is_open(title: str) -> None:
    batch = ask({"habit": found(raw("Your way?")), title: None})
    assert [one.text for one in batch.questions] == ["Your way?"]
    if title != "same":  # Then the owner sees the repeats.
        assert "so we did not look for" in page(batch)
    if title == "contradiction":
        assert "found none" not in page(batch)


# --- What makes a question unusable. ---


@pytest.mark.parametrize(
    ("fault", "why"),
    [
        ({"about": [{"sentence": 1, "words": "my films"}]}, "not in that sentence"),
        ({"about": []}, "which words"),
        ({"options": ["One."]}, "2 to 4"),
        ({"options": ["a", "b", "c", "d", "e"]}, "2 to 4"),
        ({"options": ["Same.", "same"]}, "the same"),
        ({"options": 5}, "none of the options"),
        ({"options": ["This.", "That.", "Other"], "suggested": 3}, "other"),
        ({"suggested": 3}, "none of the options"),
        ({"question": "This? Or that?"}, "single question"),
        ({"question": "word " * 41 + "?"}, "too long"),
        ({"reason": "This one."}, "only repeats"),
        ({"reason": "Because the first option is best."}, "by its place"),
        ({"matters": "a lot"}, "form"),
        ({"about": 5}, "form"),
    ],
)
def test_a_faulty_question_is_thrown_out_and_shown(fault: dict[str, Any], why: str) -> None:
    batch = ask({"vague": found(raw() | fault, raw("A good one?"))})
    assert [one.text for one in batch.questions] == ["A good one?"]
    assert why in batch.thrown_out[0].why
    assert "Thrown out:" in page(batch)


def test_a_faulty_question_can_be_mended_once() -> None:
    model = Model({
        "vague": found(raw("Which?", (1, "my films"))),
        "mend vague": found(raw("Which book?")),
    })  # fmt: skip
    batch = asyncio.run(ask_about(IDEA, model, "scripted"))
    assert [one.text for one in batch.questions] == ["Which book?"]
    assert not batch.thrown_out
    assert "it quotes words that are not in that sentence" in model.prompts["mend vague"]


def test_other_is_no_option_and_the_order_is_mixed() -> None:
    options = ["Best one.", "Next one.", "Last one.", "Something else"]
    batch = ask({"vague": found(raw("Which?", options=options))})
    (one,) = batch.questions
    assert set(one.options) == set(options[:3])
    assert one.suggested is not None
    assert one.options[one.suggested - 1] == "Best one."
    many = ask({
        "vague": found(*(raw(f"Q {n}?", options=[f"yes {n}", f"no {n}"]) for n in range(10)))
    })  # fmt: skip
    assert {one.suggested for one in many.questions} == {1, 2}


# --- A question that depends on another answer. ---


def _conditional(**only_if: Any) -> dict[str, Any]:
    return raw("And then?", only_if=only_if)


def test_a_question_can_depend_on_an_earlier_answer() -> None:
    batch = ask({
        "vague": found(raw("First?", matters="comfort")),
        "missing": found(_conditional(question=1, options=[2]) | {"matters": "useless"}),
    })  # fmt: skip
    first, then = batch.questions
    assert (first.text, then.text) == ("First?", "And then?")  # Even if it matters more.
    assert "(Only if you answer b to question 1.)" in page(batch)
    for typed, asked in (("a", False), ("b", True), ("any", True), ("later", True), ("mine", True)):
        said = understood(first, typed)
        assert not isinstance(said, str)
        assert applies(then, {first.id: said}) is asked


@pytest.mark.parametrize(
    "unclear",
    [
        {"question": 7, "options": [1]}, {"question": 1, "options": [1, 2]},
        {"question": 1, "options": []}, {"question": "1", "options": [1]}, {},
    ],
)  # fmt: skip
def test_an_unclear_condition_means_it_is_always_asked(unclear: dict[str, Any]) -> None:
    batch = ask({"vague": found(raw("First?")), "missing": found(_conditional(**unclear))})
    assert [one.only_if for one in batch.questions] == [None, None]


def test_a_decision_that_is_needed_anyway_loses_its_condition_when_folded() -> None:
    batch = ask({
        "vague": found(raw("First?")),
        "missing": found(
            _conditional(question=1, options=[2]) | {"matters": "useless"}, raw("Then what?")
        ),
        "same": {"groups": [[2, 3]]},
    })  # fmt: skip
    assert {one.text: one.only_if for one in batch.questions} == {"And then?": None, "First?": None}


# --- The answers. ---


def test_only_a_letter_or_own_words_are_an_answer(capsys: pytest.CaptureFixture[str]) -> None:
    batch = ask({"vague": found(raw("One?"), raw("Two?"), raw("Three?"))})
    typed = iter(["", "  ", "yes", "OK", "d", "b)", "12 of them", "later"])
    said = answer(batch, lambda _: next(typed))
    assert [(one.how, one.option) for one in said] == [
        ("option", 2), ("own words", None), ("later", None),
    ]  # fmt: skip
    assert said[0].words == batch.questions[0].options[1]
    assert said[1].words == "12 of them"
    told = capsys.readouterr().out
    assert told.count("Enter is no answer") == 2
    assert told.count("does not say which answer") == 2


def test_a_question_without_a_point_is_skipped_and_recorded() -> None:
    batch = ask({
        "vague": found(raw("First?")), "missing": found(_conditional(question=1, options=[2])),
    })  # fmt: skip
    said = answer(batch, lambda text: "a" if "First" in text else pytest.fail(text))
    assert [one.how for one in said] == ["option", "does not apply"]


# --- All of it together. ---


@pytest.mark.parametrize("seed", range(60))
def test_nothing_that_a_model_proposes_is_lost_in_silence(seed: int) -> None:
    """Random replies, many of them broken. Each question ends up in one place on the page."""
    dice = random.Random(seed)
    names = iter(range(1000))
    proposed: list[str] = []

    def row() -> Any:
        text = f"Number {next(names)}?"
        proposed.append(text)
        made = raw(text, *dice.choice([BOTH, ((1, "my books"),), ((2, "my books"),)]))
        made["matters"] = dice.choice(["useless", "wrong", "comfort"])
        made["suggested"] = dice.choice([1, 2, 2, 3])
        made["only_if"] = dice.choice([None, {"question": dice.randint(-1, 9), "options": [1]}])
        return made

    def rows() -> Any:
        return found(*(row() for _ in range(dice.randint(0, 6)))) if dice.random() < 0.8 else None

    batch = ask({
        "contradiction": rows(), "vague": rows(), "missing": rows(), "habit": rows(),
        "same": {"groups": [[dice.randint(-1, 25) for _ in range(3)] for _ in range(4)]},
        "said": {"answers": [
            {"question": dice.randint(-1, 25), "sentence": 3, "words": "every day"}
            for _ in range(4)
        ]},
    })  # fmt: skip
    assert len(batch.questions) <= MOST
    ours = sum(one.text == "Which of these do you mean?" for one in batch.questions)
    left = sum("a contradiction" in one for one in batch.still_open)
    shown = [
        *(one.text for one in batch.questions), *(one.text for one in batch.later),
        *(one.text for one in batch.answered), *(one.text for one in batch.folded),
        *(one.text for one in batch.thrown_out),
    ]  # fmt: skip
    assert len(shown) + left == len(proposed)
    assert set(shown) - {"Which of these do you mean?"} <= set(proposed)
    assert len(set(shown)) >= len(shown) - max(ours - 1, 0)
    order = [one.id for one in batch.questions]
    for one in batch.questions:
        assert one.only_if is None or order.index(one.only_if.question) < order.index(one.id)
    page(batch)


def test_the_owner_sees_the_pages_that_the_code_makes() -> None:
    show = runpy.run_path(str(EXAMPLES / "show.py"))
    for name in show["NAMES"]:
        batch = show["batch"](name)
        saved = (EXAMPLES / f"{name}.txt").read_text()
        assert saved == page(batch), f"run {EXAMPLES.name}/show.py {name} and save it"
        assert saved.startswith("SCRIPTED EXAMPLE. No model has read this idea.")
        assert len(batch.questions) <= MOST
        assert all(len(line) <= answers.WIDTH for line in saved.splitlines())


def test_a_models_words_cannot_steer_the_terminal() -> None:
    batch = ask({"vague": found(raw("Which\x1b[2J\none?"))})
    assert "\x1b" not in page(batch)
    assert batch.questions[0].text == "Which [2J one?"


def test_the_prompts_name_no_example_project() -> None:
    """What works only for one idea would prove nothing about the next."""
    source = Path(questions.__file__).parent
    for path in source.glob("*.py"):
        text = path.read_text().casefold()
        for word in ("currency", "owes", "expense", "shared cost", "plant", "diary", "password"):
            assert word not in text, (path.name, word)


def test_every_question_has_a_suggestion_or_says_that_it_has_none() -> None:
    with pytest.raises(ValueError, match="reason"):
        Question(
            kind="vague", text="Which?", options=("a", "b"), suggested=1, reason="",
            matters="wrong",
        )  # fmt: skip
    assert json.loads(ask({}).model_dump_json())["questions"] == []
