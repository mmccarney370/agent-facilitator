"""What we suggest: that it keeps what the owner wrote, fits together, and comes in a good order.

All replies are scripted: this shows nothing about a real model."""

import asyncio
from collections.abc import Mapping
from typing import Any

import pytest
from test_planner_charter import drafted, line
from test_planner_questions import BOTH, IDEA, Model, ask, chosen, flat, found, raw
from test_planner_steps import cut, signed, step

from facilitator.planner import able, amounts, charter, keeps, questions, steps
from facilitator.planner.answers import page
from facilitator.planner.idea import sentences
from facilitator.planner.questions import EASY, Batch, Question, ask_about, ask_first, ask_more
from facilitator.planner.steps import SEE
from facilitator.planner.talk import LEAVE
from facilitator.verify.reviewer import NoAnswer

HERS = "I want a list of words. She does it alone. Show me every day how she did."
WAYS = ["I sit next to her.", "It asks her by itself."]


def lost(number: int, words: str, what: str = "", state: str = "given up") -> dict[str, Any]:
    return {"number": number, "words": words, "what": what, "state": state}


def about(text: str, replies: Mapping[str, Any], model: Model | None = None) -> Batch:
    return asyncio.run(ask_about(text, model or Model(replies), "scripted"))


def how(**more: Any) -> dict[str, Any]:
    return found(raw("How?", (1, "I want a list"), options=WAYS, **more))


def suggested(one: Question) -> str:
    assert one.suggested is not None
    return one.options[one.suggested - 1]


# --- Against what the owner wrote. ---


def test_each_answer_is_looked_at_with_each_sentence() -> None:
    model = Model({"missing": how()})
    about(HERS, {}, model)
    form = model.forms["against"]
    assert form["required"] == ["1", "2"]
    for answer in form["properties"].values():
        assert answer["properties"]["each"]["required"] == ["1", "2", "3"]
    assert all(f". {one}" in model.prompts["against"] for one in WAYS)


def test_a_suggestion_that_gives_something_up_is_changed_for_one_that_does_not() -> None:
    gives = {WAYS[0]: [lost(2, "She does it alone", "You have to be there.")]}
    other = {"suggested": 0, "new": WAYS[1], "reason": "She needs nobody."}
    model = Model({"missing": how(), "against": gives, "another": other})
    (one,) = about(HERS, {}, model).questions
    assert suggested(one) == WAYS[1] and one.reason == "She needs nobody."
    assert len(one.options) == 2  # It was there already, so it is not added.
    told = model.prompts["another"]
    assert 'gives up 2: "She does it alone" (You have to be there.)' in told
    # Whoever wants the other one all the same reads what it costs.
    text = flat(page(about(HERS, model.replies)))
    letter = "ab"[one.options.index(WAYS[0])]
    assert f'With {letter} you lose what you wrote in sentence 2: "She does it alone".' in text
    assert "TAKE CARE, this goes against your own words" not in text


def test_a_way_that_nobody_thought_of_is_added() -> None:
    new = "It asks her, and I look at it in the evening."
    gives = {
        WAYS[0]: [lost(2, "alone")],
        WAYS[1]: [lost(3, "Show me every day")],
        new: [lost(3, "every day", state="in part")],
    }
    other = {"suggested": 0, "new": new, "reason": "You see it, and she is alone."}
    batch = about(HERS, {"missing": how(simpler=2), "against": gives, "another": other})
    (one,) = batch.questions
    assert set(one.options) == {*WAYS, new} and suggested(one) == new
    assert {one.options[loss.option - 1]: loss.part for loss in one.losses} == {
        WAYS[0]: False, WAYS[1]: False, new: True,
    }  # fmt: skip
    text = flat(page(batch))
    assert "TAKE CARE, this goes against your own words. With " in text
    assert 'you lose a part of what you wrote in sentence 3: "every day". We found no' in text


