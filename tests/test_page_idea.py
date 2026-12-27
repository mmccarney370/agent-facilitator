"""The screen "My idea": the same answers have to give the same signed files as in the terminal."""

from __future__ import annotations

import asyncio
import contextlib
import json
import random
import re
import stat
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from test_planner_charter import CODED, EXAMPLES, SEVEN, SHARED
from test_planner_desk import WAY, saved

from facilitator.core import notices
from facilitator.page.idea import LONGEST, Ideas
from facilitator.page.waiting import Gone, Waiting
from facilitator.planner import charter, command, desk, examples, screen, steps
from facilitator.planner.desk import Refused
from facilitator.planner.scripted import Scripted
from facilitator.planner.talk import LEAVE, opens

SHARED_COSTS = EXAMPLES / "shared-costs.json"
WHOLE = (
    *SHARED, "keep 1", "keep 2", "keep 3", "keep 4", "sign", "answer 6", "a", "sign", *SEVEN,
    "right 9", "right 16", "leave 21", "sign",
)  # fmt: skip


async def until(done: Callable[[], object]) -> None:
    """A test that waits for something that never comes has to fail, and not to hang."""
    async with asyncio.timeout(10):
        while not done():
            await asyncio.sleep(0.01)


class Owner:
    """Clicks on the page what somebody else types in the terminal."""

    def __init__(self, ideas: Ideas) -> None:
        self.ideas = ideas

    @property
    def view(self) -> dict[str, Any]:
        return self.ideas.view()

    def acts(self, head: str = "") -> Iterator[dict[str, Any]]:
        for card in self.view["cards"]:
            if card["head"].startswith(head):
                yield from card["acts"]
                for fold in card["folds"]:
                    yield from fold["acts"]

    def act(self, label: str, head: str = "") -> dict[str, Any]:
        found = next((one for one in self.acts(head) if one["label"] == label), None)
        if found is None:
            raise Refused(f"{label} isn't there")
        return found

    async def click(self, act: dict[str, Any], **said: str) -> bool:
        done = await self.ideas.do(act["key"], said)
        await until(lambda: not self.view["working"])
        return done

    async def begin(self, name: str = "shared costs", label: str = "Open it") -> None:
        await self.click(self.act(label, f"An example: {name}"))

    async def types(self, typed: list[str]) -> None:
        """One command of the terminal, with what it asks for after that."""
        at = self.ideas.at
        assert at
        word, first = typed.pop(0), " ".join(typed[:1])
        if at.question:
            act = self.act("Save and go on")
            if word == LEAVE:
                act, word = self.act("Leave this and all other details to you"), ""
            letters = {one["say"] for one in act["choices"]}
            await self.click(act, **{"say" if word in letters else "words": word})
            return
        what, _, number = word.partition(" ")
        line = f"{number}. "
        if at.stage == "tests" and what in ("right", "leave"):
            label = "It means what I meant" if what == "right" else "Do without this test"
            keys = [
                act for card in self.view["cards"] for act in card["acts"]
                if act["label"] == label and card["texts"][0]["says"].startswith(line)
            ]  # fmt: skip
            await self.click(keys[0])
        elif word == "sign":
            label = "Sign the charter" if at.stage == "charter" else "Sign the tests"
            await self.click(self.act(label), word="sign")
        elif what == "sign" and steps.is_signed(
            at.steps.steps[int(number) - 1], at.steps, at.charter
        ):
            pass  # It was signed before a change, and stays so. The page has no button for it.
        elif what == "sign":
            await self.click(self.act(f"Sign step {number}"), word=word)
        elif what == "keep":
            await self.click(self.act("Keep this", line))
        elif what == "decide":
            act = self.act("Take this instead", line)
            typed.pop(0)
            letters = {one["say"] for one in act["choices"]}
            await self.click(act, **{"say" if first in letters else "words": first})
        elif what in ("add", "fix"):
            label, head = ("Add this line", "") if what == "add" else ("Take my words", line)
            act = self.act(label, head)
            typed.pop(0)
            await self.click(act, words=first, test=typed.pop(0))
        elif what == "change":
            assert any(card["head"] == "Your answers so far" for card in self.view["cards"])
            await self.click(next(
                act for card in self.view["cards"] for fold in card["folds"]
                if fold["label"].startswith(line) for act in fold["acts"]
                if act["label"] == "Answer this again"
            ))  # fmt: skip
        elif what == "wrong":
            typed.pop(0)
            await self.click(self.act("Make new steps", f"Step {number} of"), words=first)
        elif what == "answer":
            await self.click(self.act(f"Answer question {number}"))
        else:
            assert word == "back"
            await self.click(self.act("Go back to the charter"))


