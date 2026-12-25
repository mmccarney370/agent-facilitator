"""A stand-in for a model: it gives replies that were written beforehand, and thinks nothing.

It shows how the planner works without a graphics card or money. Like a real model it only sees the
prompt, so that a reply can depend on what the owner answered:

- `if`: the row is given only if all of these words are in the prompt;
- `unless`: and only if none of these are;
- a row that quotes words is given only if they are there. `invented` keeps a quote that is not.

Numbers in the prompt depend on the answers too. So a reply may name a question by its text, an
option by its text and a place by its words, and the number is looked up here.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from facilitator.planner.idea import plain
from facilitator.verify.reviewer import NoAnswer

_NUMBERED = re.compile(r"^(\d+)\. (.*)$", re.MULTILINE)


class Scripted:
    def __init__(self, replies: Mapping[str, Any]) -> None:
        self.replies = replies

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        reply = self.replies.get(schema["title"], {})
        if reply is None:
            raise NoAnswer("the script has no reply here")
        return {
            key: [_resolved(row, prompt) for row in reply.get(key, ()) if _given(row, prompt)]
            for key in schema["required"]
        }


def _given(row: Any, prompt: str) -> bool:
    if not isinstance(row, dict):
        return True
    said = plain(prompt)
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


def _option(words: str, line: str) -> int:
    parts = re.split(r" \((\d)\) ", line)
    numbers = zip(parts[1::2], parts[2::2], strict=True)
    return next((int(n) for n, text in numbers if plain(text).startswith(plain(words))), 0)


def _resolved(row: Any, prompt: str) -> Any:
    if isinstance(row, list):
        return [_place(one, prompt, last=True)[0] if isinstance(one, str) else one for one in row]
    if not isinstance(row, dict):
        return row
    made = {key: value for key, value in row.items() if key not in ("if", "unless", "invented")}
    for key in ("about", "from"):
        if key in made:
            made[key] = [_quote(one, prompt) for one in made[key]]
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
