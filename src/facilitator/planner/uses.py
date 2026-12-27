"""How the program is used from code, and what of the owner's words such a use tests.

The owner signs plain words: "You lend Emma to Ana for 2.50. Then the list shows Emma and Ana". A
model fills in a form that says the same: which functions are called, with which values, and what
has to come out. Plain code does the rest:

- **It writes the test.** No line of a test comes from the model, so none can do anything else.
- **It compares the form with the signed words.** Each name, amount and day in the one has to be in
  the other. What comes out by the owner's words has to be what is tested.
- **It says the form in words again,** so that nobody has to read code to see what is tested.

What code can't do: tell whether the right function is called. A program that is tried out shows
that, see `tryout.py`.
"""

from __future__ import annotations

import keyword
import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from datetime import date
from typing import Any

from facilitator.planner.amounts import value as number_of
from facilitator.planner.idea import Part, holds, plain, shown

HOUSE = (
    "The work itself is in program.py, in the class Program. Program(folder) opens what is kept in "
    "that folder, or begins with nothing, and keeps everything there. So a second Program(folder) "
    "knows all of it. The part in the terminal only asks, calls these functions and shows what "
    'they give. Names and other words are texts. Amounts are texts such as "10.00", and days are '
    'texts such as "2026-06-03". A function that refuses something raises ValueError with the '
    "message that the person sees, and then nothing is changed."
)
GIVEN = ("text", "amount", "day", "whole number", "yes or no", "list", "rows")
GIVES = ("nothing", *GIVEN)
MUST = ("", "be", "be in this order", "hold", "lack", "count", "refuse")
AGAIN = "start again"  # The program is closed and opened once more.

_AMOUNT = re.compile(r"(?<![\w.,-])\d+(?:[.,]\d+)*(?![\w-])")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_NAME = re.compile(r"\b[^\W\d_a-z][\w-]*")  # Begins with a capital letter.
_BEGINS = re.compile(r"(?:^|[.!?:;]\s+|[\"'(\u201c\u2018]\s*)$")
_THEN = re.compile(r"\b(?:then|shows?|says)\b", re.IGNORECASE)
_NOTHING = re.compile(r"\b(?:nothing|nobody|no|none|nowhere|empty|not|never)\b", re.IGNORECASE)
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_NO_NAME = {"I", *DAYS}


class Takes(Part):
    name: str
    what: str
    kind: str
    # What a test takes where the owner's words say nothing, such as who does it.
    unsaid: str = ""
    optional: bool = False


class Function(Part):
    name: str
    does: str
    takes: tuple[Takes, ...] = ()
    gives: str = "nothing"
    columns: tuple[str, ...] = ()  # What stands in each row.

    def head(self) -> str:
        return f"{self.name}({', '.join(f'{one.name}=None' if one.optional else one.name for one in self.takes)})"  # noqa: E501


class Act(Part):
    """One call, and what has to come out of it. Without `must`, it only leads up to that."""

    call: str
    given: tuple[tuple[str, Any], ...] = ()
    must: str = ""
    value: Any = None
    words: str = ""  # The signed words that this is.


# --- The functions. ---


def _text(row: Mapping[str, Any], key: str) -> str:
    found = row.get(key)
    return shown(found) if isinstance(found, str) else ""


def _fine(name: str) -> bool:
    return bool(re.fullmatch(r"[a-z][a-z0-9_]*", name)) and not keyword.iskeyword(name)


def functions_of(rows: Sequence[Any]) -> tuple[list[Function], list[str]]:
    """The functions that can be used, and what is wrong with the others."""
    found, faults = list[Function](), list[str]()
    for row in rows:
        row = row if isinstance(row, dict) else {}
        name, gives = _text(row, "name"), _text(row, "gives") or "nothing"
        some = row.get("takes")
        takes = [
            Takes(
                name=_text(one, "name"), what=_text(one, "what"), kind=_text(one, "kind"),
                unsaid=_text(one, "unsaid"), optional=one.get("optional") is True,
            )
            for one in (some if isinstance(some, list) else ())
            if isinstance(one, dict)
        ]  # fmt: skip
        columns = tuple(shown(str(one)) for one in row.get("columns") or ())
        names = [one.name for one in takes]
        if not _fine(name) or not all(map(_fine, names)) or len(set(names)) != len(names):
            faults.append(f'"{name}" or something that it takes has no usable name.')
        elif name in [one.name for one in found]:
            faults.append(f"{name} is there twice.")
        elif gives not in GIVES or any(one.kind not in GIVEN for one in takes):
            faults.append(f"{name} takes or gives something of an unknown kind.")
        elif (gives == "rows") != bool(columns):
            faults.append(f"{name} does not say what stands in its rows.")
        else:
            # What may be left out comes last, or Python would not take it.
            takes.sort(key=lambda one: one.optional)
            found.append(
                Function(
                    name=name, does=_text(row, "does"), takes=tuple(takes), gives=gives,
                    columns=columns,
                )
            )  # fmt: skip
    return found, faults


