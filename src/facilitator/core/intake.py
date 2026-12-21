"""Turns a project's vision documents into obligations that the owner signs.

A model reads the documents one section at a time and proposes items. Plain code drops any item
whose quoted words are not in the section, and lists the sections that gave none, so that neither
an invention nor a gap goes unseen. Nothing counts until the owner signs.

After that the owner reviews only differences. Sections that have not changed are not read again, so
their items stay exactly as they were signed.
"""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from facilitator.verify.reviewer import Ask, NoAnswer

Kind = Literal["standing", "build", "thesis"]
# What `test` holds for each kind, as the owner sees it.
TEST: dict[Kind, str] = {
    "standing": "How to check it",
    "build": "Example",
    "thesis": "Give it up if",
}


class Item(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    kind: Kind
    statement: str
    test: str
    source: str  # The document and its heading.
    quote: str
    section: str  # The digest of the section it came from.
    also: tuple[str, ...] = ()  # Statements that were merged into this one.


class Obligations(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    items: tuple[Item, ...] = ()
    # Digest to source of every section that was read.
    read: dict[str, str] = {}
    # Sections that the model gave no usable answer for. They are read again next time.
    unread: tuple[str, ...] = ()
    # The highest number given out for each kind. The number of a removed item is never used again.
    numbers: dict[Kind, int] = {}
    signature: str = ""

    def digest(self) -> str:
        content = self.model_dump_json(exclude={"signature"})
        return hashlib.sha256(content.encode()).hexdigest()

    @property
    def without_items(self) -> tuple[str, ...]:
        used = {item.section for item in self.items}
        return tuple(source for digest, source in self.read.items() if digest not in used)


class NotSigned(Exception):
    """The obligations were never signed, or were changed afterwards."""


_TEXT = {"type": "string"}
_ITEMS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["standing", "build", "thesis"]},
                    "statement": _TEXT,
                    "quote": _TEXT,
                    "test": _TEXT,
                },
                "required": ["kind", "statement", "quote", "test"],
            },
        }
    },
    "required": ["items"],
}
_GROUPS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "groups": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}}
    },
    "required": ["groups"],
}

_READ = """Below is one section of the vision document of a software project. List what it commits \
the project to. Use three kinds:

- standing: a rule that must be true of the code or the system at all times, such as a limit that \
may never be passed.
- build: a feature or part that must be built. Include it even if the text says it is finished.
- thesis: a belief about the world that code cannot make true and only evidence can settle, such \
as "users will prefer this" or a target for results.

Skip background, praise, history and descriptions of other products. An empty list is a good \
answer for a section that commits to nothing. Do not split one commitment into several items.

For each item give:
- kind
- statement: one plain sentence that can be understood without the document. Keep exact numbers.
- quote: words copied exactly from the section that show it, 5 to 30 words in a row.
- test: for standing, how plain code could check it, or "needs reading" if code cannot. For build, \
one concrete example of the finished feature working, with values: given this, when that, then \
this. For thesis, a measurement, a threshold and a time at which the belief should be given up.

DOCUMENT: {source}

SECTION:
{text}"""

_MERGE = """These statements came from different sections of one document, so some say the same \
thing twice. List the groups of numbers that make the same commitment. Only group statements when \
meeting one always meets the others. If the numbers or conditions in them differ, they are not the \
same. Leave out statements that stand alone.

{listed}"""


def sections(documents: Mapping[str, str]) -> list[tuple[str, str]]:
    """Every heading's own text, with the names of the headings above it."""
    found = []
    for name, text in documents.items():
        path: list[tuple[int, str]] = []
        lines: list[str] = []
        fenced = False

        def close(name: str = name, path: list[tuple[int, str]] = path) -> None:
            body = "\n".join(lines).strip()  # noqa: B023 - called before `lines` is replaced
            if body:
                found.append((" > ".join([name, *(title for _, title in path)]), body))

        for line in text.splitlines():
            if line.lstrip().startswith("```"):
                fenced = not fenced
            heading = None if fenced else re.match(r"(#{1,6})\s+(.+?)\s*#*$", line)
            if heading is None:
                lines.append(line)
                continue
            close()
            lines.clear()
            level = len(heading[1])
            while path and path[-1][0] >= level:
                path.pop()
            path.append((level, heading[2]))
        close()
    return found


def _digest(source: str, text: str) -> str:
    return hashlib.sha256(f"{source}\n{text}".encode()).hexdigest()[:16]


def _plain(text: str) -> str:
    """Only letters and digits, so that a quote matches in spite of markup and line breaks."""
    return "".join(re.findall(r"\w+", text.lower()))


async def draft(
    ask: Ask, documents: Mapping[str, str], signed: Obligations | None = None, seed: int = 0
) -> tuple[Obligations, tuple[str, ...]]:
    """Return the proposal, and the items that were dropped because their quote is not real.

    Items of `signed` are kept as they are while their section is unchanged, or their quote is
    still in it.
    """
    signed = signed or Obligations()
    now = {_digest(source, text): (source, text) for source, text in sections(documents)}
    texts = {digest: _plain(text) for digest, (_, text) in now.items()}
    kept: list[Item] = []
    for item in signed.items:
        home = item.section
        if home not in now:
            quote = _plain(item.quote)
            home = next((digest for digest, text in texts.items() if quote in text), "")
        if home:
            kept.append(item.model_copy(update={"section": home, "source": now[home][0]}))

    fresh: list[Item] = []
    dropped, unread = [], []
    for digest, (source, text) in now.items():
        if digest in signed.read:
            continue
        try:
            reply = await ask(_READ.format(source=source, text=text), _ITEMS, seed)
        except NoAnswer:
            unread.append(digest)
            continue
        for raw in reply["items"]:
            quote = _plain(raw["quote"])
            if len(quote) < 10 or quote not in texts[digest]:
                dropped.append(f"{source}: {raw['statement']}")
            elif not any(quote == _plain(old.quote) for old in [*kept, *fresh]):
                fresh.append(Item(id="", source=source, section=digest, **raw))
    items = await _merge(ask, kept, fresh, seed)
    read = {digest: source for digest, (source, _) in now.items() if digest not in unread}
    missed = tuple(now[digest][0] for digest in unread)
    numbers = {kind: signed.numbers.get(kind, 0) for kind in TEST}
    numbered = _numbered(items, numbers)
    proposal = Obligations(items=numbered, read=read, unread=missed, numbers=numbers)
    return proposal, tuple(dropped)


