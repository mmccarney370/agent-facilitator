"""Turns the signed "You see it like this" into tests in code, which the owner signs in plain words.

The verifier runs such a test on the agent's work, and it has to pass. So a wrong one would send
good work back, and a weak one would let bad work through. A model fills in forms, and plain code
makes sure of this:

- **The words are the owner's.** A test uses the names, amounts and days that were signed, and looks
  at what comes out by those words. See `uses.py`.
- **It was tried before the owner sees it:** it passes on a trial version of the program, and fails
  on wrong ones. See `tryout.py`.
- **A test is never changed to fit the trial version.** Only that version is written again.
- **Whatever is unclear is shown as doubtful, and first.** The owner decides about each of these:
  the test means what they meant, or it is left out. Everything else is signed at once.
- **A line without such a test stays as it is.** The page says why there is none. The verifier then
  checks that line with tests of its own, as before.
- **After a change of the idea, what is still the same stays:** the functions, and each test whose
  words did not change. Otherwise finished steps would be built again for nothing.

What code can't do: tell whether a test shows all that its line says. That is why the owner reads
what each of them does.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path
from typing import Any

from facilitator.planner import steps as st
from facilitator.planner import tryout, uses
from facilitator.planner import wording as w
from facilitator.planner.answers import NO_REPLY, Row, banner, lines_of
from facilitator.planner.charter import Charter, NotSigned
from facilitator.planner.idea import Part, shown
from facilitator.planner.steps import Steps
from facilitator.planner.tryout import NotRun, Run, Try
from facilitator.planner.uses import Act, Function
from facilitator.planner.wording import rows_of
from facilitator.verify.reviewer import Ask, NoAnswer

TRIES = 3
NOBODY = "The model gave no usable reply for it."


class Example(Part):
    line: int
    says: str  # The signed words. They may come from the charter or from the step.
    acts: tuple[Act, ...] = ()
    code: str = ""
    why: str = ""  # Why there is no code.
    doubts: tuple[str, ...] = ()


class Examples(Part):
    model: str
    charter: str  # The signature of the charter.
    steps: tuple[str, ...]  # The digest of each step.
    functions: tuple[Function, ...] = ()
    examples: tuple[Example, ...] = ()
    not_looked: tuple[str, ...] = ()
    decided: tuple[tuple[str, bool], ...] = ()  # A doubtful test, and whether it is taken.
    signature: str = ""

    def digest(self) -> str:
        return hashlib.sha256(self.model_dump_json(exclude={"signature"}).encode()).hexdigest()


def mark(one: Example, functions: Sequence[Function]) -> str:
    """Changes with every letter that the owner reads about this test."""
    said = [one.line, one.says, one.code, uses.told(one.acts, functions), one.doubts]
    return hashlib.sha256(json.dumps(said, ensure_ascii=False).encode()).hexdigest()


# --- What the model does. ---


async def write(
    charter: Charter, cut: Steps, ask: Ask, run: Run, *, before: Examples | None = None,
    seed: int = 0,
) -> Examples:  # fmt: skip
    """The tests as the owner reads them. `before` are those of the idea before a change."""
    if charter.signature != charter.digest() or cut.charter != charter.signature:
        raise NotSigned("the charter")
    if st.unsigned(cut, charter):
        raise NotSigned("the steps")
    words = _words(charter, cut)
    made = Examples(
        model=charter.model, charter=charter.signature,
        steps=tuple(st.digest(one, charter) for one in cut.steps),
    )  # fmt: skip
    old = before.functions if before else ()
    functions = await _functions(charter, words, ask, seed, old)
    if not functions:
        rows = [Example(line=n, says=says, why=NOBODY) for n, says in words.items()]
        thing = "how the program is used from code"
        return made.model_copy(update={"examples": tuple(rows), "not_looked": (thing,)})
    found = _the_same(before, words, functions)
    known = uses.names_of(list(words.values()))
    by = {one.number: one.text for one in charter.lines}
    for step in cut.steps:
        some = {n: words[n] for n in step.lines if n not in found}
        found |= await _uses(some, by, functions, known, ask, seed) if some else {}
    tests = {n: Try(one.acts, one.code) for n, one in found.items() if one.code}
    missing = await _try_out(tests, by, functions, ask, run, seed) if tests else ""
    for n, test in tests.items():
        about = (*found[n].doubts, *tryout.doubts(test))
        found[n] = found[n].model_copy(update={"doubts": about})
    # A decision holds as long as the owner would read the very same.
    new = {mark(one, functions) for one in found.values()}
    return made.model_copy(
        update={
            "functions": tuple(functions), "examples": tuple(found[n] for n in words),
            "not_looked": (missing,) if missing else (),
            "decided": tuple(one for one in (before.decided if before else ()) if one[0] in new),
        }
    )  # fmt: skip


def _words(charter: Charter, cut: Steps) -> dict[int, str]:
    """For each line, how the owner sees that it is met. In the order of the steps."""
    by = {one.number: one for one in charter.lines}
    return {
        n: by[n].example or dict(step.tests).get(n, "") for step in cut.steps for n in step.lines
    }


def _the_same(
    before: Examples | None, words: Mapping[int, str], functions: Sequence[Function]
) -> dict[int, Example]:
    """The tests whose words did not change. Their line may have another number by now."""
    old = {one.says: one for one in before.examples if one.code} if before else {}
    return {
        n: old[says].model_copy(
            update={"line": n, "code": uses.code(old[says].acts, functions), "doubts": ()}
            | {"doubts": _differs(says, old[says].acts, functions, words)}
        )
        for n, says in words.items()
        if says in old
    }


def _differs(
    says: str, acts: Sequence[Act], functions: Sequence[Function], words: Mapping[int, str]
) -> tuple[str, ...]:
    return tuple(uses.differs(says, acts, functions, uses.names_of(list(words.values()))))


def _faults(wrong: Sequence[str]) -> str:
    return "\nThis was wrong the last time:\n" + "\n".join(f"- {one}" for one in wrong) + "\n"


async def _functions(
    charter: Charter, words: Mapping[int, str], ask: Ask, seed: int, old: Sequence[Function]
) -> list[Function]:
    by = {one.number: one.text for one in charter.lines}
    listed = "\n".join(f"{n}. {by[n]} Test: {says}" for n, says in words.items())
    known = "\n".join(uses.manual(old))
    wrong, best = list[str](), list(old)
    for n in range(TRIES):
        prompt = w.CALLS.format(
            listed=listed, house=uses.HOUSE, given=", ".join(uses.GIVEN),
            gives=", ".join(uses.GIVES),
            known=f"\nThese are there already, and stay as they are. Only name what is missing:\n"
            f"{known}\n" if known else "",
            faults=_faults(wrong) if wrong else "",
        )  # fmt: skip
        try:
            reply = await ask(prompt, w.rows("functions", **w.CALLS_FORM), seed + n)
            new, wrong = uses.functions_of(rows_of(reply, "functions"))
        except NoAnswer:
            continue
        there = {one.name for one in old}
        both = [*old, *(one for one in new if one.name not in there)]
        best = both if len(both) > len(best) else best
        if best and not wrong:
            break
    return best


async def _uses(
    some: Mapping[int, str], by: Mapping[int, str], functions: Sequence[Function],
    known: Collection[str], ask: Ask, seed: int,
) -> dict[int, Example]:  # fmt: skip
    """The tests for the lines of one step. What is wrong with one goes back to the model."""
    found = {n: Example(line=n, says=says, why=NOBODY) for n, says in some.items()}
    left, wrong = dict(some), dict[int, list[str]]()
    for n in range(TRIES):
        listed = "\n".join(
            f"{one}. {says}\n   It shows this: {by[one]}" for one, says in left.items()
        )
        again = [f"{one}: {fault}" for one in left for fault in wrong.get(one, ())]
        prompt = w.USES.format(
            manual="\n".join(uses.manual(functions)), house=uses.HOUSE, listed=listed,
            again=uses.AGAIN, faults=_faults(again) if again else "",
        )  # fmt: skip
        try:
            reply = await ask(prompt, w.rows("uses", **w.USES_FORM), seed + n)
            rows = rows_of(reply, "uses")
        except NoAnswer:
            continue
        for row in rows:
            number = row.get("number") if isinstance(row, dict) else None
            if number not in left:
                continue
            made, wrong[number] = _use(row, number, some[number], functions, known)
            if _better(made, found[number]):
                found[number] = made
            if not wrong[number]:
                del left[number]
        if not left:
            break
    return found


def _use(
    row: Mapping[str, Any], number: int, says: str, functions: Sequence[Function],
    known: Collection[str],
) -> tuple[Example, list[str]]:  # fmt: skip
    """The test, and what the model should mend."""
    if row.get("can") is not True:
        why = shown(str(row.get("why", ""))) or NOBODY
        return Example(line=number, says=says, why=why), []
    acts, faults = uses.acts_of(row.get("calls"), functions)
    if faults:
        why = f"The model's test for it can't be run. {' '.join(faults)}"
        return Example(line=number, says=says, why=why), faults
    differs = uses.differs(says, acts, functions, known)
    made = Example(
        line=number, says=says, acts=tuple(acts), code=uses.code(acts, functions),
        doubts=tuple(differs),
    )  # fmt: skip
    return made, differs


def _better(new: Example, old: Example) -> bool:
    if bool(new.code) != bool(old.code):
        return bool(new.code)
    return not new.code or len(new.doubts) < len(old.doubts)


async def _try_out(
    tests: Mapping[int, Try], by: Mapping[int, str], functions: Sequence[Function], ask: Ask,
    run: Run, seed: int,
) -> str:  # fmt: skip
    """Tries the tests. Returns what could not be looked at, if there is something."""
    try:
        program = await _trial(tests, by, functions, ask, run, seed)
        if not program:
            return "a trial version of the program, so no test was tried"
        good = {n: one for n, one in tests.items() if one.right}
        await tryout.on_changed_results(good, program, functions, run)
        left = dict(good)
        for n in range(2):  # A change that says nothing about its line is asked for once more.
            if left:
                broken = await _broken(left, by, program, ask, seed + n)
                await tryout.on_a_broken_line(good, broken, run)
                left = {number: one for number, one in left.items() if not one.line}
    except NotRun as error:
        for one in tests.values():
            one.right = None
        told = shown(str(error))[:200]
        return f"whether the tests work, because nothing could be run here ({told})"
    return ""


async def _trial(
    tests: Mapping[int, Try], by: Mapping[int, str], functions: Sequence[Function], ask: Ask,
    run: Run, seed: int,
) -> str:  # fmt: skip
    """The trial version on which most tests pass. It hears which lines don't hold, and never what
    a test looks like."""
    best, passed, wrong = "", -1, list[str]()
    listed = "\n".join(f"{n}. {text}" for n, text in by.items())
    for n in range(TRIES):
        prompt = w.TRIAL.format(
            listed=listed, house=uses.HOUSE, manual="\n".join(uses.manual(functions)),
            faults=_faults(wrong) + (f"\nYour last program:\n{best}\n" if best else "")
            if wrong else "",
        )  # fmt: skip
        try:
            (row, *_) = rows_of(
                await ask(prompt, w.rows("trial", **w.TRIAL_FORM), seed + n), "files"
            )
        except (NoAnswer, ValueError):
            continue
        program = row.get("code") if isinstance(row, dict) else None
        if not isinstance(program, str) or (fault := tryout.fault_of(program, functions)):
            wrong = [fault if isinstance(program, str) else "There is no program."]
            continue
        await tryout.on_the_trial(tests, program, run)
        if (now := sum(one.right is True for one in tests.values())) > passed:
            best, passed = program, now
        wrong = [f"This does not hold yet: {by[n]}" for n, one in tests.items() if not one.right]
        if not wrong:
            return best
    if best:
        await tryout.on_the_trial(tests, best, run)
    return best


async def _broken(
    left: Mapping[int, Try], by: Mapping[int, str], program: str, ask: Ask, seed: int
) -> dict[int, str]:
    """For each line a version in which someone got just this line wrong, if there is one."""
    listed = "\n".join(f"{n}. {by[n]}" for n in left)
    prompt = w.BROKEN.format(program=program, listed=listed)
    try:
        rows = rows_of(await ask(prompt, w.rows("broken", **w.BROKEN_FORM), seed), "changes")
    except NoAnswer:
        return {}
    named = {row.get("number"): row for row in rows if isinstance(row, dict)}
    made = {n: tryout.broken_by(program, named.get(n)) for n in left}
    return {n: text for n, text in made.items() if text}


# --- What the owner does. ---


def doubtful(made: Examples) -> list[Example]:
    return [one for one in made.examples if one.code and one.doubts]


def undecided(made: Examples) -> list[int]:
    decided = dict(made.decided)
    left = [one.line for one in doubtful(made) if mark(one, made.functions) not in decided]
    return sorted(left)


def decide(made: Examples, line: int, take: bool) -> Examples:
    """Only the owner may cause this. Any test can be left out, and a doubtful one can be taken."""
    one = next((one for one in made.examples if one.line == line and one.code), None)
    if one is None:
        raise ValueError(f"Line {line} has no test in code.")
    if take and not one.doubts and mark(one, made.functions) not in dict(made.decided):
        raise ValueError(f"Nothing is doubtful about the test of line {line}. It is taken already.")
    decided = dict(made.decided) | {mark(one, made.functions): take}
    return made.model_copy(update={"decided": tuple(decided.items()), "signature": ""})


def taken(made: Examples) -> list[Example]:
    decided = dict(made.decided)
    return [
        one
        for one in made.examples
        if one.code and decided.get(mark(one, made.functions), not one.doubts)
    ]


def sign(made: Examples) -> Examples:
    """Only the owner may cause this to run."""
    if left := undecided(made):
        raise ValueError(f"Your decision is still missing for {_which(left)}.")
    return made.model_copy(update={"signature": made.digest()})


def save(path: Path, made: Examples, cut: Steps) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(made.model_dump_json(indent=2) + "\n")
    path.with_suffix(".txt").write_text(page(made, cut) + "\n" + as_code(made))


def load_signed(path: Path, charter: Charter, cut: Steps) -> Examples:
    """For anything that builds from them. They have to be signed, and for these very steps."""
    made = Examples.model_validate_json(path.read_text())
    whole = made.signature == made.digest() and made.charter == charter.signature
    same = made.steps == tuple(st.digest(one, charter) for one in cut.steps)
    coded = [one for one in made.examples if one.code]
    fits = all(uses.code(one.acts, made.functions) == one.code for one in coded)
    if not whole or not same or not fits or undecided(made):
        raise NotSigned(str(path))
    return made


# --- What the coding agent is told. ---


def _narrowed(functions: Sequence[Function], used: Collection[tuple[str, str]]) -> list[Function]:
    """The functions as far as they are used: what may be left out and is not needed yet stays
    away, so that nothing is built ahead of its step."""
    out = list[Function]()
    for one in functions:
        if one.name in {call for call, _ in used}:
            takes = [it for it in one.takes if not it.optional or (one.name, it.name) in used]
            out.append(one.model_copy(update={"takes": tuple(takes)}))
    return out


def told_in(made: Examples, cut: Steps) -> list[str]:
    """For each step, how the program is used from code from then on. Empty if nothing is new."""
    by, used = {one.line: one for one in taken(made)}, set[tuple[str, str]]()
    before, out = list[Function](), list[str]()
    for step in cut.steps:
        for one in (by[n] for n in step.lines if n in by):
            for act in one.acts:
                if act.call != uses.AGAIN:
                    used |= {(act.call, ""), *((act.call, name) for name, _ in act.given)}
        now = _narrowed(made.functions, used)
        new = [one for one in now if one not in before]
        text = f"How the program is used from code: {uses.HOUSE}" if new else ""
        if new:
            text += "\nThese functions are new in this step, or take something more than before:\n"
            text += "\n".join(f"- {one}" for one in uses.manual(new))
        out.append(text)
        before = now
    return out


# --- What the owner reads. ---


def _which(numbers: Sequence[int]) -> str:
    *some, last = map(str, sorted(numbers))
    return f"line{'s' if some else ''} {f'{", ".join(some)} and ' if some else ''}{last}"


def _them(numbers: Sequence[int]) -> str:
    return "each of them" if len(numbers) > 1 else "it"


def in_words(made: Examples) -> list[Row]:
    """What the names in the tests mean."""
    used = {act.call for one in made.examples for act in one.acts}
    some = [one for one in made.functions if one.name in used]
    out = [Row(f"{one.name.replace('_', ' ')}: {one.does}", "  - ") for one in some]
    if unsaid := list(dict.fromkeys(two.unsaid for one in some for two in one.takes if two.unsaid)):
        text = " and ".join(f'"{one}"' for one in unsaid)
        out.append(Row(f"{text} stand where your words don't say which one.", "  - "))
    return out


def about(one: Example, made: Examples) -> list[Row]:
    """All that the owner has to read about a test. In the terminal and on the page it is the
    same."""
    rows = [Row(f"Your words: {one.says}", f"  {one.line:>3}. ")]
    if not one.code:
        return [*rows, Row(f"Why not: {one.why}", "       ")]
    for n, text in enumerate(uses.told(one.acts, made.functions), 1):
        rows.append(Row(text, f"       {n}) ", "          "))
    rows += [Row(doubt, "       ? ", "         ") for doubt in one.doubts]
    if said := how_decided(one, made):
        rows.append(Row(said, "       "))
    return rows


def how_decided(one: Example, made: Examples) -> str:
    said = dict(made.decided).get(mark(one, made.functions))
    if not one.doubts:
        return "Left out." if said is False else ""
    return {None: "NOT DECIDED YET.", True: "You said it is right.", False: "Left out."}[said]


def needed(made: Examples) -> list[Row]:
    """Where the owner is needed, and what became of all the others."""
    unsure, left = doubtful(made), undecided(made)
    fine, none = _fine(made), [one for one in made.examples if not one.code]
    if left:
        first = f"Please decide: {_which(left)}. Something about {_them(left)} is doubtful."
    elif unsure:
        first = "You decided about every doubtful one."
    else:
        first = "No test is doubtful."
    out = [first]
    if fine:
        out.append(
            f"They did what they should: {_which([one.line for one in fine])}. Each of these uses "
            "the names and amounts of your words, passes on a small program that we made only to "
            "try them, and fails if its line is broken or something else comes out."
        )
    if none:
        out.append(
            f"No such test: {_which([one.line for one in none])}. The reasons are below. "
            "What the tool can check there, it checks in its usual way."
        )
    out += [NO_REPLY.format(thing) for thing in made.not_looked]
    return [Row(text, "  - ") for text in out]


def _fine(made: Examples) -> list[Example]:
    return [one for one in made.examples if one.code and not one.doubts]


WHAT = (
    "Under each line of your charter stands how you see that it works. Written as a test, the "
    "tool can check just that once the step is built. Here you read what each test does. It "
    "has to be what your words say: if a test is wrong, good work is sent back."
)


def page(made: Examples, cut: Steps) -> str:
    unsure, fine = doubtful(made), _fine(made)
    none = [one for one in made.examples if not one.code]
    many = len(unsure) + len(fine)
    out = [*banner(made.model, "this page"), f"YOUR EXAMPLES AS TESTS: {many}", ""]
    out += [*lines_of(WHAT), "", "WHERE YOU ARE NEEDED", ""]
    out += [line for row in needed(made) for line in row.lines]
    if unsure:
        out += ["", "DOUBTFUL", ""]
        out += lines_of(
            'Type "right 5" if the test of line 5 means what you meant, or "leave 5" to do without '
            "it."
        )
    for title, some in (
        ("", unsure),
        ("THESE DID WHAT THEY SHOULD", fine),
        ("NO TEST IN CODE", none),
    ):
        out += ["", title] if title and some else []
        for one in some:
            out += ["", *(line for row in about(one, made) for line in row.lines)]
    if unsure or fine:
        out += ["", "WHAT THE WORDS IN THE TESTS MEAN", ""]
        out += [line for row in in_words(made) for line in row.lines]
    out += ["", "Signed." if made.signature else "Not signed."]
    return "\n".join(line.rstrip() for line in out) + "\n"


def as_code(made: Examples) -> str:
    """The same as code, for whoever wants to see it."""
    out = ["THE SAME TESTS AS CODE", "", *lines_of(uses.HOUSE), ""]
    for one in uses.manual(made.functions):
        out += lines_of(one, "  - ")
    for test in taken(made):
        out += ["", f"Line {test.line}:", "", *(f"    {line}" for line in test.code.splitlines())]
    return "\n".join(out) + "\n"