def manual(functions: Sequence[Function]) -> list[str]:
    """What the coding agent is told about them."""
    out = []
    for one in functions:
        gives = f"Gives {one.gives}" + (f": {', '.join(one.columns)}" if one.columns else "")
        what = "; ".join(f"{two.name}: {two.what} ({two.kind})" for two in one.takes)
        out.append(f"{one.head()}: {one.does} {f'{what}. ' if what else ''}{gives}.")
    return out


# --- One use, as the model gives it. ---


def _is(kind: str, value: Any) -> bool:
    match kind:
        case "text":
            return isinstance(value, str)
        case "amount":
            return isinstance(value, str) and bool(re.fullmatch(r"-?\d+(?:\.\d+)?", value))
        case "day":
            return isinstance(value, str) and bool(_day(value))
        case "whole number":
            return type(value) is int
        case "yes or no":
            return type(value) is bool
        case "list":
            return isinstance(value, list) and all(isinstance(one, str) for one in value)
        case "rows":
            return isinstance(value, list) and all(_is("list", one) for one in value)
    return False


def _day(text: str) -> date | None:
    try:
        return date.fromisoformat(text) if _DAY.fullmatch(text) else None
    except ValueError:
        return None


def _wanted(must: str, one: Function, value: Any) -> bool:
    """Is this something that can come out of the function?"""
    if must in ("hold", "lack"):
        return one.gives in ("text", "list", "rows") and _is("list", value) and bool(value)
    if must == "refuse":
        return _is("list", value)
    if must == "count":
        return one.gives in ("list", "rows") and type(value) is int
    if must == "be in this order" and one.gives not in ("list", "rows"):
        return False
    rows = value if one.gives == "rows" and isinstance(value, list) else ()
    return _is(one.gives, value) and all(len(row) == len(one.columns) for row in rows)


def acts_of(rows: Any, functions: Sequence[Function]) -> tuple[list[Act], list[str]]:
    """The calls, and what makes them unusable."""
    by, acts, faults = {one.name: one for one in functions}, list[Act](), list[str]()
    for row in rows if isinstance(rows, list) else ():
        row = row if isinstance(row, dict) else {}
        call, must = _text(row, "call"), _text(row, "must")
        if call == AGAIN:
            acts.append(Act(call=AGAIN, words=_text(row, "words")))
            continue
        if call not in by:
            faults.append(f'There is no function "{call}".')
            continue
        some = row.get("given")
        given = {
            _text(one, "name"): one.get("value")
            for one in (some if isinstance(some, list) else ())
            if isinstance(one, dict)
        }
        takes = {one.name: one for one in by[call].takes}
        if strange := sorted(given.keys() - takes.keys()):
            faults.append(f"{call} takes no {' and no '.join(strange)}.")
        elif lost := [one for one in takes if one not in given and not takes[one].optional]:
            faults.append(f"{call} needs {' and '.join(lost)}.")
        elif bad := [one for one in given if not _is(takes[one].kind, given[one])]:
            faults.append(f"{call} can't take this as {' and '.join(bad)}.")
        elif must not in MUST:
            faults.append(f'"{must}" is not one of the ways to look at what {call} gives.')
        elif must and not _wanted(must, by[call], row.get("value")):
            faults.append(f'{call} can\'t give what is expected of it with "{must}".')
        else:
            acts.append(
                Act(
                    call=call, given=tuple((one, given[one]) for one in takes if one in given),
                    must=must, value=row.get("value") if must else None, words=_text(row, "words"),
                )
            )  # fmt: skip
    if not faults and not any(one.must for one in acts):
        faults.append("Nothing is looked at, so nothing is tested.")
    return acts, faults


# --- The same names, amounts and days as in the signed words? ---


def _leaves(value: Any) -> Iterator[str]:
    if isinstance(value, list | tuple):
        for one in value:
            yield from _leaves(one)
    elif type(value) is int or isinstance(value, str):
        yield str(value)


def amounts_in(text: str) -> list[str]:
    return list(dict.fromkeys(one.rstrip(".,") for one in _AMOUNT.findall(_DAY.sub(" ", text))))