async def _merge(ask: Ask, kept: list[Item], fresh: list[Item], seed: int) -> list[Item]:
    """Fold repeats into one item. A signed item is never folded into another."""
    result = list(kept)
    for kind in TEST:
        same = [item for item in [*kept, *fresh] if item.kind == kind]
        if not any(item in fresh for item in same):
            continue
        groups = []
        if len(same) > 1:
            listed = "\n".join(f"{i}. {item.statement}" for i, item in enumerate(same))
            try:
                groups = (await ask(_MERGE.format(listed=listed), _GROUPS, seed))["groups"]
            except NoAnswer:
                pass  # The owner sees the repeats instead.
        into: dict[int, int] = {}
        for group in groups:
            numbers = sorted({n for n in group if 0 <= n < len(same) and n not in into})
            into |= {n: numbers[0] for n in numbers[1:]}
        for number, item in enumerate(same):
            if item.id or number in into:
                continue
            also = tuple(same[n].statement for n, first in into.items() if first == number)
            result.append(item.model_copy(update={"also": also}))
    return result


def _numbered(items: Sequence[Item], last: dict[Kind, int]) -> tuple[Item, ...]:
    """Number the new items, and bring `last` up to date."""
    numbered = []
    for item in items:
        if not item.id:
            last[item.kind] += 1
            item = item.model_copy(update={"id": f"{item.kind[0].upper()}{last[item.kind]}"})
        numbered.append(item)
    return tuple(numbered)


def changes(signed: Obligations, proposal: Obligations) -> list[str]:
    """What the owner has to look at."""
    old = {item.id: item for item in signed.items}
    new = {item.id: item for item in proposal.items}
    lines = [f"New {id}: {item.statement}" for id, item in new.items() if id not in old]
    lines += [f"Gone {id}: {item.statement}" for id, item in old.items() if id not in new]
    for id in old.keys() & new.keys():
        for name in ("kind", "statement", "test"):
            before, after = getattr(old[id], name), getattr(new[id], name)
            if before != after:
                lines.append(f"Changed {id}, {name}: {before!r} is now {after!r}")
    return sorted(lines)


def sign(proposal: Obligations) -> Obligations:
    """Only the owner may cause this to run."""
    ids = [item.id for item in proposal.items]
    if len(ids) != len(set(ids)):
        raise ValueError("two items have the same id")
    empty = [item.id for item in proposal.items if not item.statement.strip() or not item.test]
    if empty:
        raise ValueError(f"nothing to check these by: {', '.join(empty)}")
    if proposal.unread:
        raise ValueError(f"these sections were never read: {', '.join(proposal.unread)}")
    return proposal.model_copy(update={"signature": proposal.digest()})


def save(path: Path, obligations: Obligations) -> None:
    """TOML that the owner can edit. A JSON string is also a valid TOML string."""

    def text(value: str) -> str:
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")

    lines = [f"signature = {text(obligations.signature)}"]
    lines += [f"unread = [{', '.join(map(text, obligations.unread))}]", "", "[numbers]"]
    lines += [f"{kind} = {number}" for kind, number in obligations.numbers.items()]
    lines += ["", "[read]"]
    lines += [f"{digest} = {text(source)}" for digest, source in obligations.read.items()]
    for item in obligations.items:
        lines += ["", "[[items]]"]
        for name, value in item.model_dump().items():
            shown = f"[{', '.join(map(text, value))}]" if name == "also" else text(value)
            lines.append(f"{name} = {shown}")
    path.write_text("\n".join(lines) + "\n")


def load(path: Path) -> Obligations:
    return Obligations.model_validate(tomllib.loads(path.read_text()))


def load_signed(path: Path) -> Obligations:
    """For anything that acts on them."""
    obligations = load(path)
    if obligations.signature != obligations.digest():
        raise NotSigned(str(path))
    return obligations


def page(obligations: Obligations) -> str:
    """The draft as the owner reads it."""
    titles: dict[Kind, str] = {
        "standing": "Always true",
        "build": "To build",
        "thesis": "Only evidence can settle",
    }
    lines = ["# Draft obligations", ""]
    for kind, title in titles.items():
        items = [item for item in obligations.items if item.kind == kind]
        lines += [f"## {title} ({len(items)})", ""]
        for item in items:
            lines += [f"**{item.id}. {item.statement}**", "", f"- {TEST[kind]}: {item.test}"]
            lines.append(f'- From {item.source}: "{item.quote}"')
            lines += [f"- Also said as: {other}" for other in item.also]
            lines.append("")
    lines += ["## Sections that gave nothing", ""]
    lines += [f"- {source}" for source in obligations.without_items] or ["None."]
    if obligations.unread:
        lines += ["", "## Sections that could not be read", ""]
        lines += [f"- {source}" for source in obligations.unread]
    return "\n".join(lines) + "\n"
