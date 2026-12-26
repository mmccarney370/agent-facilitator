"""Looks for signs of nonsense in the replies of the sealed run. See the README.

    python nonsense.py            # refuses until the score is on GitHub
    python nonsense.py old        # the same signs in the replies of older experiments
    python nonsense.py broken     # and in tries of 22 December, when the model had gone bad

The rule for the model server goes by its errors. A loaded model that has gone bad and writes
nonsense without an error stays unnoticed. The signs were fixed before the first sealed task ran.
This only reports: no verdict and no score changes, whatever it finds. It shows counts and no text.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

import lost_checks

Row = dict[str, Any]
HERE = Path(__file__).parent
# At least three signs long, with two different ones and a letter, 20 times in a row or more.
AGAIN = re.compile(r"(?=\S*[^\W\d_])(\S{3,40}?)(?:\s*\1){19,}")
RESERVED = re.compile(r"<unused\d+>|<\|[^|<>\s]{1,40}\|>|<SPECIAL_\d+>|<pad>|<unk>|\ufffd")
FEW_WORDS, FOREIGN = 20, 0.05


def same_word(thought: str, reply: str) -> bool:
    return any(
        len(set(found[1])) > 1 for text in (thought, reply) for found in AGAIN.finditer(text)
    )


def same_line(thought: str, reply: str) -> bool:
    """One line of three words or more, ten times in a row."""
    many, last = 0, ""
    for line in (*thought.splitlines(), "", *reply.splitlines()):
        many = many + 1 if line == last and len(line.split()) >= 3 else 1
        last = line
        if many >= 10:
            return True
    return False


def reserved(thought: str, reply: str) -> bool:
    return bool(RESERVED.search(thought) or RESERVED.search(reply))


def foreign(thought: str, reply: str) -> bool:
    """More than 1 letter in 20 is from another script than ours."""
    letters = [one for one in thought + reply if one.isalpha()]
    return sum(one > "\u024f" for one in letters) > FOREIGN * max(1, len(letters))


def hardly_thought(thought: str, reply: str) -> bool:
    return len(thought.split()) < FEW_WORDS


SIGNS: dict[str, Callable[[str, str], bool]] = {
    "the same word 20 times in a row": same_word,
    "the same line 10 times in a row": same_line,
    "a word that the model keeps for itself": reserved,
    "more than 1 letter in 20 from another script": foreign,
    "fewer than 20 words of thinking": hardly_thought,
}


def written(reply: str) -> str:
    """The texts in a reply, as they were meant: a line break is one, and not two signs."""
    try:
        return "\n".join(strings(json.loads(reply)))
    except ValueError:
        return reply.replace("\\n", "\n")


def signs(body: Row, *, thinks: bool = True) -> set[str]:
    """Of one reply of the server."""
    message = body.get("message") or {}
    thought, reply = str(message.get("thinking") or ""), str(message.get("content") or "")
    plain = written(reply)
    found = {
        name for name, has in SIGNS.items()
        if (thinks or has is not hardly_thought) and has(thought, plain)
    }  # fmt: skip
    if body.get("done_reason") != "length" and "error" not in body:
        try:
            json.loads(reply)
        except ValueError:
            found.add("no usable form, and it was not cut off")
    return found


def told(rows: Iterable[tuple[str, Row]], *, thinks: bool = True) -> tuple[list[str], set[str]]:
    """Counts of the signs, and the tasks that have one. The rows come in the order of asking."""
    total, on, tasks = Counter[str](), dict[str, set[str]](), set[str]()
    replies = errors = cut = row_now = row_most = 0
    for task, body in rows:
        if "error" in body:
            errors += 1  # The server noticed that by itself.
            continue
        replies += 1
        cut += body.get("done_reason") == "length"
        found = signs(body, thinks=thinks)
        row_now = row_now + 1 if found else 0
        row_most = max(row_most, row_now)
        for one in found:
            total[one] += 1
            on.setdefault(one, set()).add(task)
        tasks |= {task} if found else set()
    names = [*SIGNS, *(["no usable form, and it was not cut off"] if thinks else [])]
    lines = [
        f"{replies} replies, {cut} of them cut off at their longest, and {errors} errors.\n",
        "| Sign | Replies | Tasks |", "|---|---|---|",
        *(f"| {one} | {total[one]} | {len(on.get(one, ()))} |" for one in names
          if thinks or SIGNS.get(one) is not hardly_thought),
        f"\nReplies with a sign directly after each other, at most: {row_most}. A model that has "
        "gone bad would show it in every reply until it is loaded afresh.",
    ]  # fmt: skip
    return lines, tasks


def kept(place: Path) -> Iterator[tuple[str, Row]]:
    for path in sorted(place.glob("*.json"), key=lambda path: int(path.stem.split("-")[1])):
        yield path.stem.split("-")[0], json.loads(path.read_text())


def old() -> Iterator[tuple[str, Row]]:
    """What the same model wrote on 21 December. The thinking was not kept then."""
    folder = HERE.parent / "2026-12-21-second-solution"
    for name in ("second", "checks-examples"):
        for number, row in enumerate(json.loads((folder / f"{name}.json").read_text())):
            for text in filter(lambda one: len(one) > 40, strings(row)):
                yield f"{name} {number}", {"message": {"content": json.dumps(text)}}


def strings(row: Any) -> Iterator[str]:
    if isinstance(row, str):
        yield row
    elif isinstance(row, dict | list):
        for one in row.values() if isinstance(row, dict) else row:
            yield from strings(one)


def broken() -> list[str]:
    """How many of the tries in which the model had gone bad does the first sign notice?"""
    place = Path.home() / ".local/share/agent-facilitator/sealed-authors/b1/work"
    bad = [
        text for path in place.glob("*.json") if "<unused" in (text := path.read_text())
    ]  # fmt: skip
    return [
        f"{len(bad)} tries with the meaningless word. Noticed by the first sign: "
        f"{sum(same_word('', text) for text in bad)}, by the third: "
        f"{sum(reserved('', text) for text in bad)}."
    ]


def main() -> None:
    match sys.argv[1:]:
        case ["old"]:
            print("\n".join(told(old(), thinks=False)[0]))
        case ["broken"]:
            print("\n".join(broken()))
        case []:
            lost_checks.must_be_published()
            lines, tasks = told(kept(lost_checks.SET / "raw"))
            print("\n".join(lines))
            print("\n## The verdicts on the tasks with a sign\n")
            key = json.loads((lost_checks.SET / "key.json").read_text())
            ends = {True: Counter[str](), False: Counter[str]()}
            for number in sorted(tasks):
                result = json.loads((lost_checks.SET / f"results/{number}.json").read_text())
                for piece, work in result["work"].items():
                    ends[key[piece]["correct"]][work["states"][lost_checks.RULE]] += 1
            for correct, name in ((False, "Wrong"), (True, "Correct")):
                print(f"- {name} pieces: {dict(ends[correct])}")
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