def names_in(text: str, known: Collection[str] = ()) -> list[str]:
    """Words with a capital letter. One that begins a sentence only counts if it is `known`."""
    return list(
        dict.fromkeys(
            one[0]
            for one in _NAME.finditer(text)
            if one[0] not in _NO_NAME
            and (one[0] in known or not _BEGINS.search(text[: one.start()]))
        )
    )  # fmt: skip


def named(value: Any) -> list[str]:
    """Every word with a capital letter in what a test takes or expects."""
    words = [one[0] for leaf in _leaves(value) for one in _NAME.finditer(leaf)]
    return list(dict.fromkeys(words))


def names_of(texts: Sequence[str]) -> set[str]:
    """Every name in all that was signed."""
    return {name for text in texts for name in names_in(text)}


def _equal(one: str, other: str) -> bool:
    if _AMOUNT.fullmatch(one) and _AMOUNT.fullmatch(other):
        return number_of(one) == number_of(other)
    return plain(one) == plain(other)


def _has(text: str, word: str) -> bool:
    """Also "books" for "book", and "Tuesday's" for "Tuesday"."""
    return any(holds(f"{word}{end}", text) for end in ("", "s", "'s", "\u2019s"))


def stands_in(leaf: str, unsaid: str) -> bool:
    """Is it the word that a test takes where the owner's say nothing? A second one has a number."""
    return bool(unsaid) and bool(re.fullmatch(rf"{re.escape(unsaid)}(?: \d)?", leaf))


def _says(text: str, leaf: str) -> bool:
    """Do the signed words say this?"""
    if day := _day(leaf):
        return leaf in text or _has(text, DAYS[day.weekday()])
    if _AMOUNT.fullmatch(leaf.lstrip("-")):
        return any(_equal(leaf.lstrip("-"), one) for one in amounts_in(text))
    return _has(text, leaf)


def _is_one(leaf: str, unsaid: Mapping[Any, str]) -> bool:
    return any(stands_in(leaf, one) for one in unsaid.values())


def _nothing(leaf: str) -> bool:
    return bool(re.fullmatch(r"0+(?:\.0+)?", leaf)) or not leaf


def differs(
    text: str, acts: Sequence[Act], functions: Sequence[Function], known: Collection[str] = ()
) -> list[str]:
    """What the test and the signed words don't have in common, in words for the owner."""
    unsaid = {(one.name, two.name): two.unsaid for one in functions for two in one.takes}
    found, used, looked = list[str](), list[str](), list[str]()
    days = set[date]()
    for act in acts:
        if act.words and not holds(act.words, text):
            found.append(f'It rests on "{act.words}", and you did not write that.')
        wanted = [*_leaves(act.value)]
        given = [(name, leaf) for name, some in act.given for leaf in _leaves(some)]
        used += [*wanted, *(leaf for _, leaf in given)]
        if act.must:
            looked += [*wanted, *(leaf for _, leaf in given)]
        new = [leaf for name, leaf in given if not stands_in(leaf, unsaid[act.call, name])]
        # A count is worked out from the words. So it is only looked at below, where it is missing.
        # And what a stand-in gets has its name.
        new += [] if act.must == "count" else [one for one in wanted if not _is_one(one, unsaid)]
        days |= {day for leaf in new if (day := _day(leaf))}
        found += [
            f'It uses "{leaf}", and your words don\'t say that.'
            for leaf in new
            if not _says(text, leaf) and not (_nothing(leaf) and _NOTHING.search(text))
        ]
    if days and ((max(days) - min(days)).days > 6):
        found.append("Its days are more than a week apart, so they may not be the ones you mean.")

    def there(sought: str, some: Sequence[str]) -> bool:
        return any(_equal(sought, one) or holds(sought, one) for one in some)

    named = {DAYS[day.weekday()] for leaf in used if (day := _day(leaf))}
    things = [*amounts_in(text), *names_in(text, known)]
    found += [
        f'Your words say "{one}", and it never uses that.' for one in things if not there(one, used)
    ]
    found += [
        f'Your words say "{day}", and it never uses that day.'
        for day in DAYS
        if _has(text, day) and day not in named
    ]
    # What comes out stands behind a "then", or a "shows".
    comes = text[then.end() :] if (then := _THEN.search(text)) else ""
    found += [
        f'By your words "{one}" comes out, and it doesn\'t look at that.'
        for one in (*amounts_in(comes), *names_in(comes, known))
        if there(one, used) and not there(one, looked)
    ]
    return list(dict.fromkeys(found))


# --- The test, written by code. ---

_SPLIT = r'r"\w+(?:[.,]\w+)*"'


