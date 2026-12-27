"""A stand-in for a model: it gives replies that were written beforehand, and thinks nothing.

It shows how the planner works without a graphics card or money. Like a real model it only sees the
prompt, so that a reply can depend on what the owner answered:

- `if`: the row is given only if all of these words are in the prompt;
- `unless`: and only if none of these are;
- a row that quotes words is given only if they are there. `invented` keeps a quote that is not;
- `between`: two lines. The row is given when they are looked at together.

Numbers in the prompt depend on the answers too. So a reply may name a question by its text, an
option by its text and a place by its words, and the number is looked up here.

Some prompts want a word about every line. What the script says nothing about gets the plainest
reply: no case, nothing to round, nothing that the tool can't build, nothing given up. A line that
no step names goes into the smallest one. So a real model has to work for what is given here for
free.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from facilitator.planner.idea import plain
from facilitator.verify.reviewer import NoAnswer

_NUMBERED = re.compile(r"^(\d+)\. (.*)$", re.MULTILINE)


_PLAINEST: dict[str, dict[str, Any]] = {
    "pairs": {"open": False},
    "rounding": {"settled": True},
    "limits": {"most": False},
    "able": {"needs": "nothing"},
}


class Scripted:
    def __init__(self, replies: Mapping[str, Any]) -> None:
        self.replies = replies

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        title = schema["title"]
        reply = self.replies.get(title, {})
        if reply is None:
            raise NoAnswer("the script has no reply here")
        if title == "against":
            return _against(reply, prompt, schema)
        if title == "another":  # The script names the question, and the answer that is better.
            said = plain(prompt)
            rows = [row for row in reply.get("questions", ()) if plain(row["question"]) in said]
            return {"suggested": 0, **rows[0]} if rows else {}
        if title == "open":  # One question for each name, and no list.
            return {
                key: _resolved(reply[key], prompt)
                for key in schema["required"]
                if key in reply and _given(reply[key], prompt)
            }
        made = {
            key: [_resolved(row, prompt) for row in reply.get(key, ()) if _given(row, prompt)]
            for key in schema["required"]
        }
        (key,) = made if title in _PLAINEST or title == "steps" else ("",)
        if title in _PLAINEST:
            named = {row.get("number") for row in made[key]}
            numbers = [int(n) for n, _ in _NUMBERED.findall(prompt)]
            made[key] += [{"number": n} | _PLAINEST[title] for n in numbers if n not in named]
        elif title == "steps":
            _share_out(made[key], prompt)
        return made


def _against(reply: Mapping[str, Any], prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    """The script names an answer, and the words of the owner's that are lost with it."""
    said, _, listed = prompt.partition("These are answers to it:")
    texts, made = dict(_NUMBERED.findall(listed)), dict[str, Any]()
    for key, form in schema["properties"].items():
        numbers = form["properties"]["each"]["required"]
        each, lost = dict.fromkeys(numbers, "not about it"), list[dict[str, Any]]()
        for row in reply.get("answers", ()):
            number = str(_place(row["words"], said)[0])
            if plain(row["answer"]) in plain(texts[key]) and number in each:
                each[number] = "in part" if row.get("part") else "given up"
                lost.append({"number": int(number), "words": row["words"], "what": row["what"]})
        made[key] = {"each": each, "lost": lost}
    return made


def _share_out(steps: list[Any], prompt: str) -> None:
    named = {n for step in steps for n in step["lines"]}
    for number, _ in _NUMBERED.findall(prompt):
        if steps and int(number) not in named:
            min(steps, key=lambda step: len(step["lines"]))["lines"].append(int(number))


def _given(row: Any, prompt: str) -> bool:
    if not isinstance(row, dict):
        return True
    said = plain(prompt)
    if "between" in row and not _other(row["between"], prompt):
        return False
    if isinstance(row.get("case"), str) and "options" in row and not _case(row["case"], prompt):
        return False
    if isinstance(row.get("sentence"), str) and not _place(row["sentence"], prompt)[0]:
        return False
    quotes = [*row.get("about", ()), *row.get("from", ())]
    if not row.get("invented") and any(not _place(one["words"], prompt)[0] for one in quotes):
        return False
    return all(plain(one) in said for one in row.get("if", ())) and not any(
        plain(one) in said for one in row.get("unless", ())
    )


def _place(words: str, prompt: str, *, last: bool = False) -> tuple[int, str]:
    """The number of the first line, or of the last one, that has these words."""
    found = [(int(n), line) for n, line in _NUMBERED.findall(prompt) if plain(words) in plain(line)]
    return found[-1 if last else 0] if found else (0, "")


def _other(between: list[str], prompt: str) -> int:
    """The number of the line that is looked at together with the one that has the other words."""
    one = re.search(r"^Take this one of them:\n\n(.*)$", prompt, re.MULTILINE)
    for here, there in (between, between[::-1]):
        if one and plain(here) in plain(one[1]):
            return _place(there, prompt)[0]
    return 0


def _case(words: str, prompt: str) -> int:
    found = re.findall(r"^Case (\d+): (.*)$", prompt, re.MULTILINE)
    return next((int(n) for n, text in found if plain(words) in plain(text)), 0)


def _option(words: str, line: str) -> int:
    parts = re.split(r" \((\d)\) ", line)
    numbers = zip(parts[1::2], parts[2::2], strict=True)
    return next((int(n) for n, text in numbers if plain(text).startswith(plain(words))), 0)


def _resolved(row: Any, prompt: str) -> Any:
    if isinstance(row, list) and any(isinstance(one, dict) for one in row):
        return [_resolved(one, prompt) for one in row if _given(one, prompt)]
    if isinstance(row, list):
        return [_place(one, prompt, last=True)[0] if isinstance(one, str) else one for one in row]
    if not isinstance(row, dict):
        return row
    made = {key: value for key, value in row.items() if key not in ("if", "unless", "invented")}
    for key in ("about", "from"):
        if key in made:
            made[key] = [_quote(one, prompt) for one in made[key]]
    if "between" in made:
        made["number"] = _other(made.pop("between"), prompt)
    if "options" in made and isinstance(made.get("case"), str):
        made["case"] = _case(made["case"], prompt)
    for key in ("lines", "needs"):
        if isinstance(made.get(key), list):  # What is not there after these answers is left out.
            made[key] = [n for n in _resolved(made[key], prompt) if n]
    if "words" in made and "number" not in made:
        made = _quote(made, prompt)
    # In a list of questions, a text stands for the number of the question.
    line = ""
    if "options" not in made:
        for key in ("question", "after"):
            if isinstance(made.get(key), str):
                made[key], found = _place(made[key], prompt, last=True)
                line = found if key == "question" else line
                if key == "after":
                    made["answers"] = [_option(one, found) for one in made.get("answers", ())]
        for key in ("suggested", "simpler"):
            if isinstance(made.get(key), str):
                made[key] = _option(made[key], line)
        if "questions" in made:
            made["questions"] = _resolved(made["questions"], prompt)
        if isinstance(made.get("sentence"), str):
            made["number"] = _place(made.pop("sentence"), prompt)[0]
    elif isinstance(condition := made.get("only_if"), dict):
        number, found = _place(condition["question"], prompt, last=True)
        options = [_option(one, found) for one in condition["options"]]
        made["only_if"] = {"question": number, "options": options}
    return made


def _quote(one: dict[str, Any], prompt: str) -> dict[str, Any]:
    return one if "number" in one else {**one, "number": _place(one["words"], prompt)[0]}
