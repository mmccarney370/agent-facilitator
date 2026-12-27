"""The answers taken together, the charter and the command. Every reply is scripted."""

import asyncio
import json
import re
import runpy
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from test_planner_questions import BOTH, IDEA, Model, chosen, flat, found, letter, raw

from facilitator import cli
from facilitator.planner import able, charter, command, gaps
from facilitator.planner.answers import WIDTH, answer, page
from facilitator.planner.charter import Charter, NotSigned, draft, load_signed, sign, why_not
from facilitator.planner.lines import Line
from facilitator.planner.questions import MOST, Unfit, ask_about
from facilitator.planner.scripted import Scripted
from facilitator.planner.second import go_over
from facilitator.planner.talk import LEAVE, Said, Talk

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


def keep_all(made: Charter) -> tuple[str, ...]:
    return tuple(charter.mark(one, made) for one in charter.undecided(made))


def with_own(made: Charter, own: Any, replies: dict[str, Any] | None = None) -> Charter:
    return asyncio.run(charter.reworded(made, own, Model(replies or {})))


def drafted(replies: dict[str, Any], *options: str) -> Charter:
    talk, model = talk_of(replies, *options)
    return asyncio.run(draft(talk, model))


# Up to the charter. The third answer brings up both questions of the second batch.
SHARED = ("a", "b", "I want to type exact amounts.", "any", "a", "later", LEAVE, "a", "b")
KEEP = ("keep 1", "keep 2", "keep 3", "keep 4")  # The lines that need a decision.
SEVEN = tuple(f"sign {n}" for n in range(1, 8))
# The tests in code: something about three of them is doubtful, so the owner decides.
CODED = ("right 9", "right 16", "leave 21", "sign")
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
    assert 'From your sentence 1: "I want a list of my books."' in shown  # All of it.
    assert 'From your answer to question 1: "This one."' in shown
    assert 'From our suggestion for question 2: "This one."' in shown
    places = [shown.index(one) for one in ("YOUR WORDS", "WHAT YOU LEFT TO US", "It does that")]
    assert places == sorted(places)


def test_no_answer_and_no_suggestion_gets_lost() -> None:
    """Also if the model writes no line about it, or none at all."""
    rows = {"vague": found(*(raw(f"Case {n}?", detail=True) for n in range(10)))}
    typed = ["My own words.", THAT, "any", "later", LEAVE, *[THIS] * 3]
    result = drafted(rows, *typed)
    told = {one.text: one.group for one in result.lines}
    assert told["Case 0? My own words."] == "yours"
    assert told["Case 1? That one."] == "yours"
    ours = [group for group in told.values() if group in ("ours", "decide")]
    # "any" and four details were left to us. Two were never asked, and they change a result.
    assert (ours.count("ours"), ours.count("decide")) == (5, 2)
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


# --- What each line alone doesn't show. ---

UNEVEN, FEWEST = "Costs are shared.", "It takes as few steps as possible."


def lined(*texts: str) -> dict[str, Any]:
    return {"charter": {"lines": [line(one, (1, "my books")) for one in texts]}}


def test_every_line_is_looked_at_with_every_other_one() -> None:
    model = Model({})
    lines = [Line(group="yours", text=f"Line {n}.") for n in "abcde"]
    seen = gaps.Seen()
    assert asyncio.run(gaps.cases(lines, model, seen=seen)) == ([], [])
    assert len(seen.found) == 10 and model.asked.count("pairs") == 4
    more = [*lines, Line(group="yours", text="Line f.")]
    asyncio.run(gaps.cases(more, model, seen=seen))
    # Only the new pairs, all in one call: the new line with each of the others.
    assert len(seen.found) == 15 and model.asked.count("pairs") == 5
    last = model.prompts["pairs"]
    assert "Take this one of them:\n\nLine f.\n" in last
    assert re.findall(r"^\d\. (.*)$", last, re.MULTILINE) == [f"Line {n}." for n in "abcde"]


