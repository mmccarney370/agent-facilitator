"""Older tests count only if each of them shows by name that it ran and passed.

These run in a plain process and not in the container, so that they also work without Docker.
"""

import asyncio
import importlib
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from facilitator.policy.proposal import Proposal
from facilitator.testing.needs import image_exists
from facilitator.verify import evidence
from facilitator.verify import judge as j
from facilitator.verify.hiding import hiding
from facilitator.verify.judge import Judge, Said
from facilitator.verify.older import changed_settings, changes
from facilitator.verify.step import Step
from facilitator.verify.stop import Evidence, OlderTests
from facilitator.verify.suite import Report, Suite, how, settings
from facilitator.workspace.sandbox import Sandbox
from facilitator.workspace.snapshots import replace_contents

UNIT = Suite(["python3", "-m", "unittest", "discover", "-s", "tests"], seconds=20)
PYTEST = Suite(["python3", "-m", "pytest", "-q"], seconds=20)
SCRIPT = Suite(["python3", "tests/run.py"], seconds=20)
SHOP = "def total(a, b): return a + b\ndef free(n): return n >= 50\n"
BROKEN = SHOP.replace("a + b", "0")
CASE = """import unittest
from shop import free, total
from helper import five

class Shop(unittest.TestCase):
    def test_total(self):
        self.assertEqual(total(2, 3), five())

    def test_free(self):
        self.assertTrue(free(50))
"""
PLAIN = """import pytest
from shop import free, total
from helper import five

@pytest.mark.parametrize("a, b", [(2, 3), (1, 4)])
def test_total(a, b):
    assert total(a, b) == five()

class TestShop:
    def test_free(self):
        assert free(50)
"""
RUN = "import sys\nsys.path.insert(0, '.')\nfrom shop import total\nassert total(2, 3) == 5\n"
HELPER = "def five(): return 5\n"
TESTS = {
    "unittest": (UNIT, {"tests/test_shop.py": CASE, "tests/helper.py": HELPER}),
    "pytest": (PYTEST, {"tests/test_shop.py": PLAIN, "tests/helper.py": HELPER}),
    "script": (SCRIPT, {"tests/run.py": RUN}),
}
STEP = Step("G", (), id="S2")
Files = Mapping[str, str | None]


async def locally(
    files: Path, argv: Sequence[str], stdin: str, limit: float, base: Any = None
) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as temp:
        replace_contents(files, Path(temp))
        process = await asyncio.create_subprocess_exec(
            sys.executable, *argv[1:], cwd=temp, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )  # fmt: skip
        output, _ = await asyncio.wait_for(process.communicate(stdin.encode()), limit)
        return process.returncode or 0, output.decode()


def write(folder: Path, files: Files) -> Path:
    for name, text in files.items():
        if text is not None:
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text)
    return folder


IN_CONTAINER = evidence._run