@pytest.mark.parametrize(
    "other",
    [
        None,
        {"suggested": 0, "new": "It rings.", "reason": "You hear it."},  # Gives up more.
        {"suggested": 2, "new": "", "reason": "You hear it."},  # Gives up just as much.
        {"suggested": 0, "new": "Another.", "reason": "It keeps the program simple."},
        {"suggested": 0, "new": "", "reason": "You hear it."},
        {"suggested": 0, "new": "long " * 40, "reason": "You hear it."},
    ],
)
def test_if_nothing_is_better_the_page_says_what_is_lost(other: dict[str, Any] | None) -> None:
    gives = {
        "It rings.": [lost(1, "I want a list"), lost(2, "alone")],
        WAYS[0]: [lost(2, "alone", "She needs you.")],
        WAYS[1]: [lost(3, "every day")],
    }
    order = questions._mixed(WAYS)
    if other and other["suggested"]:
        other["suggested"] = order.index(WAYS[1]) + 1
    batch = about(HERS, {"missing": how(), "against": gives, "another": other})
    (one,) = batch.questions
    assert suggested(one) == WAYS[0] and set(one.options) == set(WAYS)
    letter = "ab"[order.index(WAYS[0])]
    told = f"TAKE CARE, this goes against your own words. With {letter} you lose what you wrote in "
    assert told + 'sentence 2: "alone". She needs you. We found no better way.' in flat(page(batch))


def test_a_better_one_is_only_taken_if_it_was_looked_at_too() -> None:
    class Silent(Model):
        async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
            if schema["title"] == "against" and "1. A new way." in prompt:
                raise NoAnswer("nothing usable")
            return await super().__call__(prompt, schema, seed)

    other = {"suggested": 0, "new": "A new way.", "reason": "You hear it."}
    gives = {WAYS[0]: [lost(2, "alone")]}
    batch = about(HERS, {}, Silent({"missing": how(), "against": gives, "another": other}))
    assert suggested(batch.questions[0]) == WAYS[0]
    assert batch.not_looked == ('what the answers to "How?" give up',)


def test_the_whole_set_may_not_make_a_suggestion_worse() -> None:
    order = questions._mixed(WAYS)
    gives = {WAYS[0]: [lost(2, "alone")]}
    worse = {"question": 1, "suggested": order.index(WAYS[0]) + 1, "reason": "It fits."}
    batch = about(HERS, {
        "missing": how(suggested=2), "against": gives, "fit": {"better": [worse]},
    })  # fmt: skip
    assert suggested(batch.questions[0]) == WAYS[1]


def test_what_is_settled_or_only_our_idea_does_not_count() -> None:
    said = sentences(HERS)
    said = (
        said[0],
        said[1].model_copy(update={"replaced_by": "Q1"}),
        said[2].model_copy(update={"whose": "suggestion"}),
    )
    assert keeps.places(said) == [1]


@pytest.mark.parametrize(
    ("row", "found"),
    [
        ({"each": {"1": "kept", "2": "kept"}, "lost": []}, []),
        ({"each": {"1": "kept"}, "lost": []}, None),  # One sentence was not looked at.
        ({"each": {"1": "kept", "2": "perhaps"}, "lost": []}, None),
        ({"lost": []}, None),
        (None, None),
        # It says so, and names no words: the whole sentence.
        (
            {"each": {"1": "kept", "2": "given up"}, "lost": []},
            [("2", "She does it alone.", False)],
        ),
        # Words that are not there.
        (
            {"each": {"1": "kept", "2": "in part"}, "lost": [lost(2, "with a friend")]},
            [("2", "She does it alone.", True)],
        ),
        # It is said to be kept, and yet something is lost.
        ({"each": {"1": "kept", "2": "kept"}, "lost": [lost(2, "alone")]}, [("2", "alone", True)]),
    ],
)
def test_a_reply_counts_only_if_every_sentence_was_looked_at(row: Any, found: Any) -> None:
    got = keeps.lost_of(row, sentences(HERS), [1, 2])
    told = None if got is None else [(one.quote.source, one.quote.words, one.part) for one in got]
    assert told == found