@pytest.mark.parametrize(
    "reply", [{"pairs": []}, {"pairs": [{"number": 2, "open": True}]}, None, {"pairs": ["no"]}]
)
def test_a_pair_without_a_usable_reply_is_named_and_blocks_the_signature(reply: Any) -> None:
    result = drafted(TWO | {"pairs": reply}, THIS, THAT)
    assert "cases that 1 of 1 pairs of lines leave open" in flat(charter.page(result))
    with pytest.raises(ValueError, match="can't be signed"):
        sign(result)


class Pairs:
    """Passes everything on, and writes down which pairs of lines were asked about."""

    def __init__(self, ask: Any) -> None:
        self.ask, self.asked = ask, Counter[frozenset[str]]()
        self.open = set[frozenset[str]]()

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> Any:
        reply = await self.ask(prompt, schema, seed)
        if schema["title"] == "pairs":
            one = prompt.split("Take this one of them:\n\n")[1].split("\n\n")[0]
            others = prompt.split("one after the other:\n\n")[1].split("\n\n")[0]
            by = {int(n): text for n, text in re.findall(r"^(\d+)\. (.*)$", others, re.MULTILINE)}
            self.asked.update(frozenset((one, two)) for two in by.values())
            for row in reply["pairs"]:
                if row["open"]:
                    self.open.add(frozenset((one, by[row["number"]])))
        return reply


def every_pair(made: Charter) -> set[frozenset[str]]:
    texts = [one.text for one in made.lines]
    return {frozenset((a, b)) for n, a in enumerate(texts) for b in texts[n + 1 :]}


