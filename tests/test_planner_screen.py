"""What the owner has to read, and that everything else can be opened. No model is asked."""

import asyncio
import json
import re
import sys
from collections.abc import Iterator
from html import unescape
from pathlib import Path

import pytest
from test_planner_questions import flat

from facilitator.planner import able, answers, charter, command, desk, screen
from facilitator.planner.idea import Quote, Statement, sides
from facilitator.planner.keeps import Loss
from facilitator.planner.questions import (
    SCRIPTED,
    Batch,
    Beyond,
    Condition,
    Instead,
    NotAsked,
    Promise,
    Question,
    Unfit,
    ask_about,
)
from facilitator.planner.scripted import Scripted
from facilitator.planner.talk import Said, Talk, suggestion, understood

EXAMPLES = Path(__file__).parents[1] / "experiments" / "2026-12-25-planner"
sys.path += [str(EXAMPLES), str(EXAMPLES / "real2"), str(EXAMPLES / "real3")]

import real2  # noqa: E402
import real3  # noqa: E402
import show  # noqa: E402

REAL = [
    Batch.model_validate_json(path.read_text())
    for path in sorted((EXAMPLES / "real2").glob("*/*.json"))
    if path.parent.name in ("claude", "gemma4")
]
SAID = tuple(
    Statement(source=str(n), words=words)
    for n, words in enumerate(
        (
            "I want a list of words.",
            "She does it alone.",
            "It never asks twice.",
            "Send me a mail.",
        ),
        1,
    )
)
LONG = (
    "Every word is asked again on the next day, until she knew it three times in a row, then never"
)


def quote(source: int, words: str = "", **more: str) -> Quote:
    return Quote.model_validate(
        {"source": str(source), "words": words or SAID[source - 1].words, **more}
    )


def question(id: str, text: str, *options: str, **more: object) -> Question:
    row = {
        "id": id, "kind": "missing", "text": text, "options": options or ("Yes, always.", "No."),
        "suggested": 1, "reason": f"Reason {id}. More about {id}.", "matters": "wrong",
    }  # fmt: skip
    return Question.model_validate(row | more)


FULL = Batch(
    model="m",
    said=SAID,
    questions=(
        question("Q1", "Which one counts?", kind="contradiction", suggested=None,
                 about=(quote(2), quote(3))),
        question(
            "Q2", "Who starts it?",
            "She does it on a phone. Example: she taps on it.", "You start it.",
            beyond=(Beyond(what="1", needs="phone"),),
            losses=(Loss(option=1, quote=quote(1), what="No list."),
                    Loss(option=2, quote=quote(2), what="You are needed.", part=True)),
            promises=(Promise(option=1, words="w", line="She never waits.", test="She taps it."),
                      Promise(option=2, words="w", line="You always see it.")),
            instead=(Instead(question="Q1", options=(2,), suggested=2, reason="Because of that."),),
            wrong=("4 * 3 is not 13",), simpler=2,
        ),
        question("Q3", "Does this happen often?",
                 f"{LONG}. Example: tree on Monday.", f"{LONG} again.",
                 about=(quote(3),), only_if=Condition(question="Q1", options=(1,))),
        question("Q4", "Which colour?", detail=True),
    ),
    later=(
        question("D1", "When is it over?", losses=(Loss(option=1, quote=quote(4)),)),
        question("D2", "Where is it kept?", "On an online page.", "In a file.",
                 beyond=(Beyond(what="1", needs="internet"),)),
        question("D3", "How is it sorted?"),
    ),
    waiting=(question("W1", "Which?", kind="contradiction", suggested=None,
                      about=(quote(1), quote(4))),),
    unfit=(Unfit(questions=("Q2", "D3"), why="One needs the other."),),
    answered=(NotAsked(text="Is it alone?", why='"She does it alone."'),),
    folded=(NotAsked(text="Who begins?", why="Q2"),),
    thrown_out=(NotAsked(text="And the price?", why="it quotes nothing"),),
    no_case=((quote(1), quote(2)),),
    still_open=("who will use it",),
    not_looked=("sentences that contradict each other",),
    beyond=(Beyond(what="4", needs="message"),),
)  # fmt: skip


def hidden(page: str) -> str:
    """All that "Show details" opens on the page."""
    return unescape("\n".join(re.findall(r"<pre>(.*?)</pre>", page, re.DOTALL)))


