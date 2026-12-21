from __future__ import annotations

from typing import Any

import pytest

from facilitator.testing.needs import image_exists
from facilitator.verify.evidence import run_lines
from facilitator.verify.reviewer import NoAnswer, Use, predict_then_run, write_checks
from facilitator.verify.step import Requirement, Step

SHOP = "print('noise')\ndef price(name):\n    print('more')\n    return {'tea': 3}[name]\n"
STEP = Step("Sell coffee.", (Requirement("R1", "Coffee costs 4."),))
SETUP = "from shop import price"


@pytest.mark.skipif(not image_exists(), reason="needs the sandbox image")
async def test_each_line_is_run_on_the_real_code() -> None:
    lines = [
        (SETUP, "price('tea')"),
        (SETUP, "price('coffee')"),
        ("", "1 +"),
        ("import os; os._exit(0)", "1"),
        ("while True: pass", "1"),
        ("import sys; sys.exit()", "1"),
    ]
    found = await run_lines({"shop.py": SHOP}, lines, seconds=2)
    assert found[:2] == ["3", "raises KeyError: 'coffee'"]
    assert (found[2] or "").startswith("raises SyntaxError")
    assert found[3:] == [None, None, "raises SystemExit:"]


@pytest.mark.parametrize(
    ("predicted", "real", "right"),
    [
        ("3", "3", True),
        ('{"b": 1, "a": 2}', "{'a': 2, 'b': 1}", True),
        ("raises KeyError", "raises KeyError: 'x'", True),
        ("raises TypeError", "raises KeyError: 'x'", False),
        ("None", "raises KeyError: 'x'", False),
        ("raises KeyError", "3", False),
        ("<Bank>", "<Bank>", True),
        ("4", "3", False),
    ],
)
def test_a_prediction_is_compared_by_value(predicted: str, real: str, right: bool) -> None:
    assert Use("", "x", predicted, real).right is right


@pytest.mark.skipif(not image_exists(), reason="needs the sandbox image")
async def test_the_writer_sees_real_results_and_its_own_mistakes() -> None:
    prompts = []

    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        prompts.append(prompt)
        if "uses" not in schema["properties"]:
            return {"checks": []}
        wanted = [
            ("price('tea')", "3"),
            ("price('milk')", "None"),
            ("__import__('os')._exit(0)", "1"),
        ]
        return {"uses": [{"setup": SETUP, "expression": e, "predicted": p} for e, p in wanted]}

    uses = await predict_then_run(ask, STEP, {"shop.py": SHOP}, 1)
    assert [(use.real, use.right) for use in uses] == [
        ("3", True),
        ("raises KeyError: 'milk'", False),
    ]
    await write_checks(ask, STEP, {"shop.py": SHOP}, 1, uses=uses)
    assert "price('tea')\n# gives: 3  (as you predicted)" in prompts[1]
    assert "# gives: raises KeyError: 'milk'  (you WRONGLY predicted None)" in prompts[1]
    await write_checks(ask, STEP, {"shop.py": SHOP}, 1)
    assert "WHAT THE CODE DOES" not in prompts[2]


async def test_no_answer_means_no_uses() -> None:
    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        raise NoAnswer

    assert await predict_then_run(ask, STEP, {}, 1) == []