def _set(values: Sequence[str]) -> str:
    return "{" + ", ".join(_quoted(one) for one in dict.fromkeys(values)) + "}"


def _quoted(value: Any) -> str:
    """As people write it: with double quotes, if there is none inside."""
    if isinstance(value, list | tuple):
        return "[" + ", ".join(map(_quoted, value)) + "]"
    text = repr(value)
    simple = isinstance(value, str) and text[0] == "'" and '"' not in text and "\\" not in text
    return f'"{text[1:-1]}"' if simple else text


def _call(act: Act, function: Function) -> str:
    may = {one.name for one in function.takes if one.optional}
    given = ", ".join(
        f"{name}={_quoted(some)}" if name in may else _quoted(some) for name, some in act.given
    )
    return f"p.{act.call}({given})"


def _looks(act: Act, function: Function) -> list[str]:
    call, value, gives = _call(act, function), act.value, function.gives
    match act.must:
        case "":
            return [call]
        case "refuse":
            says = (
                [f"    assert {_set(value)} <= set(re.findall({_SPLIT}, str(refused)))"]
                if value
                else ["    pass"]
            )
            return ["try:", f"    {call}", "except ValueError as refused:", *says,
                    "else:", '    raise AssertionError("it was not refused")']  # fmt: skip
        case "count":
            return [f"assert len({call}) == {value}"]
        case "be in this order":
            what = f"map(list, {call})" if gives == "rows" else call
            return [f"assert [*{what}] == {_quoted(value)}"]
        case "be" if gives in ("rows", "list"):
            what = f"map(list, {call})" if gives == "rows" else call
            return [f"assert sorted({what}) == {_quoted(sorted(value))}"]
        case "be":
            return [f"assert {call} == {_quoted(value)}"]
    if gives == "rows":
        if act.must == "lack":
            return [f"assert not any({_set(value)} <= set(row) for row in {call})"]
        # In the order of the columns. Else nobody would notice who gives and who gets it.
        return [
            f"assert any(all(one in row for one in {_quoted(value)}) for row in map(iter, {call}))"
        ]
    words = f"re.findall({_SPLIT}, {call})" if gives == "text" else call
    if act.must == "lack":
        return [f"assert not {_set(value)} & set({words})"]
    return [f"assert {_set(value)} <= set({words})"]


def code(acts: Sequence[Act], functions: Sequence[Function]) -> str:
    by, lines = {one.name: one for one in functions}, list[str]()
    again = any(act.call == AGAIN for act in acts)
    for act in acts:
        lines += ["p = Program(folder)"] if act.call == AGAIN else _looks(act, by[act.call])
    begin = ["folder = mkdtemp()", "p = Program(folder)"] if again else ["p = Program(mkdtemp())"]
    imports = ["import re"] if any("re.findall" in line for line in lines) else []
    imports += ["from tempfile import mkdtemp", "from program import Program"]
    return "\n".join([*imports, *begin, *lines])


# --- The same in words. ---


def _said(value: Any) -> str:
    if isinstance(value, list | tuple):
        rows = any(isinstance(one, list | tuple) for one in value)
        return (" / " if rows else ", ").join(map(_said, value)) or "nothing"
    if isinstance(value, bool):
        return "yes" if value else "no"
    text = str(value)
    if day := _day(text):
        return f"{DAYS[day.weekday()]} ({text})"
    return text or "nothing"


def told(acts: Sequence[Act], functions: Sequence[Function]) -> list[str]:
    """What the test does, one line for each call."""
    by, out = {one.name: one for one in functions}, list[str]()
    for act in acts:
        if act.call == AGAIN:
            out.append("The program is closed and started again.")
            continue
        given = "; ".join(f"{name.replace('_', ' ')}: {_said(some)}" for name, some in act.given)
        call = act.call.replace("_", " ") + (f" ({given})" if given else "")
        rows = by[act.call].gives == "rows"
        many = f"{'row' if rows else 'entr'}{'' if rows else 'y' if act.value == 1 else 'ies'}"
        value = _said(act.value)
        out.append(
            {
                "": call,
                "be": f"{call} has to give exactly: {value}",
                "be in this order": f"{call} has to give, in this order: {value}",
                "hold": f"{call} has to show{' in one row, in this order' if rows else ''}: "
                f"{value}",
                "lack": f"{call} must not show: {value}",
                "count": f"{call} has to give {value} {many}{'s' * (rows and act.value != 1)}",
                "refuse": f"{call} has to be refused"
                + (f", and the message has to say: {value}" if act.value else ""),
            }[act.must]
        )
    return out
