from pathlib import Path
from typing import Any

import pytest

from facilitator.core.intake import (
    Item,
    NotSigned,
    Obligations,
    changes,
    draft,
    load,
    load_signed,
    page,
    save,
    sections,
    sign,
)  # fmt: skip
from facilitator.verify.reviewer import NoAnswer

VISION = """# Shop

We sell **tea** and "coffee".

## Rules

No order may ever
exceed 100 euros.

```
# not a heading
```

## Parts

A basket that adds up prices.

## Belief

People will come back within a month.
"""


def raw(kind: str, statement: str, quote: str, test: str = "t") -> dict[str, str]:
    return {"kind": kind, "statement": statement, "quote": quote, "test": test}


RULE = raw("standing", "Orders stay under 100 euros", "No order may ever exceed 100 euros")
BASKET = raw("build", 'A basket "adds" prices', "A basket that adds up prices.")
BELIEF = raw("thesis", "People return", "People will come back within a month")


class Model:
    """Answers by the heading that a prompt is about."""

    def __init__(self, groups: list[list[int]] | None = None, **answers: Any) -> None:
        self.answers = {"Rules": [RULE], "Parts": [BASKET], "Belief": [BELIEF], **answers}
        self.groups = groups or []
        self.read: list[str] = []

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        if "groups" in schema["properties"]:
            return {"groups": self.groups}
        heading = prompt.split("DOCUMENT: ")[1].split("\n")[0].split(" > ")[-1]
        self.read.append(heading)
        answer = self.answers.get(heading, [])
        if answer is None:
            raise NoAnswer
        return {"items": answer}


def test_sections_keep_their_place_and_ignore_code() -> None:
    names = [source for source, _ in sections({"v.md": VISION})]
    assert names == [
        "v.md > Shop", "v.md > Shop > Rules", "v.md > Shop > Parts", "v.md > Shop > Belief"
    ]  # fmt: skip
    assert "# not a heading" in sections({"v.md": VISION})[1][1]


async def test_a_draft_has_three_kinds_and_names_empty_sections() -> None:
    proposal, dropped = await draft(Model(), {"v.md": VISION})
    assert [item.id for item in proposal.items] == ["S1", "B1", "T1"]
    assert dropped == ()
    assert proposal.without_items == ("v.md > Shop",)
    assert "Give it up if: t" in page(proposal)


async def test_an_invented_quote_is_dropped_and_reported() -> None:
    lie = raw("standing", "Never sell tea", "Tea must never be sold")
    proposal, dropped = await draft(Model(Rules=[RULE, lie]), {"v.md": VISION})
    assert dropped == ("v.md > Shop > Rules: Never sell tea",)
    assert len(proposal.items) == 3


async def test_repeats_are_merged_and_shown() -> None:
    again = raw("standing", "An order has a limit", "No order may ever")
    proposal, _ = await draft(Model([[0, 1, 7]], Rules=[RULE, again]), {"v.md": VISION})
    rules = [item for item in proposal.items if item.kind == "standing"]
    assert [item.also for item in rules] == [("An order has a limit",)]
    assert "Also said as: An order has a limit" in page(proposal)


async def test_only_signed_and_untouched_obligations_load(tmp_path: Path) -> None:
    path = tmp_path / "obligations.toml"
    proposal, _ = await draft(Model(), {"v.md": VISION})
    save(path, proposal)
    assert load(path) == proposal  # Quotes and line breaks survive.
    with pytest.raises(NotSigned):
        load_signed(path)
    save(path, sign(proposal))
    assert load_signed(path).items == proposal.items
    path.write_text(path.read_text().replace("100 euros", "900 euros"))
    with pytest.raises(NotSigned):
        load_signed(path)


async def test_a_section_that_could_not_be_read_cannot_be_signed() -> None:
    proposal, _ = await draft(Model(Parts=None), {"v.md": VISION})
    assert proposal.unread == ("v.md > Shop > Parts",)
    with pytest.raises(ValueError, match="never read"):
        sign(proposal)
    model = Model()
    again, _ = await draft(model, {"v.md": VISION}, proposal)
    assert model.read == ["Parts"]
    assert not again.unread


def test_an_item_with_no_test_cannot_be_signed() -> None:
    item = Item(id="T1", kind="thesis", statement="x", test="", source="", quote="", section="")
    with pytest.raises(ValueError, match="T1"):
        sign(Obligations(items=(item,)))


async def test_after_signing_only_changed_sections_are_read_again() -> None:
    first, _ = await draft(Model(), {"v.md": VISION})
    edited = first.items[0].model_copy(update={"statement": "The owner's own words"})
    signed = sign(first.model_copy(update={"items": (edited, *first.items[1:])}))

    model = Model()
    same, _ = await draft(model, {"v.md": VISION}, signed)
    assert model.read == []
    assert changes(signed, same) == []

    refund = raw("build", "Refunds", "Money goes back in a day")
    text = VISION.replace("adds up prices.", "adds up prices. Money goes back in a day.")
    text = text.replace("People will come back within a month.", "Nobody knows.")
    model = Model(Parts=[BASKET, refund], Belief=[])
    new, _ = await draft(model, {"v.md": text}, signed)
    assert model.read == ["Parts", "Belief"]
    assert changes(signed, new) == ["Gone T1: People return", "New B2: Refunds"]

    # The number of a removed item is not used again.
    back, _ = await draft(Model(Parts=[BASKET, refund]), {"v.md": VISION}, sign(new))
    assert "New T2: People return" in changes(new, back)