@pytest.mark.parametrize(
    ("name", "typed"),
    [
        ("shared-costs", (*KEEP, "sign", "stop")),
        (
            "shared-costs",
            ("fix 5", "It is mine.", "Try.", "add", "And this.", "", *KEEP, "sign", "stop"),
        ),
        ("shared-costs", ("decide 2", "a", "keep 1", "keep 3", "keep 4", "sign", "stop")),
        ("very-vague", ("sign",)),
        ("contradicts-itself", ("sign",)),
    ],
)
def test_every_pair_of_lines_in_the_signed_charter_was_looked_at_once(
    name: str, typed: tuple[str, ...], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Also what the answers promise, what always holds, and the owner's own lines."""
    watching: list[Pairs] = []

    def scripted(replies: Any) -> Pairs:
        watching.append(Pairs(Scripted(replies)))
        return watching[-1]

    monkeypatch.setattr(command, "Scripted", scripted)
    first = tuple(runpy.run_path(str(EXAMPLES / "show.py"))["TYPED"][name])
    made = load_signed(run(name, tmp_path, *first, *typed))
    (pairs,) = watching
    every = every_pair(made)
    assert len(every) == made.pairs == len(made.lines) * (len(made.lines) - 1) // 2
    assert every <= pairs.asked.keys()
    # Again only if it was open, to see whether an answer has settled it.
    assert {pair for pair, times in pairs.asked.items() if times > 1} <= pairs.open
    assert f"We looked at {made.pairs} of {made.pairs} pairs" in flat(charter.page(made))


def test_a_charter_with_a_pair_that_nobody_looked_at_cannot_be_signed() -> None:
    result = drafted(TWO, THIS, THAT)
    assert result.pairs == result.all_pairs == 1 and sign(result).signature
    with pytest.raises(ValueError, match="1 of 1 pairs of lines were not looked at"):
        sign(result.model_copy(update={"pairs": 0}))


def test_a_case_that_an_own_line_opens_is_named_and_its_rule_follows_the_new_words() -> None:
    rule = {"text": "Nothing gets lost.", "test": "Add, then remove.", "lines": [1]}
    result = drafted(lined("It adds books.") | {"always": {"rules": [rule]}})
    opened = {"pairs": [{"number": 2, "open": True, "case": "Both at once."}]}
    own = {"It adds books.": charter.Own("It adds my books.", "Add one.")}
    changed = with_own(result, own, {"pairs": opened})
    assert changed.open_cases == ("Both at once.",)
    assert changed.lines[-1].follows == ("It adds my books.",)
    for failing in ("pairs", "able"):  # Without a look at them, they can't be signed.
        with pytest.raises(ValueError, match="can't be signed"):
            sign(with_own(result, own, {failing: None}))


def test_a_case_between_two_lines_is_asked_and_then_suggested_and_never_lost() -> None:
    opened = {"pairs": [{"number": 2, "open": True, "case": "Both at once, 3 and 4."}]}
    asked = raw("What happens with both?", (4, THIS), (5, THAT), case=1)
    talk, model = talk_of(TWO | {"pairs": opened, "cases": found(asked)}, THIS, THAT)
    second = asyncio.run(go_over(talk, model))
    assert [one.kind for one in second.questions] == ["gap"]
    assert "Nothing says what happens here" in page(second)
    assert "Case 1: Both at once, 3 and 4." in model.prompts["cases"]
    small = model.replies | {"cases": found({**asked, "matters": "comfort"})}
    assert not asyncio.run(go_over(talk, Model(small))).questions  # No reason to ask again.
    # Without a second batch we suggest something, and it stands apart from what they chose.
    result = asyncio.run(draft(talk, model))
    (ours,) = (one for one in result.lines if one.group == "decide")
    assert ours.text == "What happens with both? This one."
    assert "We did not ask you" in charter.page(result)
    # Without a usable question the case itself is shown.
    model = Model(model.replies | {"cases": None})
    result = asyncio.run(draft(talk, model))
    assert result.open_cases == ("Both at once, 3 and 4.",)
    assert "NOTHING SAYS WHAT HAPPENS HERE" in charter.page(result)


def test_an_answer_that_settles_a_case_is_heard() -> None:
    """The memory of the pairs may only keep that there was no case."""
    seen = gaps.Seen({frozenset(("a", "b")): "A case.", frozenset(("a", "c")): ""})
    lines = [Line(group="yours", text=one) for one in "abc"]
    assert asyncio.run(gaps.cases(lines, Model({}), seen=seen)) == ([], [])
    assert set(seen.found.values()) == {""}


def test_what_calculates_has_to_say_how_it_is_rounded() -> None:
    lines = [Line(group="yours", text=UNEVEN), Line(group="yours", text="It lists books.")]
    ((case,), _) = asyncio.run(gaps.cases(lines, Model({})))
    assert gaps.NOT_ROUNDED in case and UNEVEN in case and "books" not in case
    for settled, many in ((True, 0), (False, 1)):
        row = {"number": 1, "settled": settled, "case": "10.00 for three."}
        cases, _ = asyncio.run(gaps.cases(lines, Model({"rounding": {"lines": [row]}})))
        assert cases == ["10.00 for three."][:many]


LIMIT = {"within": "Up to 15 people.", "beyond": "It says so.", "test": "Try every way."}


@pytest.mark.parametrize(
    ("row", "shown"),
    [
        (
            LIMIT | {"most": True},
            "WE ADD HOW FAR THIS HOLDS: Up to 15 people. Beyond that: It says",
        ),
        (LIMIT | {"most": True, "test": ""}, "NOT CHECKED: it promises the most or the least"),
        (LIMIT | {"most": True, "within": "Always."}, "NOT CHECKED: it promises the most"),
        ({}, "NOT CHECKED: it promises the most or the least"),
        ({"most": False}, ""),
    ],
)
def test_the_most_and_the_least_say_how_far_they_hold(row: dict[str, Any], shown: str) -> None:
    replies = {"limits": {"lines": [row | {"number": 1}] if row else []}}
    text = flat(charter.page(drafted(lined(FEWEST) | replies)))
    assert shown in text if shown else "it promises the most" not in text


@pytest.mark.parametrize("text", ["At most 5 books.", "It keeps at least one.", "It lists books."])
def test_a_limit_is_no_promise_of_the_most(text: str) -> None:
    assert not gaps.MOST.search(text)
    assert gaps.MOST.search(FEWEST) and gaps.MOST.search("The shortest way.")


def test_what_always_holds_stands_apart_and_names_its_lines() -> None:
    rule = {"text": "Nothing gets lost.", "test": "Add, then remove.", "lines": [2, 9, 2]}
    replies = lined("It adds books.", "It removes books.") | {"always": {"rules": [rule]}}
    result = drafted(replies)
    assert [(one.group, one.follows) for one in result.lines][-1:] == [
        ("always", ("It removes books.",))
    ]
    assert "It follows from line 2." in charter.page(result)
    nothing = {"always": {"rules": [rule | {"lines": [9]}, rule | {"text": ""}]}}
    assert len(drafted(replies | nothing).lines) == 2
    assert "what always has to hold" in charter.page(drafted(replies | {"always": None}))


# --- What needs a decision, and what is small. ---


def with_a_case(**changed: Any) -> tuple[Any, Model]:
    opened = {"pairs": [{"number": 2, "open": True, "case": "Both at once, 3 and 4."}]}
    asked = {**raw("What happens with both?", (4, THIS), (5, THAT), case=1), **changed}
    return talk_of(TWO | {"pairs": opened, "cases": found(asked)}, THIS, THAT)


@pytest.mark.parametrize(
    ("changed", "group"),
    [
        ({"matters": "wrong"}, "decide"),
        ({"matters": "useless"}, "decide"),
        ({"matters": "wrong", "detail": True}, "decide"),  # Little work, but another result.
        ({"matters": "comfort"}, "ours"),
    ],
)
def test_only_what_changes_no_result_is_small_and_both_show_the_other_answers(
    changed: dict[str, Any], group: str
) -> None:
    talk, model = with_a_case(**changed)
    result = asyncio.run(draft(talk, model))
    (line,) = (one for one in result.lines if one.group in ("decide", "ours"))
    assert line.group == group
    shown = flat(charter.page(result))
    assert "You could choose instead: That one." in shown
    assert ("Please decide: line 1." in shown) == (group == "decide")
    assert ("Small things: line 3." in shown) == (group == "ours")
    assert ("Why we took it:" in shown) == (group == "decide")


@pytest.mark.parametrize("name", ["shared-costs", "very-vague", "contradicts-itself"])
def test_the_overview_leaves_no_line_out(name: str) -> None:
    text = (EXAMPLES / f"{name}-3-charter.txt").read_text()
    top = text.index("WHERE YOU ARE NEEDED")
    rows = flat(text[top : text.index("\n\n", text.index("  - ", top))]).split(" - ")[1:]
    named = list[int]()
    for row in rows:
        numbers = re.match(r"[^:]*: lines? ((?:\d+(?: to \d+)?(?:, )?)+)", row)
        assert numbers
        for run in numbers[1].split(", "):
            first, _, last = run.partition(" to ")
            named += range(int(first), int(last or first) + 1)
    lines = [int(n) for n in re.findall(r"^ *(\d+)\. ", text, re.MULTILINE)]
    assert sorted(named) == lines == list(range(1, len(lines) + 1))


def test_the_owners_choice_replaces_our_suggestion_and_stays() -> None:
    talk, model = with_a_case()
    before = asyncio.run(draft(talk, model))
    (ours,) = before.ours
    talk = talk.decided_later(ours.question, Said(question="", how="option", option=2, words="X."))
    after = asyncio.run(draft(talk, model))
    assert not after.ours and not any(one.group == "decide" for one in after.lines)
    (line,) = (one for one in after.lines if "What happens with both?" in one.text)
    assert (line.group, line.text) == ("yours", "What happens with both? X.")
    assert 'From what you decided here, about "What happens with both?": "X."' in flat(
        charter.page(after)
    )
    # Deciding again replaces it, and another answer to what it was about takes it back.
    (id,) = (one.source for one in after.said if one.words == "X.")
    again = ours.question.model_copy(update={"id": id})
    talk = talk.decided_later(again, Said(question="", how="option", option=1, words="Y."))
    assert [one.words for one in talk.statements() if one.asked == again.text] == ["Y."]
    source = ours.question.about[0].source
    assert not [one for one in talk.without(source).statements() if one.asked == again.text]


# --- What the tool can't build yet. ---


def test_what_cannot_be_built_is_said_at_the_question() -> None:
    row = raw("Where?", options=["On a phone.", "On a laptop."], suggested=1)
    model = Model({"missing": found(row)})
    batch = asyncio.run(ask_about(IDEA + " I read on my tablet.", model, "scripted"))
    shown = flat(page(batch))
    a, b = (letter(batch.questions[0], text) for text in ("On a phone.", "On a laptop."))
    assert f"THE TOOL CAN'T BUILD THIS YET: {a} needs a phone or a tablet." in shown
    assert f"What it can build now is {b}." in shown
    assert "I read on my tablet. ! THE TOOL CAN'T BUILD THIS YET" in shown
    # The words are only a sign. The model may know better, and it may see more than they do.
    things = [
        {"number": 1, "needs": "nothing"},
        {"number": 2, "words": batch.questions[0].options[1], "needs": "extra"},
    ]
    batch = asyncio.run(
        ask_about(IDEA, Model({"missing": found(row), "able": {"things": things}}), "scripted")
    )
    ((one,),) = (one.beyond for one in batch.questions)
    assert (one.what, one.needs) == ("2", "extra")


def test_a_line_from_words_without_their_not_is_written_again_or_marked() -> None:
    wrong = line("It changes.", (2, "change"))
    right = line("It never changes.", (2, "It must never change"))
    replies = TWO | {"charter": {"lines": [line("It lists.", (1, "my books")), wrong]}}
    talk, model = talk_of(replies | {"charter again": {"lines": [right]}}, THIS, THAT)
    result = asyncio.run(draft(talk, model))
    assert [one.text for one in result.lines][:2] == ["It lists.", "It never changes."]
    prompt = model.prompts["charter again"]
    assert "It changes." in prompt and "It lists." not in prompt
    assert 'without the "never" that belongs to them' in prompt
    assert "Perhaps the wrong way round" not in charter.page(result)

    # If it comes back no better, the line stays, and the page warns about it.
    worse: list[dict[str, Any] | None] = [{"lines": [wrong]}, {"lines": []}, None]
    for again in worse:
        talk, model = talk_of(replies | {"charter again": again}, THIS, THAT)
        result = asyncio.run(draft(talk, model))
        shown = flat(charter.page(result))
        assert "Perhaps the wrong way round: line 2." in shown
        assert 'It changes. From your sentence 2: "It must never change." TAKE CARE: your' in shown

    # Two quotes from one sentence count together.
    both = line("It does.", (2, "never"), (2, "change"))
    talk, model = talk_of(TWO | {"charter": {"lines": [both]}}, THIS, THAT)
    asyncio.run(draft(talk, model))
    assert "charter again" not in model.asked


@pytest.mark.parametrize(
    ("words", "needs"),
    [
        ("a trading card game with animations and pictures", "window"),
        ("drag cards onto a board", "window"),
        ("it should have nice pictures", "window"),
        ("scan with the webcam", "device"),
        ("text me when it's done", "message"),
        ("It sends you a message when something is due", "message"),
        ("play against friends online", "internet"),
        ("log in with google", "account"),
        ("play a sound when i win", "extra"),
        ("it doesnt need the internet, but i want a website", "browser"),
        ("dont send emails but text me", "message"),
        ("no website please", ""),
        ("it works without the internet", ""),
        ("draw a card and play it", ""),
        ("read a text file and print the table", ""),
    ],
)
def test_words_that_point_to_what_the_tool_cant_build(words: str, needs: str) -> None:
    assert able.sign(words) == needs


def test_a_word_that_the_model_talks_away_is_still_named() -> None:
    idea = "I want a card game with animations. It has a list of cards."
    nothing = {"able": {"things": [{"number": n, "needs": "nothing"} for n in range(1, 9)]}}
    batch = asyncio.run(ask_about(idea, Model(nothing), "scripted"))
    shown = flat(page(batch))
    assert not batch.beyond
    assert "animations. ! This sounds as if it needs a window of its own on the screen." in shown
    assert shown.count("The model says it doesn't") == 1
    result = drafted(lined("It shows animations.", "It lists books.") | nothing)
    assert not any(one.beyond for one in result.lines)
    assert flat(charter.page(result)).count("This sounds as if it needs a window") == 1


def test_own_words_about_a_phone_are_warned_about_at_once() -> None:
    told: list[str] = []
    batch = asyncio.run(ask_about(IDEA, Model(TWO), "scripted"))
    typed = iter(["I want it on my phone.", "a"])
    answer(batch, lambda _: next(typed), tell=told.append)
    assert any("the tool can't build that yet" in one for one in told)


def test_a_charter_names_the_lines_that_cannot_be_built() -> None:
    result = drafted(lined("It runs on a phone.", "It lists books."))
    assert "It is about line 1." in flat(charter.page(result))
    assert sign(result).signature
    own = with_own(result, {"It runs on a phone.": charter.Own("It sends an e-mail.")})
    assert [one.beyond for one in own.lines] == ["message", ""]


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
    """Only what the owner had seen already can still not fit. All else was changed before."""
    talk, model = talk_of(TWO, THIS, THAT)
    unfit = (Unfit(questions=("Q1", "Q2"), why="They don't."),)
    first = talk.batches[0].model_copy(update={"unfit": unfit})
    for typed, blocked in ((("any", "any"), True), (("any", "b"), False)):
        talk = Talk(batches=(first,), answers=chosen(first, *typed))
        reasons = why_not(asyncio.run(draft(talk, model)))
        assert ("Our own suggestions don't fit" in " ".join(reasons)) is blocked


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


def test_only_the_word_sign_signs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = run("shared-costs", tmp_path, *SHARED, *KEEP, "", "yes", "y", "stop")
    assert not path.exists()
    assert "Not signed. Your answers are kept." in capsys.readouterr().out
    path = run("shared-costs", tmp_path, "", "sign", "stop")
    assert load_signed(path).model == "scripted"
    assert path.with_suffix(".txt").read_text().rstrip().endswith(load_signed(path).signature[:16])


def test_an_answer_can_be_changed_and_a_line_reworded(tmp_path: Path) -> None:
    fixed = ("fix 2", "It shows who owes what.", "Ana paid 10.00 for Ben. It shows: Ben, 10.00.")
    typed = (*SHARED, *fixed, "change 4", "a", "change 77", "fix 88", "fix 1", "")
    added = ("add", "It shows the time.", "")
    result = load_signed(run("shared-costs", tmp_path, *typed, *added, *KEEP, "sign", "stop"))
    texts = {one.text: one for one in result.lines}
    assert texts["It shows who owes what."].example.startswith("Ana paid")
    assert texts["It shows the time."].group == "yours"
    assert charter.page(result).count("In your own words, written into the charter.") == 2
    assert not texts["It shows who owes what."].sources  # It is kept after another answer changed.
    assert any("in both currencies" in text for text in texts)
    assert not any("one main currency" in text for text in texts)


def test_the_owner_can_decide_on_a_line_that_we_never_asked_about(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    typed = (*SHARED, "decide 9", "decide 99", "decide 2", "", "later", "sign", "decide 2", "a")
    others = ("keep 1", "keep 3", "keep 4")
    result = load_signed(run("shared-costs", tmp_path, *typed, *others, "sign", "stop"))
    said = capsys.readouterr().out
    assert "Line 9 rests on no such suggestion." in said and "Line 99 rests on no" in said
    assert "Then line 2 still needs your decision." in said
    assert "Your decision is missing for lines 1 to 4." in said
    assert "Noted. Your decision is still missing for lines 1, 3, 4." in said
    back = [one for one in result.lines if one.text.startswith("What somebody pays back")]
    assert [one.group for one in back] == ["yours"] and "either currency" in back[0].text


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


def test_the_saved_count_of_the_questions_is_the_one_that_the_code_makes(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(EXAMPLES))
    asyncio.run(runpy.run_path(str(EXAMPLES / "calls.py"))["main"]())
    saved = (EXAMPLES / "calls.txt").read_text()
    assert capsys.readouterr().out == saved, "run calls.py in that folder"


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
        assert why_not(result.model_copy(update={"kept": keep_all(result)})) == []