def test_a_long_idea_is_looked_at_in_parts_and_nothing_is_left_out() -> None:
    idea = " ".join(f"I want number {n}." for n in range(1, 61))
    places = list[str]()

    class Watched(Model):
        async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
            if schema["title"] == "against":
                places.extend(schema["properties"]["1"]["properties"]["each"]["required"])
            return await super().__call__(prompt, schema, seed)

    row = raw("How?", (1, "I want number 1"), options=WAYS)
    said = [{"name": name, "number": 1, "words": "number 1"} for name in questions.BASICS]
    gives = {WAYS[0]: [lost(59, "number 59")]}

    class Late(Watched):
        async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
            late = schema["title"] != "against" or "59" in str(schema)
            self.replies["against"] = gives if late else {}
            return await super().__call__(prompt, schema, seed)

    model = Late({"missing": found(row), "basics": {"basics": said}})
    (one,) = about(idea, {}, model).questions
    assert places == [str(n) for n in range(1, 61)]
    assert [loss.quote.source for loss in one.losses] == ["59"]


# --- Between two sides. ---

SIDES = {"options": ["It stays.", "I change it."], "suggested": 1}
WAY = "I change it, and the old words stay below."


def two(way: dict[str, Any], gives: dict[str, Any], **more: Any) -> Batch:
    both: dict[str, Any] = {
        "It stays.": [lost(3, "change it")],
        "I change it.": [lost(2, "never change")],
    }
    row: dict[str, Any] = {"pair": 1, "way": WAY, "reason": "Both is there.", "found": True} | way
    return ask({
        "contradiction": found(raw("Which?", *BOTH, **SIDES)),
        "between": {"pairs": [row]}, "against": both | gives, **more,
    })  # fmt: skip


def test_for_a_contradiction_a_way_that_keeps_more_of_both_is_suggested() -> None:
    (one,) = two({}, {WAY: [lost(2, "never", state="in part")]}).questions
    assert suggested(one) == WAY and len(one.options) == 3
    assert one.reason == "Both is there."


@pytest.mark.parametrize(
    ("way", "gives"),
    [
        ({"found": False}, {}),
        ({}, {WAY: [lost(2, "never"), lost(3, "every day")]}),
        ({"way": "I change it."}, {}),
        ({"pair": 7}, {}),
    ],
)
def test_a_way_that_keeps_no_more_is_not(way: dict[str, Any], gives: dict[str, Any]) -> None:
    batch = two(way, gives)
    assert suggested(batch.questions[0]) == "It stays." and len(batch.questions[0].options) == 2
    assert "TAKE CARE, this goes against your own words" in flat(page(batch))


def test_even_a_question_in_our_own_words_gets_such_a_way() -> None:
    row = raw("Which?", *BOTH, options=["Only one."])  # Can't be used, so code asks instead.
    replies = {
        "contradiction": found(row),
        "against": {
            '"It must never change."': [lost(3, "change it")],
            '"I want to change it every day."': [lost(2, "never change")],
        },
        "between": {"pairs": [{"pair": 1, "way": WAY, "reason": "Both is there.", "found": True}]},
    }
    (one,) = ask(replies).questions
    assert suggested(one) == WAY and len(one.options) == 3


