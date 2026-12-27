"""Works out the amounts in examples and tests, because a model gets them wrong.

A test that says that 10.01666 is 10.01 to the nearest cent would make a right program fail. So:

- **What is rounded is rounded again.** If a text has the exact number and the rounded one, code
  needs no model. It puts in the right number itself.
- **What is calculated is calculated again.** A model says which calculation a number comes from,
  and code does it. If the results differ, the model may correct the numbers, and nothing but the
  numbers. Then code calculates once more.
- **What still differs is marked.** The page says what we get, and the owner judges.

What code can't do: notice a wrong number that no other number in the text leads to, or tell if the
calculation that the model names is the one that is meant.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from math import floor

from facilitator.planner import wording as w
from facilitator.planner.idea import shown
from facilitator.planner.wording import rows_of
from facilitator.verify.reviewer import Ask, NoAnswer

_NUMBER = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)*(?![\w])")
_ROUNDS = re.compile(r"\b(?:round\w*|nearest|cents?|exact\w*|decimals?)\b", re.IGNORECASE)
# Then a result next to the nearest one can be meant.
_NOT_NEAREST = re.compile(
    r"\b(?:round\w* (?:up|down)|cuts? off|truncat\w*|left over|leftover|remain\w*|odd cent"
    r"|(?:cent|penny) (?:more|less|extra)|(?:extra|last|missing) (?:cent|penny)|about|around"
    r"|roughly|nearly|almost|approximately)\b",
    re.IGNORECASE,
)
_SUM = re.compile(
    r"(?<![\w.,])(\(?\d[\d.,]*(?:\s*[-+*/\u00d7\u00f7]\s*\(?\d[\d.,]*\)?)+)\s*=\s*(\d+(?:[.,]\d+)*)(?![\w])"
)
LONGEST = 200


@dataclass
class Group:
    """Texts that belong together, such as the answers to one question and their tests."""

    texts: list[str]
    context: str = ""  # Read as well, and never changed. Such as the owner's own words.
    wrong: list[str] = field(default_factory=list)  # What still doesn't come out.


def places_of(text: str) -> int:
    """How many digits stand behind the point."""
    plain = _plain(text)
    return len(plain.partition(".")[2])


def _plain(text: str) -> str:
    """ "1,000.50", "1.000,50" and "10,50" the way in which a program writes them."""
    signs = [c for c in text if c in ".,"]
    if not signs:
        return text
    last = signs[-1]
    head, _, tail = text.rpartition(last)
    only = len(set(signs)) == 1
    # "1,000" is a thousand, and so is "1.000.000". "1.000" may be either, and stays as it is.
    if only and len(tail) == 3 and (last == "," or len(signs) > 1) and head.strip("0"):
        return text.replace(last, "")
    return re.sub(r"[.,]", "", head) + "." + tail


def value(text: str) -> Fraction:
    return Fraction(_plain(text))


def nearest(exact: Fraction, places: int) -> Fraction:
    many = 10**places
    whole = floor(abs(exact) * many + Fraction(1, 2))
    return Fraction(whole if exact >= 0 else -whole, many)


def written(number: Fraction, places: int) -> str:
    return f"{float(nearest(number, places)):.{places}f}"


def worked_out(calculation: str) -> Fraction | None:
    """The result, or None if this is no plain calculation. Nothing in it is ever run."""
    text = calculation.replace("\u00d7", "*").replace("\u00f7", "/").strip()
    text = _NUMBER.sub(lambda one: _plain(one[0]), text)
    if not text or len(text) > LONGEST or not re.fullmatch(r"[\d.+\-*/() ]+", text) or "**" in text:
        return None

    def result(node: ast.AST) -> Fraction:
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return Fraction(str(node.value))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
            inner = result(node.operand)
            return -inner if isinstance(node.op, ast.USub) else inner
        if isinstance(node, ast.BinOp):
            a, b = result(node.left), result(node.right)
            match node.op:
                case ast.Add():
                    return a + b
                case ast.Sub():
                    return a - b
                case ast.Mult():
                    return a * b
                case ast.Div():
                    return a / b
        raise ValueError(text)

    try:
        return result(ast.parse(text, mode="eval").body)
    except (SyntaxError, ValueError, ZeroDivisionError, RecursionError):
        return None


def fits(exact: Fraction, said: str, text: str) -> bool:
    """Is this number what the calculation gives, as exactly as it is written?"""
    number, places = value(said), places_of(said)
    if number in (exact, nearest(exact, places)):
        return True
    step = Fraction(1, 10**places)
    if abs(number - exact) >= step:
        return False
    # Right in the middle, both neighbours are right. So they are if the rest is given to somebody.
    both = {floor(exact / step) * step, (floor(exact / step) + 1) * step}
    there = {value(one) for one in _NUMBER.findall(text)}
    return (
        2 * abs(number - exact) == step
        or bool(_NOT_NEAREST.search(text))
        or both <= there
    )  # fmt: skip


def _rounded_again(group: Group) -> None:
    """Puts in the right number where the exact one stands next to it."""
    everything = " ".join([group.context, *group.texts])
    if not _ROUNDS.search(everything):
        return
    exact = {one for one in _NUMBER.findall(everything) if places_of(one) > 2}
    for n, text in enumerate(group.texts):

        def right(one: re.Match[str], text: str = text) -> str:
            places = places_of(one[0])
            for other in exact:
                near = value(other)
                if (
                    0 < places < places_of(other)
                    and abs(near - value(one[0])) < Fraction(1, 10**places)
                    and not fits(near, one[0], everything)
                ):
                    made = written(near, places)
                    return made.replace(".", ",") if "," in one[0] and "." not in one[0] else made
            return one[0]

        group.texts[n] = _NUMBER.sub(right, text)


def _sums(text: str) -> list[str]:
    """What is wrong with the calculations that stand in the text as such."""
    return [
        _differs(one[1], exact, one[2])
        for one in _SUM.finditer(text)
        if (exact := worked_out(one[1])) is not None and not fits(exact, one[2], text)
    ]


def _differs(calculation: str, exact: Fraction, said: str) -> str:
    places = max(2, places_of(said)) if exact.denominator > 1 else places_of(said)
    return f"{calculation.strip()} is {written(exact, places)}, and not {said}"


def _without_numbers(text: str) -> str:
    return " ".join(_NUMBER.sub("#", text).split())


async def _calculated(texts: Sequence[str], ask: Ask, seed: int) -> dict[int, list[str]] | None:
    """What doesn't come out, by the place of the text. None: the model gave no usable reply."""
    listed = "\n".join(f"{n}. {text}" for n, text in enumerate(texts, 1))
    try:
        reply = await ask(
            w.AMOUNTS.format(listed=listed), w.rows("amounts", **w.AMOUNTS_FORM), seed
        )
        rows = rows_of(reply, "calculations")
    except NoAnswer:
        return None
    found: dict[int, list[str]] = {}
    for row in rows:
        number = row.get("number") if isinstance(row, dict) else None
        if not isinstance(number, int) or not 1 <= number <= len(texts):
            continue
        text, said = texts[number - 1], shown(str(row.get("gives", "")))
        calculation = shown(str(row.get("calculation", "")))
        there, used = _NUMBER.findall(text), _NUMBER.findall(calculation)
        # Only numbers of the text prove anything. How many people there are may stand in words.
        if said not in there or not set(used) & set(there) or len(used) < 2:
            continue
        exact = worked_out(calculation)
        if exact is not None and not fits(exact, said, text):
            found.setdefault(number - 1, []).append(_differs(calculation, exact, said))
    return found


