from __future__ import annotations

from typing import Any

import pytest

from facilitator.verify.calling_card import calling_card
from facilitator.verify.reviewer import write_checks
from facilitator.verify.step import Requirement, Step

BANK = """import math
from dataclasses import dataclass


@dataclass
class Limits:
    daily: int = 5


class Bank(Base):
    def __init__(self, *, limit: int = 3) -> None:
        self.limit = limit

    async def pay(self, name, cents=0): ...
    def __contains__(self, name): ...
    def _audit(self): ...


def open_account(name: str, /) -> Bank: ...
def _hidden(): ...
"""
USES = """from shop.bank import Bank, open_account as start

def test_pay():
    bank = Bank(limit=1)
    bank.pay("ann", cents=5)
    bank.pay("ann", cents=5)
    start("ann")
    open_account("someone else's")
"""


def test_the_card_shows_signatures_imports_and_calls() -> None:
    files = {"src/shop/bank.py": BANK, "tests/test_bank.py": USES, "notes.md": "x"}
    assert calling_card(files).splitlines() == [
        "src/shop/bank.py, imported as: shop.bank",
        "it imports: import math; from dataclasses import dataclass",
        "@dataclass class Limits",
        "    daily: int = 5",
        "class Bank(Base)",
        "    created in the tests as: Bank(limit=1)",
        "    def __init__(self, *, limit: int=3) -> None",
        "    async def pay(self, name, cents=0)",
        "        called in the tests as: bank.pay('ann', cents=5)",
        "    def __contains__(self, name)",
        "def open_account(name: str, /) -> Bank",
        "    called in the tests as: start('ann')",
    ]


def test_calls_come_only_from_tests_that_import_the_module() -> None:
    other = 'from cards import Deck\nDeck().pay("not a bank")\n'
    assert "called in" not in calling_card({"bank.py": BANK, "test_cards.py": other})


@pytest.mark.parametrize(
    "line", ["import shop.bank", "from shop import bank", "from shop.bank import Bank"]
)
def test_every_way_to_import_the_module_counts(line: str) -> None:
    test = f"{line}\nx.pay(1)\n"
    assert "x.pay(1)" in calling_card({"shop/bank.py": BANK, "bank_test.py": test})


def test_at_most_three_calls_are_shown() -> None:
    test = "import bank\n" + "\n".join(f"b.pay({i})" for i in range(9))
    assert calling_card({"bank.py": BANK, "test_bank.py": test}).count("called in") == 3


def test_broken_files_and_empty_projects_give_no_card() -> None:
    assert calling_card({"broken.py": "def (", "empty.py": "", "__init__.py": "def f(): ..."}) == ""


@pytest.mark.parametrize("card", [False, True])
async def test_the_writer_sees_the_card_only_when_asked(card: bool) -> None:
    prompts = []

    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        prompts.append(prompt)
        return {"checks": []}

    step = Step("Pay people.", (Requirement("R1", "It pays."),))
    await write_checks(ask, step, {"bank.py": BANK}, 1, card=card)
    await write_checks(ask, step, {}, 1, card=card)
    assert ("HOW THE CODE IS CALLED" in prompts[0]) is card
    assert "HOW THE CODE IS CALLED" not in prompts[1]