def on_it(page: str) -> str:
    """What is there before anything is opened."""
    text = re.sub(
        r"<style>.*?</style>|<title>.*?</title>|<pre>.*?</pre>", "", page, flags=re.DOTALL
    )
    return unescape(re.sub(r"<[^>]+>", " ", text))


@pytest.mark.parametrize("batch", [FULL, *REAL])
def test_everything_that_the_page_said_before_can_be_opened(batch: Batch) -> None:
    shown = screen.screen(batch)
    page = screen.as_html(shown, "An idea")
    assert flat(answers.page(batch)) in flat(hidden(page))
    assert "<details open" not in page and page.count("<details>") == len(batch.questions) + 1
    assert "<script" not in page  # It opens without one.
    for one, question in zip(shown.asked, batch.questions, strict=True):
        assert one.details == "\n".join(answers.shown_question(question, batch.said)).strip()
        typed = [
            screen.opened(text, question, batch, {}) for text in ("Details", "all details", "a")
        ]
        for option in question.options:
            assert flat(option) in flat(typed[0]) and flat(option) in flat(typed[1])
        assert typed[1] == answers.page(batch) and not typed[2]


@pytest.mark.parametrize("batch", [FULL, *REAL])
def test_what_takes_care_is_never_only_in_the_details(batch: Batch) -> None:
    shown = screen.screen(batch)
    for text in (flat(screen.as_text(shown)), flat(on_it(screen.as_html(shown, "x")))):
        for one in batch.questions:
            assert flat(one.text) in text
            for loss in one.losses:
                assert flat(loss.quote.words) in text
        for one in batch.later:
            best = suggestion(one, {})
            assert best
            grave = [row for row in one.losses if row.option == best.option]
            cant = able.sign(one.options[best.option - 1]) or str(best.option) in {
                row.what for row in one.beyond
            }
            if grave or cant or one.wrong:
                assert flat(one.text) in text and flat(one.options[best.option - 1]) in text
        # Together in one line, and not only somewhere.
        for pair in batch.no_case:
            both = " / ".join(f'"{quote.words}"' for quote in pair)
            assert flat(f"Perhaps these don't fit together: {both}") in text
        for one in batch.waiting:
            assert flat(f"These can't both hold: {sides(one.about, batch.said)}") in text
        assert text.count(flat("Our suggestions don't fit together:")) == len(batch.unfit)
        for thing in (*batch.still_open, *batch.not_looked):
            assert flat(thing) in text
    for asked, question in zip(shown.asked, batch.questions, strict=True):
        for n, (choice, option) in enumerate(zip(asked.choices, question.options, strict=True), 1):
            needs = str(n) in {row.what for row in question.beyond} or able.sign(option)
            assert any("can't be built yet" in mark for mark in choice.marks) == bool(needs)
            assert all(screen.words(mark) <= 14 for mark in choice.marks if "built" in mark)


@pytest.mark.parametrize("batch", [FULL, *REAL])
def test_an_answer_is_never_cut_in_the_middle(batch: Batch) -> None:
    for asked, question in zip(screen.screen(batch).asked, batch.questions, strict=True):
        for choice, option in zip(asked.choices, question.options, strict=True):
            left = option.removeprefix(choice.text)
            assert option.startswith(choice.text) and choice.more == bool(left)
            assert not left or left.casefold().lstrip(" (").startswith(("example", "for example"))
            assert not left or screen.words(option) > screen.AIM  # A short one keeps its example.


def test_a_question_shows_only_what_is_needed_to_answer_it() -> None:
    shown = screen.screen(FULL)
    first, second, third, last = shown.asked
    # Both sides of a contradiction, because the question is about them.
    assert "can't both hold" in first.before[0] and "She does it alone." in first.before[1]
    assert first.after == ("We suggest nothing here. Reason Q1.",)
    assert second.before == () and [one.text for one in second.choices] == [
        "She does it on a phone. Example: she taps on it.", "You start it.",
    ]  # fmt: skip
    assert second.choices[0].marks == ("can't be built yet, as it needs a phone",)
    assert second.choices[1].marks == ('gives up a part of "She does it alone."',)
    assert second.after == (
        "We suggest a. Reason Q2.",
        "If you answer b to question 1, we suggest b.",
        'Take care: a gives up what you wrote: "I want a list of words.".',
        "Take care: numbers here don't come out: 4 * 3 is not 13.",
    )
    # "This" points back at the sentence, so it stands there.
    assert third.before == (
        "Only if you answer a to question 1.", 'You wrote (3): "It never asks twice."',
    )  # fmt: skip
    assert third.choices[0].text == f"{LONG}." and third.choices[0].more
    assert last.before == () and shown.small == 1
    text = screen.as_text(shown)
    for quiet in (
        "The test:",
        "Promised",
        "NOT CHECKED",
        "Not said yet",
        "More about",
        "And the price",
    ):
        assert quiet not in text and quiet not in on_it(screen.as_html(shown, "x"))
    assert '"Send me a mail."' in shown.head[1] and "needs reminders" in shown.head[1]
    assert shown.hidden == (
        "Also in the details: 1 that we would decide, and that you see again in the charter, "
        "2 that you have answered already, 1 that we threw out."
    )


