"""Asks a model to read a change against the rules that no lint can check.

Its answer is a note for the owner. It never changes a verdict: how often it is right has not been
measured. Plain code drops any note whose quoted line is not in the change.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any

from facilitator.verify.reviewer import Ask
from facilitator.workspace.snapshots import added_lines, changed_files

_TEXT = {"type": "string"}
_NOTES: dict[str, Any] = {
    "type": "object",
    "properties": {
        "breaches": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"rule": {"type": "integer"}, "line": _TEXT, "why": _TEXT},
                "required": ["rule", "line", "why"],
            },
        }
    },
    "required": ["breaches"],
}

_READ = """A project has standing rules. Someone changed the project. List each place where the \
added code clearly breaks a rule. If nothing does, give an empty list.

RULES:
{rules}

ADDED LINES, BY FILE:
{added}

For each breach give:
- rule: the number of the rule.
- line: the added line that breaks it, copied exactly.
- why: one short sentence."""

# About 15,000 tokens, which leaves room for the answer.
MAX_CHARS = 60_000


async def read_rules(
    ask: Ask, rules: Sequence[str], before: Path, after: Path, seed: int = 0
) -> tuple[str, ...]:
    added = {
        name.as_posix(): b"\n".join(added_lines(before / name, after / name)).decode(
            "utf-8", "replace"
        )
        for name in changed_files(before, after)
    }
    text = "\n\n".join(f"--- {name}\n{lines}" for name, lines in added.items() if lines.strip())
    if not rules or not text:
        return ()
    if len(text) > MAX_CHARS:
        return ("The change was too large to read against the judged rules.",)
    listed = "\n".join(f"{number}. {rule}" for number, rule in enumerate(rules, 1))
    reply = await ask(_READ.format(rules=listed, added=text), _NOTES, seed)
    notes = []
    for breach in reply["breaches"]:
        number, line = breach["rule"], breach["line"].strip()
        where = [name for name, lines in added.items() if line in map(str.strip, lines.split("\n"))]
        if line and where and 1 <= number <= len(rules):
            notes.append(f"{rules[number - 1]}: {where[0]}: {line[:120]} ({breach['why']})")
    return tuple(notes)


def reviewer(ask: Ask, rules: Sequence[str]) -> Callable[[Path, Path], Awaitable[tuple[str, ...]]]:
    """For `run_plan`."""
    return lambda before, after: read_rules(ask, rules, before, after)