def test_every_number_still_means_the_same_answer_after_one_is_added() -> None:
    """Also in a question that depends on this one, and in a suggestion that does."""
    looking = questions.Looking(Model({}), sentences(IDEA))
    for new in ("Aa.", "Bb.", "Cc.", "Dd.", "Ee."):  # Wherever it lands among the others.
        rows = [raw("One?", options=["This.", "That.", "Those."], simpler=2), raw("Two?")]
        made = [looking.made(row, "vague") for row in rows]
        one, two = (questions._Found(row) for row in made if isinstance(row, Question))
        texts = one.question.options
        two.after, two.when = one, (1, 3)
        two.instead = [(one, (2, 3), 1, "So.", None)]
        one.instead = [(two, (1,), 3, "So.", 1)]
        looking.found = [one, two]
        looking.add(one, new)
        now = one.question.options
        assert len(now) == 4 and {*now} == {*texts, new}
        assert suggested(one.question) == "This."
        assert now[(one.question.simpler or 0) - 1] == "That."
        assert [now[n - 1] for n in two.when] == [one for one in now if one in (texts[0], texts[2])]
        ((_, when, pick, _, _),) = two.instead
        assert {now[n - 1] for n in when} == {texts[1], texts[2]} and pick == 1
        ((_, when, pick, _, simpler),) = one.instead
        assert (when, now[pick - 1], now[(simpler or 0) - 1]) == ((1,), texts[2], texts[0])


# --- Suggestions that don't fit together. ---


def test_a_clash_is_settled_by_another_answer_before_anybody_sees_it() -> None:
    clash = {"clashes": [{"questions": [1, 2], "why": "A phone has no paper."}]}

    class Once(Model):
        async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
            if self.asked.count("fit again") == 1 and schema["title"] == "fit again":
                self.replies["fit again"] = {}
            return await super().__call__(prompt, schema, seed)

    model = Once({
        "vague": found(raw("First?", options=["Phone.", "Paper."])),
        "missing": found(raw("Second?", options=["Paper only.", "Screen only."])),
        "fit": clash, "fit again": clash,
        "another": {"suggested": 0, "new": "Screen only.", "reason": "It is on the phone."},
    })  # fmt: skip
    batch = asyncio.run(ask_about(IDEA, model, "scripted"))
    assert [suggested(one) for one in batch.questions] == ["Phone.", "Screen only."]
    assert "A phone has no paper." in model.prompts["another"]
    assert "Phone." in model.prompts["another"]
    assert "DON'T FIT" not in page(batch) and not batch.unfit


def test_what_the_owner_sees_already_is_only_told() -> None:
    one = Question(
        id="Q1", kind="vague", text="One?", options=("A.", "B."), suggested=1, reason="It fits.",
        matters="wrong",
    )  # fmt: skip
    first = Batch(
        model="scripted", said=sentences(IDEA),
        questions=(one, one.model_copy(update={"id": "Q2", "text": "Two?"})), more=("missing",),
    )  # fmt: skip
    clash = {"clashes": [{"questions": [1, 2], "why": "No."}]}
    model = Model({"fit": clash, "fit again": clash, "missing": found(raw("Three?"))})
    batch = asyncio.run(ask_more(IDEA, first, model))
    assert batch.questions[:2] == first.questions
    assert "OUR SUGGESTIONS DON'T FIT TOGETHER HERE: One? / Two?" in flat(page(batch))


def test_a_detail_without_a_suggestion_can_not_be_left_to_us() -> None:
    simple = raw("Which list?", detail=True, reason="It keeps the program simple.")
    batch = ask({"vague": found(raw("Big?", detail=True), simple)})
    assert [one.suggested is None for one in batch.questions] == [False, True]
    assert [one.how for one in chosen(batch, LEAVE, "b")] == ["details", "option"]
    assert [one.how for one in chosen(batch, "a", LEAVE, "b")] == ["option", "option"]


def test_what_has_no_room_and_no_suggestion_is_named_as_open() -> None:
    rows = [raw(f"Number {n}?", options=[f"It is {n}.", "None."]) for n in range(9)]
    last = raw("The last one?", detail=True, reason="It keeps the program simple.")
    batch = ask({"missing": found(*rows, last)})
    assert [one.text for one in batch.later] == ["Number 8?"]
    assert batch.still_open == ("The last one?",) and not batch.waiting


