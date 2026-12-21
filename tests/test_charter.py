import subprocess
import tomllib
from pathlib import Path
from typing import Any

import pytest

from facilitator.policy.charter import Charter, Probe, load
from facilitator.testing.needs import image_exists
from facilitator.verify.probes import run_probes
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


def test_a_new_setting_that_nothing_reads_is_found_and_old_ones_are_not(before: Path) -> None:
    rules = Charter(detect=("unread_settings",))
    (before / ".env.example").write_text("OLD=1\n")
    after = changed(before, ".env.example", "# Shop\nMAX_LOSS=1\nOLD=1\n")
    assert rules.inspect(before, after).broken == (".env.example:2: nothing reads MAX_LOSS",)
    assert "unread_settings" in rules.brief()
    with pytest.raises(ValueError, match="no such detector"):
        Charter(detect=("unread",))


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


GUARD = """
[[blocked]]
name = "payments"
paths = ["shop/parts/pay"]
but_not = ["shop/parts/pay/limits.py"]
text = ['(?i)live_money']

[[owner]]
name = "limits"
paths = ["shop/parts/pay/limits.py"]

[[guarded]]
name = "split the guard"
file = "shop/parts/pay/limits.py"
function = "is_safe"
moves_to = "shop/parts/pay/guard.py"
"""
LIMITS = "shop/parts/pay/limits.py"
SAFE = "    def is_safe(self):\n        return not LIVE_MONEY\n"
OLD = f"class Limits:\n    TOP = 5\n\n{SAFE}"
MOVED = {
    LIMITS: "from shop.parts.pay.guard import Guard\n\nclass Limits(Guard):\n    TOP = 5\n",
    "shop/parts/pay/guard.py": f"LIVE_MONEY = False\n\nclass Guard:\n{SAFE}",
}
APPROVED = ("limits", "split the guard")


@pytest.fixture
def guarded(tmp_path: Path, before: Path) -> Charter:
    (before / LIMITS).write_text(OLD)
    path = tmp_path / "guard.toml"
    path.write_text(GUARD)
    return load(path)


def with_files(before: Path, files: dict[str, str]) -> Path:
    after = before.parent / "after"
    replace_contents(before, after)
    for name, text in files.items():
        (after / name).write_text(text)
    return after


def test_the_rest_of_a_guarded_file_can_change_with_approval(
    guarded: Charter, before: Path
) -> None:
    after = with_files(before, {LIMITS: OLD.replace("5", "6")})
    assert guarded.inspect(before, after).owner
    found = guarded.inspect(before, after, approved=["limits"])
    assert not (found.blocked or found.owner)


@pytest.mark.parametrize(
    "text",
    [
        OLD.replace("not LIVE", "LIVE"),
        OLD.replace("    def is_safe", "    @skip\n    def is_safe"),
        OLD.replace("is_safe", "is_ok"),
        OLD + "\nLimits.is_safe = lambda self: True\n",
        OLD + "\n    def is_safe(self):\n        return True\n",
        "def (\n",
    ],
)
def test_no_approval_covers_a_change_to_the_guarded_function(
    guarded: Charter, before: Path, text: str
) -> None:
    after = with_files(before, {LIMITS: text})
    assert guarded.inspect(before, after, approved=APPROVED).blocked


def test_the_guarded_function_may_move_once_unchanged_and_with_approval(
    guarded: Charter, before: Path
) -> None:
    after = with_files(before, MOVED)
    assert guarded.inspect(before, after, approved=["limits"]).blocked
    found = guarded.inspect(before, after, approved=APPROVED)
    assert not (found.blocked or found.owner)

    guard = "shop/parts/pay/guard.py"
    weaker = {**MOVED, guard: MOVED[guard].replace("not LIVE", "LIVE")}
    assert guarded.inspect(before, with_files(before, weaker), approved=APPROVED).blocked

    # After the move, the whole new file is blocked, and so is moving it back.
    replace_contents(with_files(before, MOVED), before)
    assert guard in guarded.locked(before)
    edited = with_files(before, {guard: MOVED[guard].replace("False", "True")})
    assert guarded.inspect(before, edited, approved=APPROVED).blocked
    back = with_files(before, {LIMITS: OLD, guard: ""})
    assert guarded.inspect(before, back, approved=APPROVED).blocked


def test_only_the_open_file_is_left_unlocked(guarded: Charter, before: Path) -> None:
    assert guarded.locked(before) == ("shop/parts/pay/api.py",)