async def on_the_page(home: Path, name: str, *typed: str) -> Owner:
    owner, left = Owner(Ideas(home)), list(typed)
    await owner.begin(name.replace("-", " "))
    while left:
        await owner.types(left)
    return owner


async def in_the_terminal(home: Path, name: str, *typed: str) -> None:
    words = iter(typed)

    def ask(_: str) -> str:
        with contextlib.suppress(StopIteration):
            return next(words)
        raise EOFError

    await asyncio.to_thread(command.run, EXAMPLES / f"{name}.json", home, ask)


@pytest.mark.parametrize(
    ("name", "typed", "files"),
    [
        ("shared-costs", WAY, 7),
        ("shared-costs", WHOLE, 7),
        ("contradicts-itself", ("a", "c", "a", "a", "b", "sign"), 3),
        ("very-vague", ("b", *["any"] * 5, LEAVE, "sign"), 3),
    ],
)
async def test_the_same_answers_give_the_same_files_as_the_terminal(
    tmp_path: Path, name: str, typed: tuple[str, ...], files: int
) -> None:
    owner = await on_the_page(tmp_path / "page", name, *typed)
    owner.ideas.close()
    await in_the_terminal(tmp_path / "terminal", name, *typed)
    here, there = saved(tmp_path / "page"), saved(tmp_path / "terminal")
    assert here == there and len(here) >= max(1, files)


def any_command(at: desk.Desk, dice: random.Random) -> tuple[str, ...]:
    if at.question:
        some = ["a", "b", "a", "b", "My own words, once a week.", "later"]
        some += ["any"] if at.question.suggested is not None else []
        some += [LEAVE] if at.question.detail and at.question.suggested is not None else []
        return (dice.choice(some),)
    if at.stage == "charter":
        left = at.undecided()
        if left and dice.random() < 0.8:
            return (f"keep {left[0].number}",)
        lines = at.charter.lines
        line = dice.choice(lines).number if lines else 1
        asked = dice.choice(sorted(at.said()))
        return dice.choice([
            ("sign",), ("sign",), (f"fix {line}", "It is blue.", "Look at it."),
            ("add", f"It has {line} rooms.", ""), (f"decide {line}", "b"),
            (f"change {asked[1:]}",) if asked in at.talk.questions() else ("sign",),
        ])  # fmt: skip
    if at.stage == "steps":
        if not at.steps.steps:  # The model gave none that can be used.
            return ("back",)
        number = dice.choice(at.steps.steps).number
        some_ = [(f"sign {number}",)] * 12 + [(f"wrong {number}", "Smaller."), ("back",)]
        return dice.choice(some_ + [("answer 6",)] * 4)
    left_ = examples.undecided(at.tests)
    word = dice.choice(["right", "leave"])
    return (f"{word} {left_[0]}",) if left_ else dice.choice([("sign",), ("sign",), ("back",)])


@pytest.mark.parametrize("seed", range(24))
async def test_any_way_through_it_gives_the_same_files(tmp_path: Path, seed: int) -> None:
    dice, typed = random.Random(seed), list[str]()
    name = ("shared-costs", "shared-costs", "contradicts-itself", "very-vague")[seed % 4]
    owner = Owner(Ideas(tmp_path / "page"))
    await owner.begin(name.replace("-", " "))
    at = owner.ideas.at
    assert at
    for _ in range(60):
        if at.stage in ("done", "can't be built"):
            break
        some = any_command(at, dice)
        if some[0] == "answer 6" and "Q6" not in dict(at.charter.left_open):
            continue
        before = at.draft
        with contextlib.suppress(Refused):  # The page has no such button now.
            await owner.types(list(some))
        if at.draft != before:
            typed += some
    owner.ideas.close()
    await in_the_terminal(tmp_path / "terminal", name, *typed)
    assert len(typed) > 5 and saved(tmp_path / "page") == saved(tmp_path / "terminal")


# --- What the terminal shows is on the page as well. ---

# How to type it in the terminal, and what the page says in its own way.
ONLY_THERE = re.compile(
    r"Type \"|SCRIPTED EXAMPLE|WHERE YOU ARE NEEDED|^CHARTER: |^[A-Z' ,:]+$|^THE PLAN"
    r"|^YOUR EXAMPLES|NOT DECIDED YET\.$|You decided: keep it\.|^STEP \d|^Not signed\.$"
    r"|If you sign it like this|show how .* looks and works|sign once each of them is decided"
    r"|^how .* looks and works"
)