@pytest.mark.parametrize(
    ("reason", "good"),
    [
        ("Nothing gets mixed up, making the logic simpler and more reliable for a small tool.", 0),
        ("It keeps the program simple.", 0),
        ("This is simpler.", 0),
        ("It is the easiest approach.", 0),
        ("A simple design is best.", 0),
        ("It makes it easier to see who pays.", 1),
        ("A simple list shows all at a glance.", 1),
        ("It is simpler for you, because nobody has to remember a word.", 1),
        ("The program is easier to use on a small screen.", 1),
        ("It is easy to check by hand.", 1),
    ],
)
def test_simple_is_only_a_reason_if_it_is_simple_for_them(reason: str, good: int) -> None:
    assert (questions._bad_reason(reason) == "") is bool(good)
    assert good or questions._bad_reason(reason) == EASY


# --- The order. ---


def test_what_the_program_is_for_comes_first_and_side_issues_last() -> None:
    rows = [raw("Two windows?", matters="useless"), raw("Small?", matters="comfort"),
            raw("Which list?", matters="comfort"), raw("When?", detail=True)]  # fmt: skip
    ranks = {"Two windows?": "side", "Which list?": "purpose", "When?": "purpose"}
    model = Model({"missing": found(*rows), "order": ranks})
    batch = asyncio.run(ask_about(IDEA, model, "scripted"))
    assert [one.text for one in batch.questions] == [
        "Which list?", "Small?", "When?", "Two windows?",
    ]  # fmt: skip
    assert [one.detail for one in batch.questions] == [False, False, True, True]
    assert all(one["question"] in model.prompts["order"] for one in rows)


def test_neither_a_contradiction_nor_a_basic_thing_is_a_side_issue() -> None:
    said = [{"name": n, "number": 1, "words": "I want a list"} for n in questions.BASICS]
    batch = ask({
        "contradiction": found(raw("Which?", *BOTH, **SIDES)),
        "basics": {"basics": said[1:]}, "open": {"purpose": raw("What for?", about=[])},
        "order": {"Which?": "side", "What for?": "side"},
    })  # fmt: skip
    assert [one.detail for one in batch.questions] == [False, False]


def test_a_side_issue_is_not_shown_before_we_know_what_else_there_is() -> None:
    model = Model({
        "vague": found(raw("Two windows?")), "missing": found(raw("Which list?")),
        "order": {"Two windows?": "side", "Which list?": "purpose"},
    })  # fmt: skip
    first = asyncio.run(ask_first(IDEA, model, "scripted"))
    assert [one.text for one in first.questions] == ["Which list?"]
    whole = asyncio.run(ask_more(IDEA, first, model))
    assert [one.text for one in whole.questions] == ["Which list?", "Two windows?"]


def test_nobody_hides_that_the_order_is_only_a_guess() -> None:
    batch = ask({"missing": found(raw("One?"), raw("Two?")), "order": None})
    assert [one.text for one in batch.questions] == ["One?", "Two?"]
    assert "we did not look for: which questions matter most." in flat(page(batch))


# --- Amounts. ---


def test_the_nearest_cent_is_put_right_without_a_model() -> None:
    test = "Given 10.01666, if it shows 10.01, that is right. If it shows 10.01666, it is not."
    options = ["To the nearest cent, such as 10.01.", "Exactly, such as 10.016666666666667."]
    row = raw("Round?", options=options)
    order = questions._mixed(options)
    promised = {"number": order.index(options[0]) + 1, "promise": True, "line": "It rounds."}
    batch = ask({"missing": found(row), "promises": {"sentences": [promised | {"test": test}]}})
    (one,) = batch.questions
    assert set(one.options) == {"To the nearest cent, such as 10.02.", options[1]}
    assert "if it shows 10.02, that is right" in one.promises[0].test and not one.wrong


