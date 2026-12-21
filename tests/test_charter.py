import subprocess
from pathlib import Path
from typing import Any

import pytest

from facilitator.policy.charter import Charter, load
from facilitator.testing.needs import image_exists
from facilitator.verify.rules import read_rules
from facilitator.workspace.sandbox import Sandbox
from facilitator.workspace.snapshots import replace_contents

CHARTER = """
judged = ["Errors are never hidden"]

[[blocked]]
name = "payments"
paths = ["shop/parts/pay", ".env", ".env.*"]
text = ['(?i)live_money']

[[owner]]
name = "prices"
paths = ["shop/prices.py"]

[[owner]]
name = "structure"
new_folders_in = [".", "shop/parts"]

[[separate]]
name = "Parts never import each other"
folder = "shop/parts"
package = "shop.parts"

[[forbidden]]
name = "No bare except"
text = '^\\s*except\\s*:'
"""
FILES = {
    "shop/prices.py": "TAX = 1\n",
    "shop/parts/pay/api.py": "def pay(): ...\n",
    "shop/parts/cart/api.py": "from shop.parts.pay import api\n",
    "shop/parts/mail/api.py": "import json\n",
}


@pytest.fixture
def charter(tmp_path: Path) -> Charter:
    path = tmp_path / "charter.toml"
    path.write_text(CHARTER)
    return load(path)


@pytest.fixture
def before(tmp_path: Path) -> Path:
    root = tmp_path / "before"
    for name, text in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def changed(before: Path, name: str, text: str | None) -> Path:
    after = before.parent / "after"
    replace_contents(before, after)
    if text is None:
        (after / name).unlink()
    else:
        (after / name).parent.mkdir(parents=True, exist_ok=True)
        (after / name).write_text(text)
    return after


def test_old_breaches_are_not_blamed_on_the_agent(charter: Charter, before: Path) -> None:
    found = charter.inspect(before, changed(before, "shop/parts/cart/new.py", "X = 1\n"))
    assert not (found.blocked or found.owner or found.broken)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("shop/parts/pay/api.py", "def pay(): return 1\n"),
        ("shop/parts/pay/api.py", None),
        ("shop/parts/pay/deep/new.py", "X = 1\n"),
        (".env", "A=1\n"),
        (".env.live", "A=1\n"),
        ("shop/parts/mail/api.py", "import json\nLIVE_MONEY = True\n"),
        ("compose.yml", "LIVE_MONEY: yes\n"),
    ],
)
def test_blocked_and_no_step_can_allow_it(
    charter: Charter, before: Path, name: str, text: str | None
) -> None:
    after = changed(before, name, text)
    assert len(charter.inspect(before, after, approved=["payments"]).blocked) == 1


def test_a_link_in_place_of_a_blocked_folder_is_seen(charter: Charter, before: Path) -> None:
    after = changed(before, "shop/parts/pay/api.py", None)
    (after / "shop/parts/pay").rmdir()
    (after / "shop/parts/pay").symlink_to("../mail")
    assert charter.inspect(before, after).blocked


@pytest.mark.parametrize(
    ("name", "area"),
    [("shop/prices.py", "prices"), ("tools/x.py", "structure"), ("shop/parts/x/y.py", "structure")],
)
def test_the_owner_decides_unless_the_step_was_approved(
    charter: Charter, before: Path, name: str, area: str
) -> None:
    after = changed(before, name, "X = 1\n")
    assert len(charter.inspect(before, after).owner) == 1
    assert not charter.inspect(before, after, approved=[area]).owner


@pytest.mark.parametrize(
    "line",
    [
        "import shop.parts.cart",
        "from shop.parts.cart.api import x",
        "from shop.parts import cart",
        "from ..cart import api",
        "from .. import cart",
        "def f():\n    from shop.parts.cart import api",
        "import importlib\nimportlib.import_module('shop.parts.cart.api')",
    ],
)
def test_every_way_to_import_a_neighbour_is_found(
    charter: Charter, before: Path, line: str
) -> None:
    after = changed(before, "shop/parts/mail/api.py", line + "\n")
    assert charter.inspect(before, after).broken == (
        "Parts never import each other: shop/parts/mail/api.py imports shop.parts.cart",
    )


@pytest.mark.parametrize(
    "line", ["from . import other", "from shop import prices", "from shop.parts.mail import api"]
)
def test_other_imports_are_fine(charter: Charter, before: Path, line: str) -> None:
    after = changed(before, "shop/parts/mail/api.py", line + "\n")
    assert not charter.inspect(before, after).broken


def test_forbidden_text_and_unreadable_code(charter: Charter, before: Path) -> None:
    after = changed(before, "shop/parts/mail/api.py", "try:\n    x()\nexcept:\n    pass\n")
    assert charter.inspect(before, after).broken == (
        "No bare except: shop/parts/mail/api.py: except:",
    )
    after = changed(before, "shop/parts/mail/api.py", "def (\n")
    assert "cannot be read" in charter.inspect(before, after).broken[0]


def test_a_misspelt_or_empty_rule_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "charter.toml"
    for text in (
        "[[blokked]]\nname='x'",
        "[[blocked]]\nname='x'",
        "[[blocked]]\nname='x'\ntext=['(']",
    ):
        path.write_text(text)
        with pytest.raises(ValueError):
            load(path)


@pytest.mark.skipif(not image_exists(), reason="needs the sandbox image")
def test_blocked_files_cannot_be_written_in_the_container(charter: Charter, before: Path) -> None:
    locked = charter.locked(before)
    assert locked == ("shop/parts/pay",)
    script = (
        "echo x > shop/parts/pay/api.py; rm -rf shop/parts/pay; mv shop/parts/pay away;"
        "echo x > shop/prices.py; cat shop/parts/pay/api.py"
    )
    args = Sandbox(before, locked=locked).run_args(
        "facilitator-charter-test", ["sh", "-c", script], {}
    )
    done = subprocess.run(args, capture_output=True, text=True, timeout=60)
    assert done.stdout == FILES["shop/parts/pay/api.py"], done.stderr
    assert (before / "shop/parts/pay/api.py").read_text() == FILES["shop/parts/pay/api.py"]
    assert (before / "shop/prices.py").read_text() == "x\n"


async def test_a_note_must_quote_the_change(before: Path) -> None:
    after = changed(before, "shop/parts/mail/api.py", "import json\nhide()\n")

    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        assert "hide()" in prompt
        assert "import json" not in prompt  # Only what was added.
        lines = [(1, "hide()"), (1, "made up"), (9, "hide()")]
        return {"breaches": [{"rule": r, "line": text, "why": "It hides."} for r, text in lines]}

    notes = await read_rules(ask, ["Errors are never hidden"], before, after)
    assert notes == ("Errors are never hidden: shop/parts/mail/api.py: hide() (It hides.)",)