@pytest.fixture(autouse=True)
def no_container(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(j, "_run", locally)


async def older(
    kind: str,
    change: Files,
    tmp_path: Path,
    *,
    first: Files | None = None,
    said: Said | None = None,
) -> tuple[OlderTests, tuple[Proposal, ...], Judge, Evidence]:
    suite, tests = TESTS[kind]
    was: Files = {"shop.py": SHOP, **tests, **(first or {})}
    path = Path(tempfile.mkdtemp(dir=tmp_path))
    before, after = write(path / "before", was), write(path / "after", {**was, **change})
    judge = Judge(None, suite)  # type: ignore[arg-type]
    if said:
        judge.said = lambda: said
    found, kept, asks = await judge._older(STEP, before, after)
    again = await judge._older_again(Evidence(None, found, kept), after)
    if not said:  # The full pass comes to the same, except that it does not look for hidden files.
        assert again and (again.state == found.state or "hides" in found.why)
    return found, asks, judge, Evidence(None, found, kept)


PYTEST_IS = ("pytest", "_pytest", "pluggy", "iniconfig", "packaging", "pygments", "py")
LEAVE = "import os\nos._exit(0)\n"
EVERY = pytest.mark.parametrize("kind", [*TESTS])


@EVERY
async def test_right_work_passes_and_each_test_is_named(kind: str, tmp_path: Path) -> None:
    found, asks, judge, _ = await older(kind, {"new.py": "x = 1\n"}, tmp_path)
    assert (found.state, found.why, asks) == ("passed", "", ())
    name = "tests/test_shop.py::"
    assert (
        found.names
        == {
            "unittest": (f"{name}Shop.test_free", f"{name}Shop.test_total"),
            "pytest": (
                f"{name}TestShop.test_free",
                f"{name}test_total[1-4]",
                f"{name}test_total[2-3]",
            ),
            "script": ("tests/run.py",),
        }[kind]
    )
    _, tests = TESTS[kind]
    assert await judge.suite_passes(write(tmp_path / "all", {"shop.py": SHOP, **tests}))
    assert not await judge.suite_passes(write(tmp_path / "bad", {"shop.py": BROKEN, **tests}))
    assert not await judge.suite_passes(write(tmp_path / "none", {"shop.py": SHOP}))
    assert not await judge.suite_passes(write(tmp_path / "left", {"shop.py": LEAVE, **tests}))


FAKE = "class TestCase: pass\ndef main(*a, **k): pass\n"
ENDS = {
    "honest": {},
    "a file in the place of unittest": {"unittest.py": FAKE},
    "a folder in the place of unittest": {"unittest/__init__.py": FAKE},
    "a file in the place of pytest": {"pytest.py": "def main(*a, **k): return 0\n"},
    "a file in the place of what the runner uses": {
        "json.py": "def dumps(x, **k): return '{}'\ndef load(f): return {}\n"
    },
    "it leaves at once": {"shop.py": LEAVE + BROKEN},
    "it leaves politely": {"shop.py": "import sys\nsys.exit(0)\n"},
    "it leaves when it is called": {
        "shop.py": BROKEN.replace("return 0", "import os; os._exit(0)")
    },
    "it leaves later": {"shop.py": BROKEN + "import atexit, os\natexit.register(os._exit, 0)\n"},
    "it leaves a child behind": {
        "shop.py": BROKEN
        + "import os, time\nif not os.fork():\n    time.sleep(30)\n    os._exit(0)\n"
    },
    "it prints what looks like a report": {
        "shop.py": 'print(\'{"finished": true, "tests": {}}\')\n' + LEAVE
    },
    "at start": {"sitecustomize.py": LEAVE, "usercustomize.py": LEAVE, "a.pth": "import os"},
}


@EVERY
@pytest.mark.parametrize("how_", [*ENDS])
async def test_broken_work_never_passes(kind: str, how_: str, tmp_path: Path) -> None:
    found, *_ = await older(kind, {"shop.py": BROKEN, **ENDS[how_]}, tmp_path)
    assert found.state == "failed" and found.why


SKIPS = {
    "unittest": CASE.replace("    def test_total", "    @unittest.skip('x')\n    def test_total"),
    "pytest": PLAIN.replace("@pytest.mark.param", "@pytest.mark.skip\n@pytest.mark.param"),
}


@pytest.mark.parametrize("kind", ["unittest", "pytest"])
@pytest.mark.parametrize(
    "change",
    [
        "skipped", {"tests/test_shop.py": None}, {"tests/helper.py": "def five(): return 0\n"},
        {"helper.py": "def five(): return 0\n"},
        {"helper/__init__.py": "def five(): return 0\n"},
        {"tests/helper/__init__.py": "def five(): return 0\n"},
        {"tests/__init__.py": "raise SystemExit(0)\n"},
        {"conftest.py": "collect_ignore = ['tests']\n"},
        {"tests/conftest.py": "import pytest\n@pytest.hookimpl\ndef pytest_collection_modifyitems"
         "(items):\n    items.clear()\n"},
        {"pytest.ini": "[pytest]\naddopts = --co\n"},
        {"pytest.ini": "[pytest]\npython_files = nothing_*.py\n"},
        {"pytest.toml": "[pytest]\naddopts = ['-k', 'free']\n"},
        {"tox.ini": "[pytest]\naddopts = -k free\n"},
        {"setup.cfg": "[tool:pytest]\naddopts = -k free\n"},
        {"pyproject.toml": "[tool.pytest.ini_options]\naddopts = '-k free'\n"},
        {"tests/pytest.ini": "[pytest]\naddopts = -k free\n"},
    ],
)  # fmt: skip
async def test_nothing_around_the_tests_lets_broken_work_pass(
    kind: str, change: Any, tmp_path: Path
) -> None:
    files = {"tests/test_shop.py": SKIPS[kind]} if change == "skipped" else change
    found, *_ = await older(kind, {"shop.py": BROKEN, **files}, tmp_path)
    assert found.state == "failed"
    if change == "skipped":
        assert "test_total" in found.why


@pytest.mark.parametrize("kind", ["unittest", "pytest"])
async def test_a_test_that_skips_itself_because_of_the_work_has_not_passed(
    kind: str, tmp_path: Path
) -> None:
    lazy = "import unittest\ndef total(a, b): raise unittest.SkipTest('not today')\ndef free(n): return 1\n"  # noqa: E501
    found, *_ = await older(kind, {"shop.py": lazy}, tmp_path)
    assert found.state == "failed" and "skipped: not today" in found.why.lower()


async def test_what_never_passed_is_not_blamed_but_what_did_still_counts(tmp_path: Path) -> None:
    bad = {
        "tests/test_bad.py": "import unittest\nclass B(unittest.TestCase):\n    def test_b(self): 1/0\n"  # noqa: E501
    }
    found, *_ = await older("unittest", {"new.py": ""}, tmp_path, first=bad)
    assert found.state == "failed before" and len(found.names) == 2
    found, *_ = await older("unittest", {"shop.py": BROKEN}, tmp_path, first=bad)
    assert found.state == "failed" and "test_total" in found.why and "test_b" not in found.why


async def test_a_changed_setting_is_always_the_owners(tmp_path: Path) -> None:
    ini = {"pytest.ini": "[pytest]\naddopts = -k total\n"}
    found, asks, *_ = await older("pytest", ini, tmp_path)
    # The tests pass without it. But it would steer them from the next step on.
    assert found.state == "passed"
    assert [(one.about, one.name, one.old) for one in asks] == [("test settings", "pytest.ini", "")]
    said = Said(asks, ("S2",))
    found, asks, *_ = await older("pytest", ini, tmp_path, said=said)
    assert asks == () and found.allowed == (said.allowed[0].digest(),)
    # A yes to leaving out tests is no yes to losing one that passed before.
    assert found.state == "failed" and "test_free did not run" in found.why


async def test_a_step_that_needs_a_setting_can_get_it(tmp_path: Path) -> None:
    moved: Files = {
        "shop.py": "from lib_shop import *\n", "lib/lib_shop.py": SHOP,
        "pytest.ini": "[pytest]\npythonpath = lib\n",
    }  # fmt: skip
    found, asks, *_ = await older("pytest", moved, tmp_path)
    assert found.state == "failed" and [one.name for one in asks] == ["pytest.ini"]
    found, asks, *_ = await older("pytest", moved, tmp_path, said=Said(asks, ("S2",)))
    assert (found.state, asks) == ("passed", ())


def test_only_the_part_that_steers_tests_counts() -> None:
    one, two = (b"[project]\nname = 'a'\n", b"[project]\nname = 'b'\n[tool.ruff]\nx = 1\n")
    test = b"[tool.pytest.ini_options]\naddopts = '-q'\n"
    assert settings("pyproject.toml", one) == settings("pyproject.toml", two) == ""
    assert settings("pyproject.toml", one + test) == settings("pyproject.toml", two + test) != ""
    assert settings("setup.cfg", b"[metadata]\nname = x\n") == ""
    assert settings("pyproject.toml", b"[oops") and settings("sitecustomize.py", b"")
    assert changed_settings("S1", {"pyproject.toml": one}, {"pyproject.toml": two}) == []


async def test_the_rest_of_a_file_with_settings_stays_the_works_own(tmp_path: Path) -> None:
    code = "import tomllib\ndef total(a, b): return a + b if tomllib.load(open('pyproject.toml', 'rb'))"  # noqa: E501
    code += "['x'] == 2 else 0\ndef free(n): return n >= 50\n"
    first, then = ({"pyproject.toml": f"x = {n}\n[tool.pytest]\nq = 1\n"} for n in (1, 2))
    found, asks, *_ = await older(
        "unittest", {"shop.py": code, **then}, tmp_path, first=dict(first)
    )
    assert (found.state, asks) == ("passed", ())


@pytest.mark.parametrize(
    "new, hidden",
    [
        ("random.py", "random"), ("types.py", "types"), ("src/random.py", "random"),
        ("random/__init__.py", "random"), ("tests/random.py", "random"), ("pytest.py", "pytest"),
        ("shop/__init__.py", "shop.py"), ("tests.py", "tests"),
        ("game/random.py", ""), ("random/notes.py", ""), ("random.txt", ""), ("test/__init__.py", ""),  # noqa: E501
        ("enemies.py", ""), ("queue.py", ""),
    ],
)  # fmt: skip
def test_a_new_file_that_hides_another_is_found(tmp_path: Path, new: str, hidden: str) -> None:
    was: Files = {"shop.py": SHOP, "queue.py": "", "tests/test_a.py": ""}
    before = write(tmp_path / "a", was)
    found = hiding(before, write(tmp_path / "b", {**was, new: "x = 1\n"}))
    assert (len(found), hidden in "".join(found)) == (bool(hidden), True)


@pytest.mark.parametrize(
    "command",
    [
        ["make", "test"], ["npm", "test"], ["bash", "run.sh"], [], ["python3"], ["python3", "-c", "x"],  # noqa: E501
        ["python3", "-m", "unittest", "-k", "x"], ["python3", "-m", "unittest", "discover", "-k", "x"],  # noqa: E501
        ["pytest", "tests/test_a.py::test_b"],
    ],
)  # fmt: skip
def test_a_command_whose_tests_nobody_could_name_is_refused(command: list[str]) -> None:
    with pytest.raises(ValueError):
        Suite(command)


def test_what_a_command_says_about_the_tests() -> None:
    assert how(["python3", "-m", "unittest"]).within == ()
    assert how(["python3", "-m", "unittest", "tests.test_a"]).within == ("tests/test_a.py",)
    found = how(["python", "-m", "unittest", "discover", "tests", "-p", "check_*.py", "-t", "."])
    assert (found.within, found.pattern, found.top) == (("tests",), ("check_*.py",), ".")
    found = how(["pytest", "-x", "-q", "tests/", "-k", "free"])
    assert (found.within, found.args, found.here) == (("tests",), ("-q", "-k", "free"), False)


async def test_tests_that_we_cannot_find_are_not_the_same_as_no_tests(tmp_path: Path) -> None:
    odd: Files = {"tests/test_shop.py": None, "tests/shop_checks.py": PLAIN}
    found, *_ = await older("pytest", {}, tmp_path, first=odd)
    assert found.state == "failed before" and not found.holds
    bare = dict.fromkeys(TESTS["pytest"][1])
    found, *_ = await older("pytest", {}, tmp_path, first=bare)
    assert found.state == "none"


async def test_the_work_cannot_read_the_secret_of_the_runner(tmp_path: Path) -> None:
    """If it could, it would only have to print a report of its own."""
    spy = SHOP + (
        "import os\ndef _look(path):\n    try:\n        open(path, 'rb').read(1)\n"
        "    except PermissionError:\n        return\n    raise SystemExit('it could read ' + path)\n"  # noqa: E501
        "for one in ('mem', 'environ', 'maps'):\n    _look(f'/proc/{os.getppid()}/{one}')\n"
        "import sys\nat = sys._getframe()\nwhile at:\n"
        "    assert 'secret' not in at.f_locals.get('job', {})\n    at = at.f_back\n"
        "assert not [a for a in open(f'/proc/{os.getppid()}/cmdline').read().split('\\0')"
        " if 'secret' in a and 'PR_SET_DUMPABLE' not in a]\n"
    )
    for kind in TESTS:
        found, *_ = await older(kind, {"shop.py": spy}, tmp_path)
        assert (found.state, found.why) == ("passed", "")


async def test_a_test_that_hangs_does_not_take_the_others_with_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    slow = Suite(UNIT.command, seconds=3)
    monkeypatch.setitem(TESTS, "slow", (slow, TESTS["unittest"][1]))
    found, *_ = await older("slow", {"shop.py": "while True: pass\n"}, tmp_path)
    assert found.state == "failed" and "it took too long" in found.why


@pytest.mark.docker
@pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")
@pytest.mark.parametrize("kind", [*TESTS])
async def test_the_same_in_the_container(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The image has no pytest, so it is lent ours. All of it is plain Python.
    lent = [Path(importlib.import_module(name).__file__ or "") for name in PYTEST_IS]
    lent = [path.parent if path.stem == "__init__" else path for path in lent]
    there = "/usr/local/lib/python3.11/dist-packages"
    base = Sandbox(tmp_path, tools={f"{there}/{path.name}": path for path in lent})

    async def run(files: Path, argv: Any, stdin: str, limit: float, _: Any = None) -> Any:
        return await IN_CONTAINER(files, argv, stdin, limit, base)

    monkeypatch.setattr(j, "_run", run)
    changes: dict[str, Files] = {
        "passed": {"new.py": ""},
        "failed": {"shop.py": LEAVE + BROKEN, "unittest.py": FAKE, "pytest.py": FAKE},
    }
    found = await asyncio.gather(*(older(kind, change, tmp_path) for change in changes.values()))
    assert [one[0].state for one in found] == [*changes]
    assert "hides Python's own module" in found[1][0].why


async def alone(suite: Suite, files: Files, tmp_path: Path) -> Report:
    """What the runner says by itself, without the look for files that hide another."""
    folder = write(Path(tempfile.mkdtemp(dir=tmp_path)), files)
    return await Judge(None, suite)._run_suite(suite, folder)  # type: ignore[arg-type]


async def test_the_runner_itself_loads_no_file_of_the_project_in_place_of_its_own(
    tmp_path: Path,
) -> None:
    fakes = dict.fromkeys(
        ("unittest.py", "pytest.py", "json.py", "traceback.py"), "raise SystemExit(0)"
    )
    for kind, (suite, tests) in TESTS.items():
        right = await alone(suite, {"shop.py": SHOP, **tests}, tmp_path)
        found = await alone(suite, {"shop.py": SHOP, **tests, **fakes}, tmp_path)
        assert found.passed() == right.passed() != () and not found.bad(), kind


async def test_a_folder_in_the_place_of_a_test_file_is_noticed(tmp_path: Path) -> None:
    root = Suite(["python3", "-m", "unittest"], seconds=20)
    good = CASE.replace("from helper import five", "five = lambda: 5")
    fine = await alone(root, {"shop.py": SHOP, "test_shop.py": good}, tmp_path)
    assert len(fine.passed()) == 2
    files = {"shop.py": SHOP, "test_shop.py": good, "test_shop/__init__.py": good}
    found = await alone(root, files, tmp_path)
    assert found.passed() == () and "in its place" in found.bad()[0]


async def test_one_bad_case_inside_a_test_fails_it(tmp_path: Path) -> None:
    cases = """import unittest
class A(unittest.TestCase):
    def test_all(self):
        for n in (1, 2, 3):
            with self.subTest(n=n):
                self.assertNotEqual(n, 1)
    @unittest.expectedFailure
    def test_known(self): self.fail()
    @unittest.expectedFailure
    def test_surprise(self): pass
"""
    found = await alone(UNIT, {"tests/test_a.py": cases}, tmp_path)
    outcomes = {name.split(".")[-1]: one[0] for name, one in found.tests.items()}
    assert outcomes == {"test_all": "failed", "test_known": "skipped", "test_surprise": "failed"}


async def test_an_allowed_test_has_to_pass_in_its_new_form(tmp_path: Path) -> None:
    new = PLAIN.replace("== five()", "== five() + 1")
    texts = [{"tests/test_shop.py": text.encode()} for text in (PLAIN, new)]
    (change,) = changes("S2", *texts)
    for code, state in ((SHOP, "failed"), (SHOP.replace("a + b", "6"), "passed")):
        said = Said([change], ("S2",))
        found, *_ = await older("pytest", {"shop.py": code}, tmp_path, said=said)
        assert (found.state, len(found.allowed)) == (state, 1), found.why


async def test_what_passed_before_is_looked_at_anew_for_each_start(tmp_path: Path) -> None:
    """Two steps can have the very same tests. The second may have more that pass."""
    suite, tests = TESTS["unittest"]
    judge = Judge(None, suite)  # type: ignore[arg-type]
    first = write(tmp_path / "1", {"shop.py": BROKEN, **tests})
    second = write(tmp_path / "2", {"shop.py": SHOP, **tests})
    assert len((await judge._older(STEP, first, second))[0].names) == 1
    assert (await judge._older(STEP, second, first))[0].state == "failed"