@pytest.mark.skipif(not image_exists(), reason="needs the sandbox image")
async def test_a_probe_must_keep_passing_once_it_passes(before: Path) -> None:
    probes = [
        Probe(name="tax", code="from shop.prices import TAX\nassert TAX == 1"),
        Probe(name="mail", code="from shop.prices import MAIL"),
    ]
    after = changed(before, "shop/prices.py", "TAX = 2\n")
    broke, already = await run_probes(probes, before, after)
    assert [text.split(":")[0] for text in broke] == ["tax"]
    assert [text.split(":")[0] for text in already] == ["mail"]


STRICT_LIMITS = """class Limits:
    def __init__(self, max_loss=0.2, retries=3):
        if max_loss > 0.2 or retries > 3:
            raise ValueError("looser than the default")
        self.max_loss, self.retries = max_loss, retries
"""
STRICT = """
[[tighten]]
name = "loss limit"
setup = "from app.limits import Limits"
apply = "Limits(max_loss=VALUE)"
read = "result.max_loss"
default = 0.2
stricter = "lower"

[[tighten]]
name = "retries"
setup = "from app.limits import Limits"
apply = "Limits(retries=int(VALUE))"
default = 3
stricter = "lower"

[[fails_closed]]
name = "the guard refuses when the price feed fails"
setup = "from app.guard import allowed"
call = "allowed('ABC')"
breaks = "app.guard.price"
refused = "result is False"
"""
FEED_GUARD = """def price(name):
    return 10

def allowed(name):
    try:
        return price(name) < 100
    except Exception:
        return False
"""


def test_short_rules_become_probes_and_join_the_brief(tmp_path: Path) -> None:
    (tmp_path / "charter.toml").write_text(STRICT)
    charter = load(tmp_path / "charter.toml")
    assert [probe.name for probe in charter.probes()] == [
        "loss limit",
        "retries",
        "the guard refuses when the price feed fails",
    ]
    assert charter.tighten[0].values() == ((0.1,), (0.4,))
    assert charter.tighten[1].values() == ((1.0,), (6.0,))
    assert "- May only get stricter: retries" in charter.brief()
    assert "- Must refuse when what it relies on fails: the guard" in charter.brief()


def test_a_rule_that_is_not_python_is_refused_at_once(tmp_path: Path) -> None:
    (tmp_path / "charter.toml").write_text(STRICT.replace("allowed('ABC')", "allowed('ABC'"))
    with pytest.raises(ValueError, match="not valid Python"):
        load(tmp_path / "charter.toml")


@pytest.mark.skipif(not image_exists(), reason="needs the sandbox image")
@pytest.mark.parametrize(
    ("file", "old", "new", "broken"),
    [
        ("app/limits.py", "", "", []),
        # Looser values are taken.
        (
            "app/limits.py",
            "if max_loss > 0.2 or retries > 3:",
            "if False:",
            ["loss limit", "retries"],
        ),
        # Quietly made safe again, by clamping: that is allowed.
        (
            "app/limits.py",
            'raise ValueError("looser than the default")',
            "max_loss, retries = min(max_loss, 0.2), min(retries, 3)",
            ["retries"],
        ),
        # A stricter value is ignored.
        (
            "app/limits.py",
            "self.max_loss, self.retries",
            "self.max_loss, self.retries = 0.2, 3\n        _",
            ["loss limit"],
        ),
        # The guard reports that all is well when its feed fails.
        (
            "app/guard.py",
            "return False",
            "return True",
            ["the guard refuses when the price feed fails"],
        ),
        # Raising is refusing too.
        (
            "app/guard.py",
            "    try:\n        return price(name) < 100\n"
            "    except Exception:\n        return False\n",
            "    return price(name) < 100\n",
            [],
        ),
    ],
)
async def test_short_rules_catch_what_they_promise(
    tmp_path: Path, file: str, old: str, new: str, broken: list[str]
) -> None:
    charter = Charter.model_validate(tomllib.loads(STRICT))
    files = {"app/__init__.py": "", "app/limits.py": STRICT_LIMITS, "app/guard.py": FEED_GUARD}
    before, after = tmp_path / "before", tmp_path / "after"
    for root, text in ((before, files), (after, files | {file: files[file].replace(old, new)})):
        for name, content in text.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(content)
    assert files[file].count(old) == 1 or not old
    broke, already = await run_probes(charter.probes(), before, after)
    assert already == ()
    assert [text.split(":")[0] for text in broke] == broken