@pytest.mark.parametrize(
    ("text", "after"),
    [
        ("10.01666 to the nearest cent is 10.01.", "10.01666 to the nearest cent is 10.02."),
        ("Rounded, 3,3349 is 3,34.", "Rounded, 3,3349 is 3,33."),
        ("Rounded down, 10.01666 is 10.01.", None),  # That is what it says.
        ("Rounded, 0.125 is 0.12.", None),  # Right in the middle, both are right.
        ("Rounded, 10.01666 is 10.02.", None),
        ("The rate is 1.0867 and it costs 1.08.", None),  # Nobody speaks of rounding.
        ("Rounded, 10.01666 is 10.", None),
    ],
)
def test_only_what_is_surely_wrong_is_changed(text: str, after: str | None) -> None:
    group = amounts.Group([text])
    asyncio.run(amounts.check([group], Model({})))
    assert group.texts == [after or text] and not group.wrong


@pytest.mark.parametrize(
    ("calculation", "result"),
    [
        ("80 / 4", 20), ("(120 + 30) / 3 - 10", 40), ("1,000.50 * 2", 2001), ("10,5 + 1", 11.5),
        ("-3 + 5", 2), ("6 \u00d7 7", 42), ("8 \u00f7 2", 4),
        ("1 / 0", None), ("2 ** 9", None), ("__import__('os')", None), ("", None), ("80 4", None),
        ("9" * 300, None), ("(" * 90 + "1" + ")" * 90 + " + 1", 2), ("half of 80", None),
    ],
)  # fmt: skip
def test_only_plain_calculations_are_worked_out(calculation: str, result: float | None) -> None:
    exact = amounts.worked_out(calculation)
    assert exact is None if result is None else exact is not None and float(exact) == result


def worked(calculation: str, gives: str, number: int = 1) -> dict[str, Any]:
    return {"number": number, "calculation": calculation, "gives": gives}


def checked(text: str, *rows: dict[str, Any], again: str = "") -> amounts.Group:
    replies: dict[str, Any] = {"amounts": {"calculations": list(rows)}}
    if again:
        replies["amounts again"] = {"texts": [{"number": 1, "text": again}]}
    group = amounts.Group([text])
    assert asyncio.run(amounts.check([group], Model(replies)))
    return group


@pytest.mark.parametrize(
    ("text", "calculation", "gives"),
    [
        ("80 for four people is 20 each.", "80 / 4", "20"),
        ("10.00 for three is 3.33 each.", "10.00 / 3", "3.33"),
        ("10.00 for three: Ana pays 3.34, the others 3.33.", "10.00 / 3", "3.34"),
        ("10.00 for three is 3.34, with the odd cent.", "10.00 / 3", "3.34"),
        ("100 for three is about 34.", "100 / 3", "34"),
        # What proves nothing: a number that isn't there, or a calculation without any of the text.
        ("80 for four people is 20 each.", "80 / 2", "40"),
        ("80 for four people is 20 each.", "9 / 3", "20"),
        ("80 for four people is 20 each.", "80", "20"),
        ("80 for four people is 20 each.", "eighty by four", "20"),
    ],
)
def test_what_comes_out_is_left_alone(text: str, calculation: str, gives: str) -> None:
    group = checked(text, worked(calculation, gives))
    assert (group.texts, group.wrong) == ([text], [])


def test_a_wrong_result_is_corrected_and_worked_out_again() -> None:
    class Second(Model):
        async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
            now = "25" if "is 25 each" in prompt else "20"
            self.replies["amounts"] = {"calculations": [worked("100 / 4", now)]}
            return await super().__call__(prompt, schema, seed)

    texts = [{"number": 1, "text": "100 for four people is 25 each."}]
    model, group = (
        Second({"amounts again": {"texts": texts}}),
        amounts.Group(["100 for four people is 20 each."]),
    )
    asyncio.run(amounts.check([group], model))
    assert (group.texts, group.wrong) == (["100 for four people is 25 each."], [])
    assert "100 / 4 is 25, and not 20" in model.prompts["amounts again"]
    assert model.asked == ["amounts", "amounts again", "amounts"]


@pytest.mark.parametrize(
    "again", ["", "100 for four friends is 25 each.", "100 for four people is 20 each."]
)
def test_what_does_not_come_out_is_marked_and_no_word_is_changed(again: str) -> None:
    text = "100 for four people is 20 each."
    group = checked(text, worked("100 / 4", "20"), again=again)
    assert (group.texts, group.wrong) == ([text], ["100 / 4 is 25, and not 20"])