def all_text(some: object) -> str:
    """Everything that a view says, in one line."""
    if isinstance(some, dict):
        return " ".join(all_text(one) for one in some.values())
    return " ".join(map(all_text, some)) if isinstance(some, list | tuple) else str(some)


def flat(text: str) -> str:
    return " ".join(text.split())


def pieces(page: str) -> list[str]:
    """Each line of a page of the terminal, without the number or the dash in front of it."""
    start = re.compile(r"\s*(?:\d+[.)] |- |\? |! )?")
    lines = [start.sub("", line, count=1).strip() for line in page.splitlines()]
    return [one for one in lines if one and not ONLY_THERE.search(one)]


async def test_all_that_the_terminal_shows_is_on_the_page(tmp_path: Path) -> None:
    owner = Owner(Ideas(tmp_path))
    await owner.begin()
    at, left, seen = owner.ideas.at, list(WHOLE), list[str]()
    assert at
    while left:
        if at.question:
            batch = next(two for two in at.draft.batches if at.question in two.questions)
            said = {one.question: one for one in at.draft.answers}
            whole = screen.screen(batch)
            shown = screen.asked(at.question, batch.said, said)
            want = [shown.text, *shown.before, *shown.after, *whole.know, whole.hidden]
            want += [one.text for one in shown.choices]
            want += [mark for one in shown.choices for mark in one.marks]
            want += [shown.details, whole.details]
        elif at.stage == "charter":
            want = pieces(charter.page(at.charter))
        elif at.stage == "steps":
            want = pieces(steps.page(at.steps, at.charter))
        else:
            want = pieces(examples.page(at.tests, at.steps))
        text = flat(all_text(owner.view))
        assert not [one for one in want if flat(one) not in text], at.stage
        seen += [at.stage] * (len(want) > 5)
        await owner.types(left)
    assert set(seen) == {"questions", "charter", "steps", "tests"} and at.stage == "done"
    text = all_text(owner.view)
    assert "scripted-shared-costs-tests.txt" in text and "--idea scripted-shared-costs" in text


async def test_what_the_owner_must_know_stands_in_no_fold(tmp_path: Path) -> None:
    """A fold holds more to read, or something to do. A line's facts and warnings are outside."""
    owner = await on_the_page(tmp_path, "contradicts-itself", "a", "c", "a", "a", "b")
    at = owner.ideas.at
    assert at
    outside = flat(all_text([
        [card["over"], card["head"], card["texts"]] for card in owner.view["cards"]
    ]))  # fmt: skip
    want = pieces(charter.page(at.charter))
    assert len(want) > 20 and not [one for one in want if flat(one) not in outside]
    assert "The tool can't build all of this yet" in outside


# --- Only what was read, and only on purpose. ---


async def test_an_old_page_does_nothing(tmp_path: Path) -> None:
    owner = await on_the_page(tmp_path, "shared-costs", *SHARED)
    old = owner.act("Keep this", "2. ")
    await owner.click(owner.act("Take my words", "2. "), words="It is red.", test="")
    at = owner.ideas.at
    assert at and len(at.undecided()) == 3
    for act in (old, {"key": ""}, {"key": "x" * 64}):
        with pytest.raises(Gone):
            await owner.ideas.do(act["key"], {})
    while left := at.undecided():
        await owner.types([f"keep {left[0].number}"])
    sign = owner.act("Sign the charter")
    await owner.click(owner.act("Add this line"), words="It is blue.", test="Look.")
    with pytest.raises(Gone):
        await owner.ideas.do(sign["key"], {"word": "sign"})
    assert not (tmp_path / "ideas" / "scripted-shared-costs.json").exists()


async def test_only_the_word_signs(tmp_path: Path) -> None:
    owner = await on_the_page(tmp_path, "shared-costs", *SHARED)
    assert not [one for one in owner.acts() if one["word"]]  # Four lines are not decided yet.
    top = json.dumps(owner.view["cards"][1])
    assert "You can't sign this yet" in top and "missing for lines 1 to 4." in top
    for n in range(1, 5):
        assert all_text(owner.view).count("Not decided yet.") == 5 - n
        await owner.types([f"keep {n}"])
    assert all_text(owner.view).count("You decided to keep it.") == 4
    path = tmp_path / "ideas" / "scripted-shared-costs.json"
    for word in ("", "Sign", "yes", "sign ", "sign 1"):
        assert not await owner.click(owner.act("Sign the charter"), word=word)
        assert not path.exists() and "Nothing is signed." in owner.view["told"][0]
    assert await owner.click(owner.act("Sign the charter"), word="sign")
    assert charter.load_signed(path)
    assert not await owner.click(owner.act("Sign step 1"), word="sign 2")
    at = owner.ideas.at
    assert at and not at.steps.signed


