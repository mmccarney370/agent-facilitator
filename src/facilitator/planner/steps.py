"""Cuts a signed charter into steps, which the owner signs one by one.

A model proposes the steps. Plain code makes sure of this:

- **The charter is signed,** and has no line that the tool can't build yet.
- **Every line is in exactly one step.** None is forgotten, repeated or made up.
- **Every line can be tested:** the charter says how to see that it is met, or the step does.
- **No step is too large.** That only counts lines. Whether they are much work, code can't tell.
- **Every step can be tried** by the owner: what they do, and what they then see.
- **What always has to hold is not tried before anything that it follows from.**
- **A question that was left open is asked before the step that needs it.** If no step is said to
  need it, before the last one. Until then that step can't be signed.

If something is wrong, the model gets its steps back with the faults named. What is still wrong
after that is shown, and nobody can sign it.

What code can't do: tell whether the order makes sense, or whether a test really shows its line.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Any

from facilitator.planner import able, amounts
from facilitator.planner import wording as w
from facilitator.planner.answers import NO_REPLY, Row, banner, lines_of
from facilitator.planner.charter import Charter, NotSigned
from facilitator.planner.idea import Part, plain, shown
from facilitator.planner.lines import Line
from facilitator.planner.wording import rows_of
from facilitator.verify.reviewer import Ask, NoAnswer

# The steps of our one real build had two or three requirements each. That more would go well is a
# guess.
LARGEST = 5
SEE = "Then they see:"  # Between what the owner does and what they see, for whoever checks it.
TRIES = 3


class Step(Part):
    number: int
    title: str
    does: str
    lines: tuple[int, ...]
    tests: tuple[tuple[int, str], ...] = ()  # For lines whose test is not in the charter.
    do: str = ""
    see: str = ""
    needs: tuple[str, ...] = ()  # Questions that have to be answered first.
    wrong: tuple[str, ...] = ()  # Numbers in its tests that don't come out.


class Steps(Part):
    model: str
    charter: str  # The signature of the charter that they were made from.
    steps: tuple[Step, ...]
    faults: tuple[str, ...] = ()  # With one of these, nothing can be signed.
    not_looked: tuple[str, ...] = ()  # The model gave no usable reply when asked for this.
    signed: tuple[str, ...] = ()  # What the owner signed, by its content.


def digest(step: Step, charter: Charter) -> str:
    """Changes with every letter that the owner reads about this step."""
    by, tests = {one.number: one for one in charter.lines}, dict(step.tests)
    lines = [
        [by[n].text, by[n].example or tests.get(n, ""), str(by[n].limit)]
        for n in step.lines
        if n in by
    ]
    said = [step.title, step.does, step.do, step.see, lines]
    return hashlib.sha256(json.dumps(said, ensure_ascii=False).encode()).hexdigest()


def _made(row: Any, number: int, open_ids: Collection[str]) -> Step:
    row = row if isinstance(row, dict) else {}

    def text(key: str) -> str:
        return shown(str(row.get(key, "")))

    def numbers(key: str) -> list[int]:
        some = row.get(key)
        return [n for n in some if isinstance(n, int)] if isinstance(some, list) else []

    tests = row.get("tests")
    return Step(
        number=number,
        title=text("title"),
        does=text("does"),
        lines=tuple(numbers("lines")),
        tests=tuple(
            (one["line"], shown(str(one.get("test", ""))))
            for one in (tests if isinstance(tests, list) else ())
            if isinstance(one, dict) and isinstance(one.get("line"), int) and one.get("test")
        ),
        do=text("do"),
        see=text("see"),
        needs=tuple(id for n in dict.fromkeys(numbers("needs")) if (id := f"Q{n}") in open_ids),
    )


def faults(steps: Sequence[Step], charter: Charter) -> list[str]:
    """What is wrong with them, in words that the owner and the model both understand."""
    by = {one.number: one for one in charter.lines}
    times = Counter(n for step in steps for n in step.lines)
    found = [f"There is no line {n}." for n in sorted(times) if n not in by]
    found += [f"Line {n} is in {times[n]} steps." for n in sorted(times) if times[n] > 1]
    found += [f"No step has line {n}: {one.text}" for n, one in by.items() if n not in times]
    texts, built = Counter(plain(step.title) for step in steps), set[str]()
    for step in steps:
        name, tests = f"Step {step.number}", dict(step.tests)
        if not plain(step.title) or not plain(step.does):
            found.append(f"{name} does not say what is built.")
        elif texts[plain(step.title)] > 1:
            found.append(f"{name} has the same title as another one.")
        if not step.lines:
            found.append(f"{name} has no line, so nobody could tell when it is done.")
        if len(step.lines) > LARGEST:
            found.append(f"{name} is too large: {len(step.lines)} lines, and {LARGEST} at most.")
        if not plain(step.do) or not plain(step.see):
            found.append(f"{name} does not say how you try it and what you then see.")
        mine = [by[n] for n in step.lines if n in by]
        found += [
            f"Line {one.number} can't be tested: nothing says how to see that it is met."
            for one in mine
            if not one.example and not tests.get(one.number)
        ]
        built |= {one.text for one in mine}
        found += [
            f"Line {one.number} comes before anything that it follows from."
            for one in mine
            if one.follows and not built & set(one.follows)
        ]
    return list(dict.fromkeys(found))


def listed(lines: Sequence[Line]) -> str:
    def rests(one: Line) -> str:
        numbers = [str(two.number) for two in lines if two.text in one.follows]
        return f" It follows from line {', '.join(numbers)}." if numbers else ""

    return "\n".join(
        f"{one.number}. {one.text} "
        + (f"Test: {one.example}" if one.example else "No test yet.")
        + rests(one)
        for one in lines
    )


async def cut(charter: Charter, ask: Ask, seed: int = 0, remarks: Sequence[str] = ()) -> Steps:
    """The steps as the owner reads them. `remarks` is what they said about earlier ones."""
    if not charter.signature or charter.signature != charter.digest():
        raise NotSigned("the charter")
    if cant := [str(one.number) for one in charter.lines if one.beyond]:
        raise ValueError(f"the tool can't build line {', '.join(cant)} yet. {able.TODAY}")
    ids = {id for id, _ in charter.left_open}
    still_open = "\n".join(f"Question {id[1:]}: {text}" for id, text in charter.left_open)
    said = "".join(f"\nThe person said about earlier steps: {one}\n" for one in remarks)
    steps, wrong = list[Step](), ["The model gave no usable reply."]
    for n in range(TRIES):
        again = "\n".join(f"- {one}" for one in wrong)
        old = "\n".join(step.model_dump_json(exclude={"number"}) for step in steps)
        prompt = w.STEPS.format(
            listed=listed(charter.lines),
            open=f"\nThese questions are still open:\n{still_open}\n" if still_open else "",
            most=LARGEST,
            faults=said + (f"\nYour last steps:\n{old}\nTheir faults:\n{again}\n" if steps else ""),
        )
        try:
            rows = rows_of(await ask(prompt, w.rows("steps", **w.STEPS_FORM), seed + n), "steps")
        except NoAnswer:
            continue
        steps = [_made(row, number, ids) for number, row in enumerate(rows, 1)]
        wrong = faults(steps, charter) if steps else ["There is no step."]
        if not wrong:
            break
    asked = {id for step in steps for id in step.needs}
    if steps and (forgotten := tuple(id for id, _ in charter.left_open if id not in asked)):
        last = steps[-1]
        steps[-1] = last.model_copy(update={"needs": (*last.needs, *forgotten)})
    # With a fault nobody can sign them, so their numbers don't matter yet.
    replied = bool(wrong) or await _amounts(steps, charter, ask, seed)
    return Steps(
        model=charter.model, charter=charter.signature, steps=tuple(steps), faults=tuple(wrong),
        not_looked=() if replied else ("amounts that don't come out",),
    )  # fmt: skip


async def _amounts(steps: list[Step], charter: Charter, ask: Ask, seed: int) -> bool:
    """Works out the numbers in the tests, and in what the owner does and sees."""
    by = {one.number: f"{one.text} {one.example}" for one in charter.lines}
    groups = [
        amounts.Group(
            [f"{one.do} {SEE} {one.see}", *(test for _, test in one.tests)],
            context=" ".join(by.get(n, "") for n in one.lines),
        )
        for one in steps
    ]
    replied = await amounts.check(groups, ask, seed)
    for n, (one, group) in enumerate(zip(steps, groups, strict=True)):
        (do, _, see), tests = group.texts[0].partition(f" {SEE} "), group.texts[1:]
        numbers = [line for line, _ in one.tests]
        new = {"do": do, "see": see, "tests": tuple(zip(numbers, tests, strict=True))}
        steps[n] = one.model_copy(update=new | {"wrong": tuple(group.wrong)})
    return replied


def why_not(steps: Steps, number: int) -> str:
    """What keeps this step from being signed."""
    if steps.faults:
        return "something is still wrong with the steps"
    if not 1 <= number <= len(steps.steps):
        return f"there is no step {number}"
    if needs := steps.steps[number - 1].needs:
        which = " and ".join(f"question {id[1:]}" for id in needs)
        return f"it needs your answer to {which} first"
    return ""


def sign(steps: Steps, number: int, charter: Charter) -> Steps:
    """Only the owner may cause this to run, for one step at a time."""
    if reason := why_not(steps, number):
        raise ValueError(f"step {number} can't be signed: {reason}")
    mine = digest(steps.steps[number - 1], charter)
    return steps.model_copy(update={"signed": tuple(dict.fromkeys((*steps.signed, mine)))})


def unsigned(steps: Steps, charter: Charter) -> list[int]:
    return [one.number for one in steps.steps if digest(one, charter) not in steps.signed]


def save(path: Path, steps: Steps, charter: Charter) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(steps.model_dump_json(indent=2) + "\n")
    path.with_suffix(".txt").write_text(page(steps, charter))


def load_signed(path: Path, charter: Charter) -> Steps:
    """For anything that builds from them. Every step has to be signed, and for this charter."""
    steps = Steps.model_validate_json(path.read_text())
    whole = charter.signature == charter.digest() == steps.charter
    if not whole or not steps.steps or faults(steps.steps, charter) or unsigned(steps, charter):
        raise NotSigned(str(path))
    if any(step.needs for step in steps.steps):
        raise NotSigned(str(path))
    return steps


def is_signed(step: Step, steps: Steps, charter: Charter) -> bool:
    return digest(step, charter) in steps.signed


def about(step: Step, steps: Steps, charter: Charter) -> list[Row]:
    """All that the owner has to read about a step, below its title. In the terminal and on the
    page it is the same. An empty text is an empty line."""
    by = {one.number: one for one in charter.lines}
    left, tests = dict(charter.left_open), dict(step.tests)
    rows = [Row(step.does), Row(""), Row("When it is done, this holds:")]
    for n in step.lines:
        if n in by:
            rows.append(Row(by[n].text, f"  {n:>3}. "))
            if not by[n].example:
                rows.append(Row(f"The test: {tests.get(n, 'none')}", "       ", "         "))
    if step.number > 1:
        rows.append(Row("Everything from the steps before still holds too.", "       "))
    before = [n for one in steps.steps if one.number < step.number for n in one.lines]
    if always := [str(n) for n in before if n in by and by[n].follows]:
        rows.append(Row(f"Tried again after this step: line {' and '.join(always)}.", "       "))
    rows += [Row(""), Row(step.do, "  You try it: ", "    "), Row(step.see, "  You see: ", "    ")]
    rows += [Row(amounts.told(step.wrong), "  ! ")] if step.wrong else []
    rows.append(Row(""))
    for id in step.needs:
        text = f"FIRST WE NEED YOUR ANSWER to question {id[1:]}: {left.get(id, '')}"
        rows.append(Row(text, "  ! "))
    return rows


def page(steps: Steps, charter: Charter) -> str:
    many = len(steps.steps)
    out = [*banner(steps.model, "the plan"), f"THE PLAN: {many} STEP{'S' * (many != 1)}", ""]
    out += lines_of(
        "They are built one after the other. You try each one before the next begins. All "
        f"{len(charter.lines)} lines of your charter are in here, each in exactly one step."
        if not steps.faults
        else "THESE STEPS CAN'T BE SIGNED, because something is wrong with them:"
    )
    for fault in steps.faults:
        out += lines_of(fault, "  - ")
    if steps.faults:
        out += lines_of(
            'Type "back" to change the charter. With "fix 5" you can say yourself how you would '
            "see that line 5 is met.",
        )
    for thing in steps.not_looked:
        out += lines_of(NO_REPLY.format(thing), "  - ")
    out.append("")
    for step in steps.steps:
        out += [f"STEP {step.number} OF {many}: {step.title}", ""]
        for row in about(step, steps, charter):
            out += row.lines
        out += [f"  {'Signed.' if is_signed(step, steps, charter) else 'Not signed.'}", ""]
    return "\n".join(line.rstrip() for line in out).rstrip() + "\n"