def test_a_calculation_that_stands_there_needs_no_model() -> None:
    group = checked("It says 30 + 25 = 50.")
    assert group.wrong == ["30 + 25 is 55, and not 50"]


# --- What can't be built. ---


@pytest.mark.parametrize(
    ("sentence", "words", "needs", "marked"),
    [
        ("I don't want to install anything except Python.", "install anything", "extra", 0),
        ("I don't want to install anything except Python.", "except Python", "extra", 0),
        ("It must work without the internet.", "without the internet", "internet", 0),
        ("Nobody else can read it.", "Nobody else can read it", "extra", 1),  # It has to be locked.
        ("I want to plug in a USB stick.", "USB stick", "device", 0),
        ("I want to scan the box.", "scan the box", "device", 1),
        ("It rings on Sunday.", "It rings", "message", 1),
        ("It rings on Sunday.", "It calls me", "message", 0),  # Nobody wrote that.
        ("It rings on Sunday.", "", "message", 0),
    ],
)
def test_only_what_somebody_asks_for_is_marked(
    sentence: str, words: str, needs: str, marked: int
) -> None:
    reply = {"able": {"things": [{"number": 1, "words": words, "needs": needs}]}}
    found, replied = asyncio.run(able.beyond([sentence], Model(reply)))
    assert replied and found == ({0: needs} if marked else {})


def test_the_page_says_which_numbers_do_not_come_out() -> None:
    options = ["Shared, such as 100 for four, 20 each.", "Not shared."]
    row = raw("Shared?", options=options, about=[{"number": 1, "words": "my books"}])
    batch = ask({"missing": found(row), "amounts": {"calculations": [worked("100 / 4", "20")]}})
    told = "THE NUMBERS HERE DON'T COME OUT: 100 / 4 is 25, and not 20. Please check them yourself."
    assert told in flat(page(batch))
    assert "amounts that don't come out" in ask({"missing": found(row), "amounts": None}).not_looked


def test_the_charter_corrects_an_example_and_never_the_line_itself() -> None:
    text = "It rounds 10.01666 to the nearest cent, 10.01."
    rows = [
        line(text, (1, "my books"), example="Given 10.01666, it shows 10.01."),
        line("It shares.", (1, "my books"), example="100 for four people is 20 each."),
    ]
    replies = {
        "charter": {"lines": rows},
        "amounts": {"calculations": [worked("100 / 4", "20", 2)]},
    }
    made = drafted(replies)
    first, second = made.lines
    assert (first.text, first.example) == (text, "Given 10.01666, it shows 10.02.")
    assert second.wrong == ("100 / 4 is 25, and not 20",) and not first.wrong
    assert "COME OUT: 100 / 4 is 25, and not 20. Please" in flat(charter.page(made))
    unlooked = drafted(replies | {"amounts": None})
    assert "amounts that don't come out" in unlooked.not_looked


def test_what_the_owner_does_and_then_sees_is_worked_out_together() -> None:
    made = signed("It shares.")
    one = step(1, do="Type 100 for four people.", see="It shows 20 each.")
    amount = {"calculations": [worked("100 / 4", "20")]}
    right = {"number": 1, "text": f"Type 100 for four people. {SEE} It shows 25 each."}
    plan, model = cut(made, one, amounts=amount)
    assert plan.steps[0].wrong == ("100 / 4 is 25, and not 20",)
    assert "! THE NUMBERS HERE DON'T COME OUT: 100 / 4" in flat(steps.page(plan, made))
    model.replies["amounts again"] = {"texts": [right]}
    plan = asyncio.run(steps.cut(made, model))
    assert (plan.steps[0].do, plan.steps[0].see) == (one["do"], "It shows 25 each.")
    plan, _ = cut(made, one, amounts=None)
    assert "did not look for: amounts that don't come out." in flat(steps.page(plan, made))