async def check(groups: Sequence[Group], ask: Ask, seed: int = 0) -> bool:
    """Corrects the texts in their place, and marks what doesn't come out. Did the model reply?"""
    for group in groups:
        _rounded_again(group)
    where = [
        (group, n)
        for group in groups
        for n, text in enumerate(group.texts)
        if len(_NUMBER.findall(text)) > 1
    ]
    if not where:
        return True

    async def faults(some: Sequence[tuple[Group, int]]) -> dict[int, list[str]] | None:
        texts = [group.texts[n] for group, n in some]
        found = await _calculated(texts, ask, seed)
        both = {n: [*_sums(text), *(found or {}).get(n, ())] for n, text in enumerate(texts)}
        some_wrong = {n: list(dict.fromkeys(why)) for n, why in both.items() if why}
        return some_wrong if found is not None or some_wrong else None

    wrong = await faults(where)
    if wrong is None:
        return False
    if not wrong:
        return True
    order = list(wrong)
    listed = "\n\n".join(
        f"{n}. {where[place][0].texts[where[place][1]]}\nWe calculate: {'; '.join(wrong[place])}."
        for n, place in enumerate(order, 1)
    )
    try:
        form = w.rows("amounts again", **w.AMOUNTS_AGAIN_FORM)
        rows = rows_of(await ask(w.AMOUNTS_AGAIN.format(listed=listed), form, seed), "texts")
    except NoAnswer:
        rows = []
    changed: list[int] = []
    for row in rows:
        number = row.get("number") if isinstance(row, dict) else None
        if not isinstance(number, int) or not 1 <= number <= len(order):
            continue
        group, n = where[order[number - 1]]
        text = shown(str(row.get("text", "")))
        # Only numbers may change. Anything else would be a text that nobody has looked at.
        if text != group.texts[n] and _without_numbers(text) == _without_numbers(group.texts[n]):
            group.texts[n] = text
            changed.append(order[number - 1])
    if changed:
        again = await faults([where[place] for place in changed])
        for n, place in enumerate(changed):
            wrong.pop(place)
            if again and n in again:
                wrong[place] = again[n]
    for place, why in sorted(wrong.items()):
        where[place][0].wrong += why
    return True


def told(wrong: Sequence[str]) -> str:
    return f"THE NUMBERS HERE DON'T COME OUT: {'; '.join(wrong)}. Please check them yourself."
