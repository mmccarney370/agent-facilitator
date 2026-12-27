"""The questions about an idea. All replies are scripted: this shows nothing about a real model."""

import asyncio
import random
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from facilitator.planner import able, questions
from facilitator.planner.able import CANT
from facilitator.planner.answers import answer, page, rest
from facilitator.planner.idea import LONGEST, Quote, plain, quoted, sentences
from facilitator.planner.questions import (
    BASICS,
    FIRST,
    MOST,
    Batch,
    Beyond,
    Condition,
    NotAsked,
    Promise,
    Question,
    Unfit,
    ask_about,
    ask_first,
    ask_more,
)  # fmt: skip
from facilitator.planner.second import go_over
from facilitator.planner.talk import LEAVE, Said, Talk, applies, suggestion, understood
from facilitator.verify.reviewer import NoAnswer

IDEA = "I want a list of my books. It must never change. I want to change it every day."


class Model:
    """Gives the replies that were written for it. What is not written: it finds nothing."""

    def __init__(self, replies: Mapping[str, Any]) -> None:
        said = {"number": 1, "words": "I want a list"}
        self.replies = {"basics": {"basics": [said | {"name": name} for name in BASICS]}, **replies}
        self.asked: list[str] = []
        self.prompts: dict[str, str] = {}
        self.forms: dict[str, dict[str, Any]] = {}

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        title = schema["title"]
        self.asked.append(title)
        self.prompts[title], self.forms[title] = prompt, schema
        reply = self.replies.get(title, {})
        if reply is None:
            raise NoAnswer("nothing usable")
        assert isinstance(reply, dict)
        if title == "order":  # What each question decides, by its text.
            listed = re.findall(
                r"^(\d+)\. (.*)$", prompt.partition("to be asked:")[2], re.MULTILINE
            )
            rows = [{"number": int(n), "decides": reply.get(one, "part")} for n, one in listed]
            return {"wants": "To know.", "questions": rows}
        if title == "against":
            return against(reply, prompt, schema)
        if title == "pairs" and title not in self.replies:  # Every pair needs a word.
            numbers = map(int, re.findall(r"^(\d+)\. ", prompt, re.MULTILINE))
            return {"pairs": [{"number": n, "open": False} for n in numbers]}
        return {key: [] for key in schema["required"]} | reply