async def test_nothing_is_chosen_beforehand(tmp_path: Path) -> None:
    owner = await on_the_page(tmp_path, "shared-costs", *SHARED[:3])
    before = owner.view["place"]
    for said in ({}, {"words": "  "}, {"say": "z"}, {"words": "ok"}):
        await owner.click(owner.act("Save and go on"), **said)
        assert owner.view["place"] == before and owner.view["told"]


# --- While a model works. ---


class Slow(Scripted):
    """Waits at one kind of work until it is told to go on, or breaks there."""

    at, go, breaks = "", asyncio.Event(), False

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        if schema["title"] == self.at:
            if self.breaks:
                raise ValueError("the card has no memory left")
            await self.go.wait()
        return await super().__call__(prompt, schema, seed)


@pytest.fixture
def slow(monkeypatch: pytest.MonkeyPatch) -> type[Slow]:
    monkeypatch.setattr(command, "Scripted", Slow)
    monkeypatch.setattr(command, "SOON", 0.05)
    monkeypatch.setattr(Slow, "go", asyncio.Event())
    return Slow


async def test_the_owner_answers_while_the_model_looks_for_more(
    tmp_path: Path, slow: type[Slow], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(slow, "at", "habit")
    owner = Owner(Ideas(tmp_path))
    await owner.begin()
    first = owner.view
    assert "so far" in first["cards"][2]["over"] and not first["working"]
    assert "Your answers so far" not in all_text(first)
    act = owner.act("Save and go on")
    slow.go.set()
    await until(lambda: "so far" not in owner.view["cards"][2]["over"])
    assert "We have looked at the rest: " in owner.view["told"][0]
    assert owner.view["place"] == first["place"]
    # What the owner was reading is still the same, so their click counts.
    assert await owner.click(act, say="a")
    assert owner.view["place"].endswith("question Q2")


async def test_whoever_is_faster_waits_and_loses_nothing(
    tmp_path: Path, slow: type[Slow], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(slow, "at", "habit")
    owner = Owner(Ideas(tmp_path))
    await owner.begin()
    for _ in SHARED:
        if not owner.view["working"]:
            await owner.ideas.do(owner.act("Save and go on")["key"], {"say": "a"})
    assert "still looks for more" in owner.view["working"]
    assert [one["label"] for one in owner.acts()] == ["Close this idea"]
    answered = desk.look(tmp_path / "ideas" / "scripted-shared-costs-draft.json").draft.answers
    owner.ideas.close()  # Like the end of the program.
    slow.go.set()
    again = Owner(Ideas(tmp_path))
    await again.begin(label="Go on with it")
    await until(lambda: not again.view["working"])
    assert again.ideas.at and again.ideas.at.draft.answers[: len(answered)] == answered


async def test_a_model_that_breaks_costs_no_answer(
    tmp_path: Path, slow: type[Slow], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(slow, "at", "charter")
    monkeypatch.setattr(slow, "breaks", True)
    owner = await on_the_page(tmp_path, "shared-costs", *SHARED[:7])
    assert "the card has no memory left" in all_text(owner.view) and not owner.view["working"]
    monkeypatch.setattr(slow, "breaks", False)
    slow.go.set()
    await owner.click(owner.act("Try again"))
    for word in SHARED[7:]:
        await owner.types([word])
    at = owner.ideas.at
    assert at and at.stage == "charter" and len(at.charter.lines) == 27


# --- A signature leaves a trace, wherever it was made. ---


async def test_each_signature_is_listed_and_the_owner_is_told(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    told = list[str]()
    monkeypatch.setattr(notices, "send", told.append)
    monkeypatch.setattr(desk.Desk, "tell", staticmethod(told.append))
    owner = await on_the_page(tmp_path, "shared-costs", *WHOLE[:-4])
    assert "Signed so far" in all_text(owner.view)
    owner.ideas.close()
    await in_the_terminal(tmp_path, "shared-costs", "sign 1", *CODED)
    path = command.place(SHARED_COSTS, tmp_path)
    listed = desk.signed_so_far(path)
    what = ["The charter with 27 lines", "The charter with 28 lines"]
    what += [*(f"Step {n}" for n in range(1, 8)), "The tests in code"]
    assert [one.partition(":")[0] for one in listed] == what  # Step 1 was signed already.
    assert [one.rpartition(", ")[2] for one in listed] == ["on the page."] * 9 + [
        "in the terminal."
    ]
    await until(lambda: len(told) == 10)
    assert told == ["signed"] * 10
    assert "shared" not in notices.TEXT["signed"]
    await owner.begin(label="Go on with it")
    assert flat(listed[-1]) in flat(all_text(owner.view))


async def test_a_damaged_list_closes_no_idea(tmp_path: Path) -> None:
    """The power may go while a line of it is written."""
    owner = await on_the_page(tmp_path, "shared-costs", *WHOLE[: WHOLE.index("sign") + 1])
    path = command.place(SHARED_COSTS, tmp_path)
    assert desk.signed_when(path).count(" 1 on the page.") == 1
    with desk.signed_path(path).open("ab") as file:
        file.write(b'{"at": "2026-12-\xff')
    owner.ideas.close()
    await owner.begin(label="Go on with it")
    assert "A line of this list can't be read." in all_text(owner.view)
    assert desk.signed_when(path).count(" 1 on the page.") == 1
    desk.signed_path(path).write_text("")
    assert not desk.signed_when(path) and not desk.signed_so_far(path)


async def test_a_warning_stands_next_to_its_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    few = "can't be built yet, as it needs the internet"
    monkeypatch.setattr(screen, "_marks", lambda _, n, __: (few,) if n == 2 else ())
    owner = Owner(Ideas(tmp_path))
    await owner.begin()
    choices = owner.act("Save and go on")["choices"]
    assert [one["marks"] for one in choices[:3]] == [(), (few,), ()]


# --- One at a time, and the owner's own idea. ---


async def test_an_idea_that_is_open_elsewhere_is_refused(tmp_path: Path) -> None:
    owner, path = Owner(Ideas(tmp_path)), command.place(SHARED_COSTS, tmp_path)
    with desk.only_one(path, "in a terminal"):
        await owner.begin()
        assert owner.ideas.at is None
        assert "already open in a terminal, since" in owner.view["told"][0]
    await owner.begin()
    with pytest.raises(Refused, match="already open on the page"), desk.only_one(path, "here"):
        pass
    await owner.click(owner.act("Close this idea"))
    with desk.only_one(path, "in a terminal"):
        assert "An example: shared costs" in all_text(owner.view)


async def test_to_begin_again_puts_the_answers_aside(tmp_path: Path) -> None:
    owner = await on_the_page(tmp_path, "shared-costs", "a", "b")
    await owner.click(owner.act("Close this idea"))
    await owner.begin(label="Begin it again")
    assert owner.view["place"].endswith("question Q1")
    aside = tmp_path / "ideas" / "scripted-shared-costs-draft-1.json"
    assert len(json.loads(aside.read_text())["answers"]) == 2


def test_the_owners_own_idea_is_kept_while_they_type(tmp_path: Path) -> None:
    ideas = Ideas(tmp_path)
    assert ideas.view()["own"] == ""
    text = "whose turn is it\n  maybe text us a reminder on sunday\nno website please\n"
    assert ideas.keep_own(text) == [
        '"maybe text us a reminder on sunday": it needs reminders or messages, and that can\'t be '
        "built yet. You can leave it in."
    ]
    path = tmp_path / "ideas" / "my-idea.txt"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert Ideas(tmp_path).view()["own"] == text == path.read_text()
    with pytest.raises(Refused, match="30,000"):
        ideas.keep_own("ä" * (LONGEST + 1))
    assert path.read_text() == text
    ideas.keep_own("ä" * LONGEST)
    assert "No model reads your own idea yet" in all_text(ideas.view())
    assert not Waiting(tmp_path).items()  # It is no idea that waits for the owner.


async def test_what_waits_leads_to_the_idea(tmp_path: Path) -> None:
    owner = await on_the_page(tmp_path, "shared-costs", "a")
    item = Waiting(tmp_path).items()[0]
    assert item.go and "terminal" not in all_text(item.model_dump())
    draft = tmp_path / "ideas" / "scripted-shared-costs-draft.json"
    draft.write_text(draft.read_text().replace(at_source(owner), "another script"))
    item = Waiting(tmp_path).items()[0]
    assert not item.go and "Go on in the terminal" in all_text(item.model_dump())


def at_source(owner: Owner) -> str:
    assert owner.ideas.at
    return owner.ideas.at.draft.source


def test_an_answer_is_never_the_word_that_opens_the_details() -> None:
    assert opens("details")  # On the page it is a fold, and as an answer it says nothing.