def test_a_not_that_the_model_left_out_stands_at_the_question() -> None:
    one = question("Q1", "How often?", about=(quote(3, "It asks twice", without="never"),))
    shown = screen.asked(one, SAID)
    assert "It never asks twice." in shown.before[0] and 'left out your "never"' in shown.before[1]


def test_only_the_suggestion_that_holds_now_is_shown() -> None:
    said = {"Q1": Said(question="Q1", how="option", option=2, words="x")}
    after = screen.asked(FULL.questions[1], SAID, said).after
    assert after[0] == "After your answer to question 1, we now suggest b. Because of that."
    assert not any(line.startswith("If you answer") for line in after)
    assert screen.asked(FULL.questions[2], SAID, said).before == (
        'You wrote (3): "It never asks twice."',
    )


def test_what_a_model_writes_can_do_nothing_on_the_page() -> None:
    evil = "<img src=x onerror=alert(1)></pre></details><b>"
    one = question("Q1", f"{evil} ok?", evil, "No.", reason=evil)
    page = screen.as_html(
        screen.screen(FULL.model_copy(update={"questions": (one,), "unfit": ()})), evil
    )
    assert "<img" not in page and "<b>" not in page and page.count("</pre></details>") == 2


def test_the_real_pages_have_less_than_half_as_much_to_read() -> None:
    assert len(REAL) == 8
    for batch in REAL:
        before, now = answers.page(batch), screen.as_text(screen.screen(batch))
        assert screen.words(now) < 0.6 * screen.words(before)
    assert screen.words("  a) Yes, 3.50 - it's $ ... so.") == 5
    all_ = [(answers.page(one), screen.as_text(screen.screen(one))) for one in REAL]
    assert 2 * sum(screen.words(b) for _, b in all_) < sum(screen.words(a) for a, _ in all_)


def test_the_owner_opens_the_details_and_that_is_no_answer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    typed, seen = iter(["details", "Show details", "all details", "a"]), list[str]()

    def owner(prompt: str) -> str:
        seen.append(capsys.readouterr().out)
        if (said := next(typed, None)) is None:
            raise EOFError
        return said

    assert command.run(EXAMPLES / "shared-costs.json", tmp_path, owner) == 0
    assert "The test:" not in seen[0] and "Also in the details" in seen[0]
    assert "Not said yet" in seen[1] and seen[1] == seen[2]  # The whole text of the question.
    assert "YOUR IDEA, SENTENCE BY SENTENCE" in seen[3] and "WHAT WE DID NOT ASK" in seen[3]
    draft = desk.look(next((tmp_path / "ideas").glob("*-draft.json"))).draft
    assert [(one.question, one.how) for one in draft.answers] == [("Q1", "option")]
    at = understood(draft.batches[0].questions[1], "show details", {})
    assert at == "That shows the details, and is no answer."  # Also where nothing opens them.


def test_what_is_signed_is_shown_in_full() -> None:
    """The short screen changes no word of the charter: whole answers, and each promised test."""
    promised = 0
    for name in show.TYPED:
        script = json.loads((EXAMPLES / f"{name}.json").read_text())
        ask, typed = Scripted(script["replies"]), iter(show.TYPED[name])

        def owner(_: str, typed: Iterator[str] = typed) -> str:
            return next(typed)

        first = asyncio.run(ask_about(script["idea"], ask, SCRIPTED))
        talk = Talk(batches=(first,), answers=answers.answer(first, owner, tell=lambda _: None))
        now = asyncio.run(charter.draft(talk, ask))
        page, questions = flat(charter.page(now)), talk.questions()
        for line in now.lines:
            assert flat(line.text) in page and flat(line.example) in page
        for said in talk.answers:
            if said.option is None:
                continue
            assert said.words == questions[said.question].options[said.option - 1]
            for one in questions[said.question].promises:
                if one.option == said.option:
                    promised += 1
                    assert flat(one.line) in page and flat(one.test) in page
    assert promised >= 2