def against(reply: Mapping[str, Any], prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    """`reply` has the rows of `lost` for an answer, by its text. The others give up nothing."""
    answers = re.findall(r"^(\d+)\. (.*)$", prompt.partition("These are answers to it:")[2], re.M)
    made: dict[str, Any] = {}
    for number, text in answers:
        numbers = schema["properties"][number]["properties"]["each"]["required"]
        lost = reply.get(text, [])
        states = {str(one["number"]): one.get("state", "given up") for one in lost}
        rows = [{key: one[key] for key in ("number", "words", "what")} for one in lost]
        made[number] = {"each": dict.fromkeys(numbers, "kept") | states, "lost": rows}
    return made


def raw(text: str = "Which one?", *about: tuple[int, str], **more: Any) -> dict[str, Any]:
    quotes = [{"number": n, "words": words} for n, words in about or [(1, "my books")]]
    return {
        "question": text, "options": ["This one.", "That one."], "suggested": 1,
        "reason": "It fits what you wrote.", "matters": "wrong", "detail": False, "about": quotes,
    } | more  # fmt: skip


BOTH = ((2, "It must never change"), (3, "change it every day"))


def found(*rows: dict[str, Any]) -> dict[str, Any]:
    return {"questions": list(rows)}


def ask(replies: Mapping[str, Any]) -> Batch:
    return asyncio.run(ask_about(IDEA, Model(replies), "scripted"))


def flat(text: str) -> str:
    return " ".join(text.split())


def chosen(batch: Batch, *typed: str) -> tuple[Said, ...]:
    """The answers of an owner who types these words, one after the other."""
    words = iter(typed)
    return answer(batch, lambda _: next(words), tell=lambda _: None)


def letter(question: Question, option: str) -> str:
    return "abcd"[question.options.index(option)]


# --- The idea. ---


def test_an_idea_is_cut_into_sentences_and_no_word_is_lost() -> None:
    idea = (
        "# My idea\nFriends share costs, e.g. Ana\npays 3.33 for Ben. Is that clear? Yes!\n\n"
        "- no full stop\n- (Another one.) And more\n2. a number"
    )
    assert [one.words for one in sentences(idea)] == [
        "My idea", "Friends share costs, e.g. Ana pays 3.33 for Ben.", "Is that clear?", "Yes!",
        "no full stop", "(Another one.)", "And more", "a number",
    ]  # fmt: skip


@pytest.mark.parametrize("nothing", ["", " \n ", "...", "a" * (LONGEST + 1)])
def test_an_empty_or_endless_idea_is_refused(nothing: str) -> None:
    with pytest.raises(ValueError, match="the idea"):
        sentences(nothing)


def test_a_quote_is_only_real_in_its_own_place() -> None:
    idea = sentences(IDEA)
    assert quoted({"number": 2, "words": "must NEVER change."}, idea)
    wrong = [(1, "must never change"), (0, "books"), (4, "books"), (1, ""), (1, "?!"), ("1", "my")]
    for number, words in wrong:
        assert not quoted({"number": number, "words": words}, idea)
    assert not quoted("my books", idea)


CARDS = ["i want a game with cards", "my friends play it too", "it has to be fast", "no ads",
         "it should look nice"]  # fmt: skip


@pytest.mark.parametrize("between", ["\n", ". ", ".\n", "! ", "\r\n", "\n- ", "\n\n"])
def test_casual_typing_is_cut_into_the_same_sentences(between: str) -> None:
    said = [one.words.rstrip(".!") for one in sentences(between.join(CARDS))]
    assert said == CARDS
    capitals = [one.capitalize() for one in CARDS]
    assert [one.words.rstrip(".!") for one in sentences(between.join(capitals))] == capitals


@pytest.mark.parametrize(
    ("typed", "cut"),
    [
        # A line that goes on, above all behind a "not", is never cut off from it.
        ("i don't want\na password", ["i don't want a password"]),
        ("it must not store\npasswords", ["it must not store passwords"]),
        ("never delete anything\nwithout asking me", ["never delete anything without asking me"]),
        ("please dont\nsend it anywhere", ["please dont send it anywhere"]),
        ("i dont want ads. or a login", ["i dont want ads. or a login"]),
        ("if somebody joins later\nthey pay nothing", ["if somebody joins later they pay nothing"]),
        ("it needs\ncards\nsounds", ["it needs cards sounds"]),
        # The end of a line can be the end of a sentence, whatever it ends with.
        (
            "i dont want to log in\nit has to be fast",
            ["i dont want to log in", "it has to be fast"],
        ),
        ("show what to plant\nit is free", ["show what to plant", "it is free"]),
        # Signs that end nothing, and signs without a space.
        ("we share stuff, e.g. ana pays, etc. and so on", None),
        ("it reads notes.txt and version 2.5 of www.example.com daily", None),
        ("i want.. it to be blue", None),
        ("i have 20 plants.. they die a lot", ["i have 20 plants..", "they die a lot"]),
        ("it has cards.it is fast!we pay", ["it has cards.", "it is fast!", "we pay"]),
        ("-cards\n-no ads\n1)fast", ["cards", "no ads", "fast"]),
    ],
)
def test_where_a_casual_sentence_ends(typed: str, cut: list[str] | None) -> None:
    assert [one.words for one in sentences(typed)] == (cut or [typed])


def test_the_casual_idea_of_the_real_try() -> None:
    folder = Path(__file__).parents[1] / "experiments" / "2026-12-25-planner" / "real"
    assert [one.words for one in sentences((folder / "chores.txt").read_text())] == [
        "ok so me and my 3 roommates always argue about who does what at home.",
        "i want something that says whose turn it is every week",
        "dishes, trash, bathroom, stuff like that",
        "if someone is away they get skipped but they have to make up for it later",
        "i dont want everyone to need an account or a password",
        "it should be fair",
        "maybe text us a reminder on sunday..",
        "and i wanna see who skipped the most",
        "nothing fancy, i just open my laptop and look",
    ]


def test_lines_that_a_program_has_broken_are_joined() -> None:
    long = (
        "I want a small program for when a group of friends goes away together. We\n"
        "write down who paid for what, and at the end it tells us who has to pay\n"
        "whom. If one of us left early we want to see that\nit is fair."
    )
    assert [one.words for one in sentences(long)] == [
        "I want a small program for when a group of friends goes away together.",
        "We write down who paid for what, and at the end it tells us who has to pay whom.",
        "If one of us left early we want to see that it is fair.",
    ]


def test_a_wrapped_line_may_begin_like_a_new_sentence() -> None:
    first = "At the end of each trip the program should show all of the amounts"
    typed = f"{first}\nthey paid. It is free."
    assert [one.words for one in sentences(typed)] == [f"{first} they paid.", "It is free."]


def test_no_word_is_lost_however_it_is_typed() -> None:
    words = ["i", "It", "no", "not", "and", "want", "ads.", "login", "e.g.", "ana...", "3.33",
             "don't", "so", "that", "we", "\n", "\n", "\n\n", "- ", "!", "etc."]  # fmt: skip
    chance = random.Random(1)
    for _ in range(2000):
        typed = "x " + " ".join(chance.choices(words, k=20))
        bare = re.sub(r"(?m)^\s*-\s+", "", typed)
        assert "".join(plain(one.words) for one in sentences(typed)) == plain(bare)


TURNED = [
    ("I don't want a password", "want a password", "don't"),
    ("i dont want a password", "a password", "dont"),
    ("I don\u2019t want ads, logins or passwords", "logins", "don\u2019t"),
    ("Never delete anything without asking me", "delete anything without asking me", "Never"),
    ("Never delete anything without asking me", "asking me", "Never"),
    ("a password is not needed", "a password", "not"),
    ("nobody but me can see it", "can see it", "nobody"),
    ("it works without internet", "internet", "without"),
    # Nothing is missing here.
    ("I don't want a password", "I don't want a password", ""),
    ("Never delete anything without asking me", "Never delete anything", ""),
    ("I want it on my laptop, and I don't want to install anything", "want it on my laptop", ""),
    ("If you don't pay, you get a reminder", "you get a reminder", ""),
    ("don't mail me but text me", "text me", ""),
    ("don't forget the sounds", "the sounds", ""),
    ("No, I want a password", "I want a password", ""),
    ("somebody is left out, like the one who doesn't drink", "somebody is left out", ""),
]


@pytest.mark.parametrize(("sentence", "words", "missing"), TURNED)
def test_a_quote_says_which_not_it_leaves_out(sentence: str, words: str, missing: str) -> None:
    quote = quoted({"number": 1, "words": words}, sentences(sentence))
    assert quote
    assert quote.without == missing


def test_a_quote_has_to_be_whole_words() -> None:
    said = sentences("I want 3.33 an e-mail")
    for words in ("want", "WANT 3.33", "3.33 an", "email", "e-mail!"):
        assert quoted({"number": 1, "words": words}, said)
    for words in ("ant", "wan", "33", "3.3", "33 an", "mai", "want an"):
        assert not quoted({"number": 1, "words": words}, said)


def test_the_owner_sees_the_whole_sentence_and_what_was_left_out() -> None:
    idea = "I want a list. I don't want a password."
    rows = found(raw("How long should it be?", (2, "a password")))
    batch = asyncio.run(ask_about(idea, Model({"missing": rows}), "scripted"))
    text = flat(page(batch))
    assert 'You wrote (2): "I don\'t want a password."' in text
    assert 'the model left out your "don\'t"' in text
    # Read the wrong way round, a sentence answers nothing.
    said = {"answers": [{"question": 3, "number": 2, "words": "want a password"}]}
    replies = {"missing": found(raw("A password?", (1, "a list"))), "said": said}
    assert len(asyncio.run(ask_about(idea, Model(replies), "scripted")).questions) == 1


# --- Contradictions. ---


def test_a_contradiction_comes_first_with_both_sentences() -> None:
    batch = ask({
        "contradiction": found(raw("Change it or not?", *BOTH, matters="comfort", detail=True)),
        "missing": found(raw("What if there are none?", matters="useless")),
    })  # fmt: skip
    assert [one.kind for one in batch.questions] == ["contradiction", "missing"]
    assert not batch.questions[0].detail  # Whatever the model says.
    shown = page(batch)
    assert 'You wrote (2): "It must never change."' in shown
    assert 'You wrote (3): "I want to change it every day."' in shown


def test_a_contradiction_can_be_neither_folded_nor_taken_as_answered() -> None:
    """Otherwise a side would be picked and the owner would not hear of it."""
    batch = ask({
        "contradiction": found(raw("Change it or not?", *BOTH)),
        "vague": found(raw("How often does it change?", (3, "every day"))),
        "same": {"groups": [[1, 2]]},
        "said": {"answers": [{"question": 4, "number": 3, "words": "I want to change it"}]},
    })  # fmt: skip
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
    assert set(one.options) == {'"It must never change."', '"I want to change it every day."'}
    assert "We suggest nothing here." in page(batch)
    # Without a suggestion, "any" would leave it to the tool.
    assert isinstance(understood(one, "any"), str)


def test_a_contradiction_with_words_the_owner_never_wrote_is_thrown_out() -> None:
    made_up = raw("Which?", (1, "my books"), (2, "it must always change"))
    batch = ask({"contradiction": found(made_up)})
    assert not batch.questions
    assert "it quotes words" in batch.thrown_out[0].why


def proof(pair: int, case: str, *, found: bool) -> dict[str, Any]:
    untrue = {"number": 2, "words": "It must never change"}
    return {"pair": pair, "case": case, "untrue": untrue, "found": found}


OTHER = ((1, "a list of my books"), (3, "every day"))
NONE: dict[str, Any] = {"pairs": [proof(1, "", found=False)]}


def test_a_contradiction_without_a_case_is_asked_like_any_other_question() -> None:
    claimed = found(raw("Change it or not?", *BOTH), raw("Which day?", *OTHER))
    cases = [proof(1, "Ana changes it on Monday, and then it has changed.", found=True)]
    model = Model({
        "contradiction": claimed,
        "proof": {"pairs": [*cases, proof(2, "The list is there every day.", found=False)]},
        "missing": found(raw("What if there are none?")),
    })  # fmt: skip
    batch = asyncio.run(ask_about(IDEA, model, "scripted"))
    assert [(one.text, one.kind, one.doubted) for one in batch.questions] == [
        ("Change it or not?", "contradiction", False),
        ("What if there are none?", "missing", False),
        ("Which day?", "missing", True),
    ]
    text = page(batch)
    assert text.count("can't both hold") == 1 and "don't fit together" not in flat(text)
    assert not batch.no_case
    assert 'Pair 2: "a list of my books" / "every day"' in model.prompts["proof"]
    # What is looked for next is told that this is asked already.
    assert "Which day?" in model.prompts["missing"]
    # An empty case is none, whatever else the model says.
    batch = ask({"contradiction": claimed, "proof": {"pairs": [proof(1, " ", found=True)]}})
    assert [(one.text, one.doubted) for one in batch.questions] == [
        ("Which day?", False), ("Change it or not?", True),
    ]  # fmt: skip


def test_it_is_dropped_if_the_idea_already_answers_it() -> None:
    said = {"answers": [{"question": 4, "number": 2, "words": "It must never change"}]}
    claimed = found(raw("Which day?", *OTHER))
    batch = ask({"contradiction": claimed, "proof": NONE, "said": said})
    assert not batch.questions and [one.text for one in batch.answered] == ["Which day?"]
    # A real contradiction is never taken as answered.
    batch = ask({"contradiction": claimed, "said": said})
    assert [one.text for one in batch.questions] == ["Which day?"]


def test_it_takes_no_place_from_a_question_that_matters_as_much() -> None:
    others = [raw(f"What about {n}?", matters="wrong") for n in range(8)]
    replies = {"contradiction": found(raw("Which day?", *OTHER, matters="wrong")), "proof": NONE}
    batch = ask(replies | {"vague": found(*others)})
    assert len(batch.questions) == 8 and "Which day?" not in {one.text for one in batch.questions}
    assert [one.text for one in batch.later] == ["Which day?"]
    # One that only makes it less pleasant does wait for it.
    less = found(raw("What about 7?", matters="comfort"))
    batch = ask(replies | {"vague": found(*others[:7]), "missing": less})
    assert [one.text for one in batch.questions][-1] == "Which day?"
    assert [one.text for one in batch.later] == ["What about 7?"]


def test_it_is_not_shown_before_we_know_what_else_there_is() -> None:
    replies = {
        "contradiction": found(raw("Which day?", *OTHER)),
        "proof": NONE,
        "vague": found(raw("Which list?")),
    }
    first = asyncio.run(ask_first(IDEA, Model(replies), "scripted"))
    assert [one.text for one in first.questions] == ["Which list?"] and first.more
    assert [(one.text, one.doubted) for one in first.later] == [("Which day?", True)]
    whole = asyncio.run(ask_more(IDEA, first, Model(replies)))
    assert [(one.text, one.doubted) for one in whole.questions] == [
        ("Which list?", False), ("Which day?", True),
    ]  # fmt: skip


def test_it_is_a_detail_if_the_model_says_so() -> None:
    for detail in (True, False):
        claimed = found(raw("Which day?", *OTHER, detail=detail, matters="wrong"))
        (one,) = ask({"contradiction": claimed}).questions
        assert not one.detail  # A contradiction never is one.
        (one,) = ask({"contradiction": claimed, "proof": NONE}).questions
        assert one.detail is detail


@pytest.mark.parametrize(
    "more",
    [
        {"reason": "Your two sentences contradict each other."},
        {"reason": "A list can't both change and stay."},
        {"options": ["Every day.", "The conflicting one."]},
        {"question": "Which of these conflicting wishes counts?"},
    ],
)
def test_if_its_own_words_claim_a_contradiction_it_is_only_listed(more: dict[str, Any]) -> None:
    claimed = found(raw("Which day?", *OTHER) | more)
    batch = ask({"contradiction": claimed, "proof": NONE})
    assert not batch.questions
    assert [[quote.words for quote in pair] for pair in batch.no_case] == [
        ["a list of my books", "every day"]
    ]
    text = flat(page(batch))
    assert 'Perhaps these don\'t fit together: "a list of my books" / "every day"' in text


@pytest.mark.parametrize(
    "reply",
    [
        None, {"pairs": []}, {"pairs": ["x"]}, {"pairs": [{"pair": 1}]}, {"pairs": "none"},
        {"pairs": [proof(2, "", found=False)]},  # About a pair that nobody named.
        {"pairs": [proof(1, "It has changed.", found=True) | {"untrue": "nothing"}]},
        {"pairs": [proof(1, "", found=False), proof(1, "It has changed.", found=True)]},
    ],
)  # fmt: skip
def test_a_contradiction_stays_if_the_reply_about_its_case_is_not_clear(reply: Any) -> None:
    batch = ask({"contradiction": found(raw("Change it or not?", *BOTH)), "proof": reply})
    (one,) = batch.questions
    assert one.kind == "contradiction" and not batch.no_case


def test_our_own_words_about_two_sides_are_only_listed_without_a_case() -> None:
    broken = raw("Which day", *OTHER)  # No question, so code asks in its own words.
    batch = ask({"contradiction": found(broken)})
    assert [one.text for one in batch.questions] == ["Which of these counts for you?"]
    batch = ask({"contradiction": found(broken), "proof": NONE})
    assert not batch.questions and len(batch.no_case) == 1


def test_what_had_no_case_is_still_listed_when_the_batch_goes_on() -> None:
    replies = {
        "contradiction": found(raw("Change it?", *BOTH) | {"reason": "They contradict."}),
        "proof": NONE,
        "vague": found(raw("Which list?")),
    }
    first = asyncio.run(ask_first(IDEA, Model(replies), "scripted"))
    assert first.more and len(first.no_case) == 1
    assert asyncio.run(ask_more(IDEA, first, Model(replies))).no_case == first.no_case


def test_nobody_is_asked_for_a_case_if_nothing_was_claimed() -> None:
    model = Model({})
    asyncio.run(ask_about(IDEA, model, "scripted"))
    assert "proof" not in model.asked


# --- What else is asked, and what is not. ---


def test_a_very_vague_idea_gets_basic_questions_first_and_details_in_the_second_batch() -> None:
    basics = {name: raw(f"What about {name}?") for name in BASICS}
    model = Model({"basics": {"basics": []}, "open": basics, "vague": found(raw("A detail?"))})
    batch = asyncio.run(ask_about(IDEA, model, "scripted"))
    assert model.asked[:3] == ["contradiction", "basics", "open"]
    assert not {"vague", "missing", "habit"} & set(model.asked)
    assert batch.questions[0].basic == "purpose"
    assert {one.basic for one in batch.questions} == set(BASICS)
    assert "For the second batch, once we know your answers" in page(batch)
    talk = Talk(batches=(batch,), answers=chosen(batch, *["a"] * 6))
    second = asyncio.run(go_over(talk, model))
    assert [(one.id, one.text) for one in second.questions] == [("Q7", "A detail?")]


def test_the_first_questions_do_not_wait_for_the_others_but_for_contradictions() -> None:
    replies = {
        "contradiction": found(raw("Both?", *BOTH)), "vague": found(raw("Which list?")),
        "missing": found(raw("And then?"), raw("How big?", detail=True)),
        "fit": {"clashes": [{"questions": [1, 2], "why": "No."}]},
        "fit again": {"clashes": [{"questions": [1, 2], "why": "No."}]},
    }  # fmt: skip
    model = Model(replies)
    first = asyncio.run(ask_first(IDEA, model, "scripted"))
    assert [one.text for one in first.questions] == ["Both?"]
    assert first.more == ("vague", "missing", "habit")
    assert model.asked[0] == "contradiction" and not set(first.more) & set(model.asked)
    text = flat(page(first))
    assert "1 QUESTION SO FAR" in text and "WHAT WE DID NOT ASK" not in text
    assert "Meanwhile we look for: words that can mean two things; cases that" in text
    whole = asyncio.run(ask_more(IDEA, first, Model(replies)))
    assert [one.text for one in whole.questions] == [
        "Both?",
        "Which list?",
        "And then?",
        "How big?",
    ]
    assert whole.questions[0] == first.questions[0] and not whole.more
    text = flat(rest(whole, 1))
    assert "3 MORE QUESTIONS" in text
    assert whole.questions[1].suggested is None and not whole.unfit  # It didn't fit with the first.
    assert 'fit with our suggestion for "Both?" No.' in text
    assert "1. You wrote two things" not in text and "WHAT WE DID NOT ASK" in text


def test_without_a_contradiction_the_first_useful_question_is_shown() -> None:
    small = found(raw("How big?", detail=True))
    first = asyncio.run(ask_first(IDEA, Model({"vague": small, "missing": found(raw())}), "x"))
    assert [one.text for one in first.questions] == ["Which one?"]
    assert first.more == ("habit",)
    whole = asyncio.run(ask_more(IDEA, first, Model({})))
    assert [one.text for one in whole.questions] == ["Which one?", "How big?"]
    failed = asyncio.run(
        ask_first(IDEA, Model({"contradiction": None, "vague": found(raw())}), "x")
    )
    assert "did not look for: sentences that contradict each other." in flat(page(failed))
    nothing = asyncio.run(ask_first(IDEA, Model({}), "x"))
    assert not nothing.questions and not nothing.more


def test_a_condition_on_a_shown_question_still_holds() -> None:
    after = {"question": 1, "options": [1]}
    replies = {"vague": found(raw()), "missing": found(raw("Then how?", only_if=after))}
    shown, then = ask(replies).questions
    assert then.only_if and (then.only_if.question, shown.id) == ("Q1", "Q1")


def _first(*questions: Question, **more: Any) -> Batch:
    """A first part that the owner sees, with only `habit` still to be looked for."""
    said = sentences(IDEA)
    return Batch(model="x", said=said, questions=questions, more=("habit",), **more)


def _shown(id: str, text: str, **more: Any) -> Question:
    return Question.model_validate(
        {"id": id, "kind": "vague", "text": text, "options": ("Yes.", "No."), "suggested": 1,
         "reason": "So.", "matters": "wrong", "about": (Quote(source="1", words="books"),)} | more
    )  # fmt: skip


def _whole(first: Batch, **replies: Any) -> Batch:
    model = Model(replies)
    whole = asyncio.run(ask_more(IDEA, first, model))
    # What the owner wrote was looked at for the first part, and takes no time twice.
    assert "It must never change" not in model.prompts.get("able", "")
    return whole


def test_nothing_in_a_shown_question_changes_any_more() -> None:
    first = _first(_shown("Q1", "One?"), _shown("Q2", "Two?"))
    better = [{"question": n, "suggested": 2, "reason": "Better."} for n in (1, 2)]
    other = [{"question": 2, "after": 1, "answers": [1], "suggested": 2, "reason": "Then."}]
    whole = _whole(
        first, habit=found(raw("Three?")), same={"groups": [[1, 2, 3]]},
        fit={"better": better, "instead": other, "clashes": []},
        able={"things": [{"number": 1, "needs": "phone"}]},
    )  # fmt: skip
    assert whole.questions == first.questions  # The third was folded into the first.
    assert [(one.text, one.why) for one in whole.folded] == [("Three?", "Q1")]


def test_a_second_round_sees_what_the_first_one_found() -> None:
    kinds = ("vague", "missing", "habit")
    first = asyncio.run(ask_first(IDEA, Model({}), "a model")).model_copy(update={"more": kinds})
    for rounds in (1, 2):
        model = Model({"habit": {"questions": [raw("A habit?")]}})
        asyncio.run(ask_more(IDEA, first, model, rounds=rounds))
        assert [name for name in model.asked if name in kinds] == [*kinds * rounds]
        assert ("A habit?" in model.prompts["missing"]) is (rounds == 2)


def test_two_different_basic_things_are_never_one_question() -> None:
    """In a trial with a real model, "where does it run" was folded into "what does it keep"."""
    asked = [_shown(f"Q{n}", f"{name}?", kind="missing", basic=name, about=())
             for n, name in enumerate(("remembers", "place"), 1)]  # fmt: skip
    looking = questions.Looking(Model({"same": {"groups": [[1, 2, 3]]}}), sentences(IDEA))
    looking.found = [questions._Found(one) for one in (*asked, _shown("Q3", "Where, then?"))]
    asyncio.run(looking.fold())
    assert [one.question.text for one in looking.found] == ["remembers?", "place?"]
    assert [text for text, _ in looking.folded] == ["Where, then?"]


def test_a_question_that_may_never_come_up_takes_no_other_one_in() -> None:
    only = Condition(question="Q1", options=(1,))
    first = _first(_shown("Q1", "One?"), _shown("Q2", "Two?", only_if=only))
    whole = _whole(first, habit=found(raw("Two again?")), same={"groups": [[2, 3]]})
    # A shown one keeps its condition, so a decision that is needed anyway has to stay by itself.
    assert [one.text for one in whole.questions] == ["One?", "Two?", "Two again?"]


def test_the_account_of_the_first_part_is_not_lost() -> None:
    held = _shown(
        "S1", "Held back?", detail=True, only_if=Condition(question="Q1", options=(2,)),
        promises=(Promise(option=1, words="So.", line="Old.", test=""),),
        beyond=(Beyond(what="1", needs="phone"),),
    )  # fmt: skip
    first = _first(
        _shown("Q1", "One?"), _shown("Q2", "Two?"), later=(held,),
        unfit=(Unfit(questions=("Q1", "Q2"), why="No."),),
        beyond=(Beyond(what="2", needs="extra"),),
        folded=(NotAsked(text="A", why="Q2"), NotAsked(text="B", why="")),
        answered=(NotAsked(text="C", why="said"),), thrown_out=(NotAsked(text="D", why="bad"),),
        still_open=("E",), not_looked=("F",),
    )  # fmt: skip
    things = [{"number": 3, "needs": "internet"}]  # The first of the owner's sentences, if asked.
    whole = _whole(first, fit=None, able={"things": things})
    then = whole.questions[2]
    assert (then.text, then.promises, then.beyond) == ("Held back?", (), ())  # Looked at anew.
    assert then.only_if == Condition(question="Q1", options=(2,))
    for name in ("unfit", "beyond", "folded", "answered", "thrown_out", "still_open"):
        assert getattr(whole, name) == getattr(first, name), name
    assert whole.not_looked == ("F", "suggestions that don't fit together")


def test_a_basic_thing_counts_as_said_only_with_real_words() -> None:
    claims = [{"name": name, "number": 1, "words": "it is clear"} for name in BASICS]
    batch = ask({"basics": {"basics": claims}, "open": None})
    assert batch.still_open == tuple(BASICS.values())
    assert "no good question for it: who will use it" in page(batch)


def test_each_basic_thing_has_room_for_one_question_and_no_more() -> None:
    """Two real models put a question about every sentence under the one thing that was missing."""
    said = [{"name": name, "number": 1, "words": "I want a list"} for name in BASICS]
    model = Model({
        "basics": {"basics": [one for one in said if one["name"] not in ("memory", "place")]},
        "open": {"memory": raw("What stays?"), "place": "no question", "input": raw("Which key?")},
    })  # fmt: skip
    batch = asyncio.run(ask_about(IDEA, model, "scripted"))
    form = model.forms["open"]
    assert form["required"] == ["memory", "place"] == list(form["properties"])
    assert all(one["type"] == "object" for one in form["properties"].values())
    assert [(one.text, one.basic) for one in batch.questions] == [("What stays?", "memory")]
    assert batch.still_open == (BASICS["place"],)
    assert not batch.thrown_out


def test_the_page_never_says_that_nothing_contradicts() -> None:
    """A real model missed two that stood side by side."""
    text = flat(page(ask({})))
    assert "The model found no sentences that contradict each other. It can miss them" in text
    assert "found none" not in text


@pytest.mark.parametrize(
    ("option", "needs", "start"),
    [
        ("On a phone.", "phone", "THE TOOL CAN'T BUILD THIS YET: "),
        ("No key at all.", "device", "PERHAPS THE TOOL CAN'T BUILD THIS YET: the model says that "),
        ("Show a photo.", "nothing", "The words sound as if "),
        ("On paper.", "nothing", ""),
    ],
)
def test_a_mark_at_an_option_says_who_says_so(option: str, needs: str, start: str) -> None:
    rows = found(raw("Which?", options=[option, "A list."]))
    first = ask({"vague": rows}).questions[0].options.index(option) + 1
    things = {"things": [{"number": first, "words": option, "needs": needs}]}
    batch = ask({"vague": rows, "able": things})
    text = flat(page(batch))
    marks = re.findall(r"! (THE TOOL CAN'T|PERHAPS THE TOOL|The words sound)", text)
    assert len(marks) == bool(start)
    if start:
        assert f"! {start}{'ab'[first - 1]} needs " in text
    assert ("Judge for yourself" in text) is (needs == "device")
    built = f"What it can build now is {'ba'[first - 1]}." in text
    assert built is (needs in CANT and batch.questions[0].suggested == first)


@pytest.mark.parametrize(
    ("needs", "start"),
    [
        ("device", "PERHAPS THE TOOL CAN'T BUILD THIS YET: the model says it needs a camera"),
        ("", ""),
    ],
)
def test_a_mark_at_a_sentence_says_who_says_so(needs: str, start: str) -> None:
    things = [{"number": 2, "words": "must never change", "needs": needs}] if needs else []
    text = flat(page(ask({"able": {"things": things}})))
    assert (start in text) if start else ("CAN'T BUILD" not in text)
    assert "! THE TOOL CAN'T" not in text


def test_what_can_be_built_leaves_out_what_only_sounds_like_it() -> None:
    options = ["On a phone.", "Show a photo.", "A list."]
    rows = found(raw("Which?", options=options))
    mixed = ask({"vague": rows}).questions[0].options
    things = [{"number": mixed.index(options[1]) + 1, "needs": "nothing"}]
    text = flat(page(ask({"vague": rows, "able": {"things": things}})))
    assert f"What it can build now is {'abc'[mixed.index(options[2])]}." in text


@pytest.mark.parametrize("built", [False, True])
def test_where_it_runs_always_has_an_answer_that_can_be_built(built: bool) -> None:
    options = ["On my phone.", "In a file." if built else "On a web page."]
    said = [{"name": n, "number": 1, "words": "I want a list"} for n in BASICS if n != "place"]
    batch = ask({"basics": {"basics": said}, "open": {"place": raw("Where?", options=options)}})
    asked = batch.questions[0]
    assert set(asked.options[:2]) == set(options)
    assert asked.options[2:] == (() if built else (able.HERE,))
    assert ("What it can build now is c." in flat(page(batch))) is not built


def test_no_other_question_gets_an_answer_from_us() -> None:
    said = [{"name": n, "number": 1, "words": "I want a list"} for n in BASICS if n != "input"]
    options = ["By phone.", "On a web page."]
    batch = ask({"basics": {"basics": said}, "open": {"input": raw("How?", options=options)}})
    assert len(batch.questions[0].beyond) == len(batch.questions[0].options) == 2


def test_what_changes_the_plan_comes_first_and_the_rest_are_details() -> None:
    batch = ask({"missing": found(
        raw("A small thing?", detail=True), raw("The heart of it?", matters="comfort"),
        raw("Useless without?", detail=True, matters="useless"),
    )})  # fmt: skip
    assert [(one.text, one.detail) for one in batch.questions] == [
        ("Useless without?", False),  # The program would be of no use, so it is no detail.
        ("The heart of it?", False), ("A small thing?", True),
    ]  # fmt: skip
    assert "--- 2 that change the plan ---" in page(batch)
    assert "--- 1 detail ---" in page(batch)


def test_more_than_there_is_room_for_is_listed_with_what_we_would_take() -> None:
    rows = [raw(f"Case {n}?", matters="comfort" if n else "useless") for n in range(13)]
    batch = ask({"missing": found(*rows[1:], rows[0])})
    assert len(batch.questions) == FIRST < MOST  # The rest is kept for the second batch.
    assert batch.questions[0].text == "Case 0?"  # What matters most comes first.
    assert len(batch.later) == 5
    assert flat(page(batch)).count("We would take: This one.") == 5


def test_what_the_owner_already_wrote_is_not_asked() -> None:
    rows = found(raw("Which books?"), raw("How often?"))

    def said(*claims: tuple[int, int, str]) -> Batch:
        # The questions go on where the three sentences of the idea stop.
        listed = [{"question": q + 3, "number": n, "words": w} for q, n, w in claims]
        return ask({"missing": rows, "said": {"answers": listed}})

    batch = said((2, 3, "every day"))
    assert [one.text for one in batch.questions] == ["Which books?"]
    assert batch.answered[0].why == '"I want to change it every day."'  # Always all of it.
    # Invented words, the words that raised the question, and numbers that do not exist.
    empty = said((1, 1, "all of them"), (2, 1, "my books"), (9, 3, "day"), (0, 3, "day"))
    assert len(empty.questions) == 2


def test_no_number_stands_for_a_sentence_and_for_a_question() -> None:
    """Otherwise the model takes question 6 as answered by sentence 6, whatever they say."""
    model = Model({"missing": found(raw("Which books?"), raw("How often?"))})
    asyncio.run(ask_about(IDEA, model, "scripted"))
    asked = re.findall(r"^(\d+)\. ", model.prompts["said"], re.MULTILINE)
    assert asked == ["1", "2", "3", "4", "5"]
    claim = {"question": 2, "number": 3, "words": "every day"}  # As it was numbered before.
    batch = ask({"missing": found(raw("One?"), raw("Two?")), "said": {"answers": [claim]}})
    assert len(batch.questions) == 2


def test_the_same_decision_is_asked_once_and_the_page_says_so() -> None:
    batch = ask({
        "vague": found(raw("Which shelf?", matters="comfort", detail=True)),
        "missing": found(raw("On which shelf?")),
        "same": {"groups": [[1, 2, 7], [1], "nonsense"]},
    })  # fmt: skip
    assert [one.text for one in batch.questions] == ["On which shelf?"]
    assert "Which shelf? It is the same decision as question 1." in flat(page(batch))


def test_a_question_that_the_owner_sees_already_is_never_folded_away() -> None:
    batch = ask({
        "vague": found(raw("Which shelf?", matters="comfort")),
        "missing": found(raw("On which shelf?")),
        "same": {"groups": [[1, 2]]},
    })  # fmt: skip
    assert [one.text for one in batch.questions] == ["Which shelf?"]
    assert "On which shelf? It is the same decision as question 1." in flat(page(batch))


@pytest.mark.parametrize(
    "title", ["basics", "contradiction", "vague", "missing", "same", "said", "fit", "promises"]
)
def test_a_model_that_gives_no_reply_is_no_sign_that_nothing_is_open(title: str) -> None:
    batch = ask({"habit": found(raw("Your way?")), title: None})
    assert [one.text for one in batch.questions] == ["Your way?"]
    if title != "same":  # Then the owner sees the repeats.
        assert "so we did not look for" in flat(page(batch))
    if title == "contradiction":
        assert "found none" not in page(batch)


# --- Suggestions. ---


def _two(**fit: Any) -> Batch:
    return ask({
        "vague": found(raw("First?", options=["Phone.", "Paper."])),
        "missing": found(raw("Second?", options=["Paper only.", "Screen only."])),
        **fit,
    })  # fmt: skip


def _pick(question: int, option: str, options: Sequence[str], **more: Any) -> dict[str, Any]:
    order = sorted(options, key=lambda one: questions._mixed(list(options)).index(one))
    return {"question": question, "suggested": order.index(option) + 1, "reason": "It fits."} | more


SECOND = ["Paper only.", "Screen only."]
CLASH = {"questions": [1, 2], "why": "A phone has no paper."}


def test_suggestions_that_clash_are_mended() -> None:
    better = _pick(2, "Screen only.", SECOND)
    batch = _two(fit={"clashes": [CLASH], "better": [better]}, **{"fit again": {}})
    second = batch.questions[1]
    assert second.suggested is not None
    assert second.options[second.suggested - 1] == "Screen only."
    assert "DON'T FIT" not in page(batch)


def test_suggestions_that_still_clash_are_never_shown() -> None:
    """One of them is taken back, the one that matters less, and the page says why."""
    batch = _two(fit={"clashes": [CLASH]}, **{"fit again": {"clashes": [CLASH]}})
    first, second = batch.questions
    assert (first.suggested is None, second.suggested is None) == (False, True)
    told = 'fit with our suggestion for "First?" A phone has no paper.'
    assert told in flat(page(batch))
    assert not batch.unfit


def test_a_suggestion_follows_an_earlier_answer() -> None:
    order = questions._mixed(["Phone.", "Paper."])
    row = _pick(2, "Screen only.", SECOND, after=1, answers=[order.index("Phone.") + 1])
    batch = _two(fit={"instead": [row]})
    first, second = batch.questions
    assert f"If you answer {letter(first, 'Phone.')} to question 1, we suggest" in page(batch)
    for option, holds in (("Phone.", "Screen only."), ("Paper.", "Paper only.")):
        said = understood(first, letter(first, option))
        assert isinstance(said, Said)
        best = suggestion(second, {first.id: said})
        assert best is not None
        assert second.options[best.option - 1] == holds
        # Whoever leaves it to us gets the suggestion that holds, and not the old one.
        taken = chosen(batch, letter(first, option), "any")[1]
        assert (taken.how, taken.words) == ("any", holds)


def test_a_reason_must_not_be_that_it_is_easy_to_build() -> None:
    batch = ask({"vague": found(raw(reason="It is the smallest thing to build."))})
    (one,) = batch.questions  # The question is still a good one.
    assert one.suggested is None
    assert "was that it is simpler, and that is none." in flat(page(batch))
    better = _pick(2, "Screen only.", SECOND, reason="It is the quickest one to program.")
    unchanged = _two(fit={"better": [better]}).questions[1]
    assert unchanged.suggested is not None
    assert unchanged.options[unchanged.suggested - 1] == "Paper only."


def test_a_costly_suggestion_names_the_simpler_way() -> None:
    batch = ask({"vague": found(raw(options=["Best.", "Simple."], simpler=2))})
    (one,) = batch.questions
    assert one.simpler
    assert one.options[one.simpler - 1] == "Simple."
    told = f"This is much more work to build. The simpler way is {letter(one, 'Simple.')}."
    assert told in flat(page(batch))


def test_a_promise_gets_a_test_or_is_marked_as_unchecked() -> None:
    row = raw(reason="It is short. A thief reads nothing. Nothing is hard here.")

    def promised(*rows: dict[str, Any]) -> Batch:
        return ask({"vague": found(row), "promises": {"sentences": list(rows)}})

    # Until the model says more, a strong word is a promise that nobody has checked.
    assert flat(page(promised())).count("NOT CHECKED") == 2
    no = {"number": 5, "promise": False}
    yes = {"number": 4, "promise": True, "line": "No thief can read it.", "test": "Try it."}
    shown = flat(page(promised(yes, no, {"number": 99, "promise": True}, {"number": "4"})))
    assert "we test it: No thief can read it. The test: Try it." in shown
    assert "NOT CHECKED" not in shown


# --- What makes a question unusable. ---


@pytest.mark.parametrize(
    ("fault", "why"),
    [
        ({"about": [{"number": 1, "words": "my films"}]}, "not in that place"),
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
    assert "it quotes words that are not in that place" in model.prompts["mend vague"]


def test_other_is_no_option_and_the_order_is_mixed() -> None:
    options = ["Best one.", "Next one.", "Last one.", "Something else"]
    (one,) = ask({"vague": found(raw("Which?", options=options))}).questions
    assert set(one.options) == set(options[:3])
    assert one.suggested is not None
    assert one.options[one.suggested - 1] == "Best one."
    many = ask({
        "vague": found(*(raw(f"Q {n}?", options=[f"yes {n}", f"no {n}"]) for n in range(8)))
    })  # fmt: skip
    assert {one.suggested for one in many.questions} == {1, 2}


# --- A question that depends on another answer. ---


def _conditional(**only_if: Any) -> dict[str, Any]:
    return raw("And then?", only_if=only_if)


def test_a_question_can_depend_on_an_earlier_answer() -> None:
    batch = ask({
        "vague": found(raw("First?", matters="comfort", detail=True)),
        "missing": found(_conditional(question=1, options=[2]) | {"matters": "useless"}),
    })  # fmt: skip
    first, then = batch.questions
    assert (first.text, then.text) == ("First?", "And then?")  # Even if it matters more.
    assert not first.detail  # What a weighty question depends on is weighty too.
    assert "(Only if you answer b to question 1.)" in page(batch)
    for typed, asked in (("a", False), ("b", True), ("later", True), ("mine", True)):
        said = understood(first, typed)
        assert isinstance(said, Said)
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


def test_only_a_letter_or_own_words_are_an_answer() -> None:
    batch = ask({"vague": found(raw("One?"), raw("Two?"), raw("Three?"))})
    typed = iter(["", "  ", "yes", "OK", "d", "b)", "12 of them", "later"])
    told: list[str] = []
    said = answer(batch, lambda _: next(typed), tell=told.append)
    assert [(one.how, one.option) for one in said] == [
        ("option", 2), ("own words", None), ("later", None),
    ]  # fmt: skip
    assert said[0].words == batch.questions[0].options[1]
    assert said[1].words == "12 of them"
    assert sum("Enter is no answer" in one for one in told) == 2
    assert sum("does not say which answer" in one for one in told) == 2


def test_only_the_details_can_be_left_to_us_at_once() -> None:
    small = [raw(f"Small {n}?", detail=True) for n in range(3)]
    batch = ask({"vague": found(raw("Big?"), raw("Bigger?"), *small)})
    # Typed too early, it is kept for the details, and the big questions still need an answer.
    said = chosen(batch, LEAVE, "a", "b")
    assert [one.how for one in said] == ["option", "option", "details", "details", "details"]
    late = chosen(batch, "a", "b", "a", "Use your suggestions for the details.")
    assert [one.how for one in late] == ["option", "option", "option", "details", "details"]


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
        made["detail"] = dice.random() < 0.5
        made["only_if"] = dice.choice([None, {"question": dice.randint(-1, 9), "options": [1]}])
        return made

    def rows() -> Any:
        return found(*(row() for _ in range(dice.randint(0, 6)))) if dice.random() < 0.8 else None

    def numbers(many: int) -> list[int]:
        return [dice.randint(-1, 25) for _ in range(many)]

    def fit() -> Any:
        return {
            "clashes": [{"questions": numbers(2), "why": "No."} for _ in range(2)],
            "better": [
                {"question": n, "suggested": dice.randint(0, 3), "reason": "So."}
                for n in numbers(4)
            ],
            "instead": [
                {"question": a, "after": b, "answers": [1], "suggested": 2, "reason": "So."}
                for a, b in zip(numbers(8), numbers(8), strict=True)
            ],
        }

    replies = {
        "contradiction": rows(), "vague": rows(), "missing": rows(), "habit": rows(),
        "same": {"groups": [numbers(3) for _ in range(4)]}, "fit": fit(), "fit again": fit(),
        "said": {"answers": [
            {"question": n + 3, "number": 3, "words": "every day"} for n in numbers(4)
        ]},
    }  # fmt: skip
    batch, first = ask(replies), asyncio.run(ask_first(IDEA, Model(replies), "scripted"))
    assert len(batch.questions) <= FIRST
    # What the owner sees first stays exactly as it is, and stays first.
    assert batch.questions[: len(first.questions)] == first.questions
    assert not (first.more and any(one.detail for one in first.questions))
    page(first)
    shown = [
        one.text
        for some in (
            batch.questions, batch.later, batch.waiting,
            batch.answered, batch.folded, batch.thrown_out,
        )
        for one in some
    ]  # fmt: skip
    ours = "Which of these counts for you?"
    assert len(shown) == len(proposed)
    assert set(shown) - {ours} <= set(proposed)
    assert len(set(shown) - {ours}) == len(shown) - shown.count(ours)
    order = [one.id for one in batch.questions]
    assert [one.detail for one in batch.questions] == sorted(one.detail for one in batch.questions)
    for one in batch.questions:
        needs = [other.question for other in one.instead]
        for before in [*needs, *([one.only_if.question] if one.only_if else [])]:
            assert order.index(before) < order.index(one.id)
    page(batch)


def test_a_models_words_cannot_steer_the_terminal() -> None:
    batch = ask({"vague": found(raw("Which\x1b[2J\none?"))})
    assert "\x1b" not in page(batch)
    assert batch.questions[0].text == "Which [2J one?"


def test_the_code_names_no_example_project() -> None:
    """What works only for one idea would prove nothing about the next."""
    for path in Path(questions.__file__).parent.glob("*.py"):
        words = set(re.findall(r"\w+", path.read_text().casefold()))
        assert not words & {"currency", "owes", "expense", "plant", "plants", "diary", "trip"}, path