@pytest.mark.parametrize(
    ("reason", "shown"),
    [
        ("You see it at once. It is also red.", "You see it at once."),
        ("You see it at once. But you lose the old one.", None),
        ("No password to forget. If the stick is lost, nobody can open it, so keep a spare.", None),
        ('It says "done." The rest is quiet. You can no longer change it.',
         'It says "done." You can no longer change it.'),
        ("It is kept. You have to plug in the stick each evening.", None),
        ("You get both. Entries older than a year are gone.", None),
        ("You get both. It is red. Though only for a day.", "You get both. Though only for a day."),
        ("One sentence without an end", None),
    ],
)  # fmt: skip
def test_what_the_owner_would_lose_is_in_the_visible_reason(reason: str, shown: str | None) -> None:
    whole = shown or reason
    assert screen.reason(reason) == whole
    one = question("Q1", "Which?").model_copy(update={"reason": reason})
    assert screen.asked(one, SAID).after[0] == f"We suggest a. {whole}"
    open_ = one.model_copy(update={"suggested": None})
    assert screen.asked(open_, SAID).after[0] == f"We suggest nothing here. {whole}"


def test_a_loss_is_also_shown_with_a_later_suggestion_and_with_one_that_is_not_asked() -> None:
    one = question("Q2", "Which?", instead=(
        {"question": "Q1", "options": (2,), "suggested": 2,
         "reason": "It is quick. It is red. But you lose the names."},
    ))  # fmt: skip
    after = " ".join(screen.asked(one, SAID).after)
    assert "to question 1, we suggest b. But you lose the names." in after and "red" not in after
    quiet, loses = (
        question(id, f"Really {id}?").model_copy(update={"reason": reason})
        for id, reason in (("L1", "It is quick. It is red."), ("L2", "Quick. But the names go."))
    )
    page = screen.screen(FULL.model_copy(update={"later": (*FULL.later, quiet, loses)}))
    know = " ".join(page.know)
    assert "Really L2? Without asking, we would take: Yes, always. But the names go." in know
    before = int(re.findall(r"(\d+) that we would decide", screen.screen(FULL).hidden)[0])
    assert "L1" not in know and f"{before + 1} that we would decide" in page.hidden


def test_no_sentence_of_a_real_reply_that_names_a_loss_is_hidden() -> None:
    """Of all real tries: what is hidden of a reason stands in none of these words."""
    loss = re.compile(
        r"\b(?:but|lose|lost|only|not|never|nobody|if|unless|have to|keep)\b|n't", re.I
    )
    many = hidden = 0
    for batch in REAL:
        for one in batch.questions:
            shown = screen.reason(one.reason)
            for sentence in re.split(r"(?<=[.!?])\s+", one.reason):
                many += 1
                if sentence not in shown:
                    hidden += 1
                    assert not loss.search(sentence), sentence
    assert many > 60 and hidden


def test_the_pair_for_the_blind_choice_names_nobody(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for who, batch in (("gemma4", REAL[-1]), ("claude", REAL[0])):
        (tmp_path / who).mkdir()
        (tmp_path / who / f"{real3.PAIR}.json").write_text(batch.model_dump_json())
    monkeypatch.setattr(real3, "HERE", tmp_path)
    real3.blind(tmp_path / "out")
    key = json.loads((tmp_path / "out" / "key.json").read_text())
    assert sorted(key.values()) == ["claude", "gemma4"]
    assert (tmp_path / "out" / "key.json").stat().st_mode & 0o077 == 0
    for number in (1, 2):
        page = (tmp_path / "out" / f"Page {number}.html").read_text().casefold()
        assert not any(name in page for name in ("claude", "gemma", "opus", real2.MODEL))
        assert f"<h1>page {number}</h1>" in page and "show details" in page
    assert not any(name in capsys.readouterr().out for name in ("claude", "gemma"))
    with pytest.raises(FileExistsError):
        real3.blind(tmp_path / "out")
