"""A model's score counts only for what it was sent and how it was judged. Both have to be the same
each time the tool starts, and has to change with whatever matters."""

import ast
import hashlib
import importlib
import json
import os
import pkgutil
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import facilitator
from facilitator.core import fingerprint
from facilitator.verify import reviewer

SRC = Path(facilitator.__file__).parent.parent
PRINT = "from facilitator.core.fingerprint import checking, prompts; print(prompts(), checking())"


def start(code: str, src: Path = SRC, seed: int = 0, **env: str) -> str:
    """Runs it in a new Python. Inside one process, a memory address stays the same."""
    settings = os.environ | {"PYTHONPATH": str(src), "PYTHONHASHSEED": str(seed)} | env
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=settings
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def test_both_are_the_same_each_time_python_starts() -> None:
    assert len({start(PRINT, seed=seed) for seed in (0, 1, 2)}) == 1


# The verifier is frozen until its sealed score is published. If this fails, take the change back.
# Do not write a new value here before the score is out.
FROZEN = "d90855423a3c 1fa4b1409402"
SETUP = SRC.parent / "experiments/2026-12-22-sealed-set/setup.json"
COVERED = "58210d3479ea22edef3893a7557ca882cd0d467b831b507be718ec1bacc9d5b4"
SETUP_PRINT = "e12f5ab5066b0ce16e8d7dac949fa6a2482f2ba8c874e60992a4dde59f975b78"


def test_the_verifier_is_still_the_frozen_one() -> None:
    """It covers more than the folder `verify`: also each file that one of those uses."""
    prompts, checking = start(PRINT).split()
    assert prompts == FROZEN.split()[0]
    # The second half rests on the way in which Python writes code back, and that differs even
    # between 3.12.3 and 3.12.16. So it only counts with the Python of the freeze.
    if platform.python_version() == json.loads(SETUP.read_text())["verifier"]["python"]:
        assert checking == FROZEN.split()[1]


def test_each_file_that_the_fingerprint_covers_is_unchanged() -> None:
    """To the last character, and with any Python."""
    files = fingerprint.judging()
    assert len(files) == 17
    prints = b"".join(hashlib.sha256(path.read_bytes()).digest() for path in files.values())
    assert hashlib.sha256(prints).hexdigest() == COVERED


def test_each_file_of_the_sealed_run_is_still_the_frozen_one() -> None:
    """The list itself too. Some of its files are not covered by the fingerprint above."""

    def print_of(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    assert print_of(SETUP) == SETUP_PRINT
    frozen = json.loads(SETUP.read_text())["verifier"]["code"]
    assert len(frozen) == 18
    assert {name: print_of(SRC.parent / name) for name in frozen} == frozen


def test_a_scorecard_of_one_process_counts_in_another(tmp_path: Path) -> None:
    home = tmp_path / "home"
    common = """
import dataclasses, json, sys
from facilitator.core import setup as s
model = s.Model("small:9b", "Ollama", digest="abc")
"""
    save = (
        common
        + """
card = s.Scorecard(model.key, "check_writer", "one", "here", s.Serving().now(), "2026-12-22",
    wrong=60, caught=60, correct=20, passed_correct=20, sealed_wrong=100)
folder = s.home() / "scorecards"
folder.mkdir(parents=True)
(folder / "a.json").write_text(json.dumps(dataclasses.asdict(card)))
"""
    )
    look = common + "print(s.standing(model, 'check_writer', s.scorecards(), s.Serving(), 'here'))"
    start(save, seed=1, FACILITATOR_HOME=str(home))
    assert start(look, seed=2, FACILITATOR_HOME=str(home)) == "passed"


@pytest.fixture(scope="module")
def now() -> list[str]:
    return start(PRINT).split()


@pytest.mark.parametrize(
    ("file", "old", "new", "changed"),
    [
        ("verify/second.py", "Do this coding task.", "Please do this coding task.", "prompts"),
        ("verify/rules.py", "one short sentence", "one sentence", "prompts"),
        ("core/intake.py", "Use three kinds", "There are three kinds", "prompts"),
        ("verify/reviewer.py", '"enum": ["yes", "no"]', '"enum": ["no", "yes"]', "prompts"),
        # Wording inside a function is both: the model reads it, and it is code.
        ("verify/step.py", '"Requirements:"', '"What it needs:"', "both"),
        ("verify/reviewer.py", 'f"--- {name}', 'f"=== {name}', "both"),
        ("verify/reviewer.py", "as you predicted", "as you said", "both"),
        ("verify/shown.py", "-> tuple[dict[str, str], list[str]]:", "-> tuple[dict[str, str], list[str]]:\n    files = {n: files[n] for n in list(files)[:1]}", "both"),  # noqa: E501
        ("verify/verdict.py", "MIN_GROUPS = 2", "MIN_GROUPS = 1", "checking"),
        ("verify/trials.py", 'format(value, ".9g")', 'format(value, ".8g")', "checking"),
        ("verify/evidence.py", "stopped early", "it stopped early", "checking"),
        ("verify/detectors.py", '"fail_open": fail_open,', "", "nothing"),
        ("verify/tests_child.py", "it is expected to fail", "expected", "nothing"),
        ("verify/evidence.py", '"""Gathers evidence', '# More.\n"""Finds evidence', "nothing"),
    ],
)  # fmt: skip
def test_what_changes_which(
    file: str, old: str, new: str, changed: str, now: list[str], tmp_path: Path
) -> None:
    shutil.copytree(SRC, tmp_path / "src", ignore=shutil.ignore_patterns("__pycache__"))
    path = tmp_path / "src" / "facilitator" / file
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))
    then = start(PRINT, tmp_path / "src").split()
    differs = [a != b for a, b in zip(now, then, strict=True)]
    assert differs == {
        "prompts": [True, False], "checking": [False, True], "both": [True, True],
        "nothing": [False, False],
    }[changed]  # fmt: skip


# These pass on a prompt that someone else has made.
PASS_ON = {"facilitator.core.history.recorded"}


# The planner has prompts of its own. They play no part in a verdict, so a change to them must not
# make a verifier that passed look untested. It needs a fingerprint of its own before it is scored.
APART = "facilitator.planner"


def modules() -> list[str]:
    found = pkgutil.walk_packages(facilitator.__path__, "facilitator.")
    names = [one.name for one in found if ".testing" not in one.name]
    return [one for one in names if not f"{one}.".startswith(f"{APART}.")]


def test_nothing_that_judges_or_builds_uses_the_planner() -> None:
    """Only then may its prompts be left out here."""
    # These only show things to the owner. So nothing else may use the page either.
    page = {
        f"facilitator.page.{name}" for name in ("builds", "command", "idea", "server", "waiting")
    }
    assert users_of(APART) == {"facilitator.cli"} | page - {"facilitator.page.command"}
    assert users_of("facilitator.page") == {"facilitator.cli"} | page - {"facilitator.page.waiting"}


def users_of(package: str) -> set[str]:
    using = set()
    for name in modules():
        path = Path(importlib.import_module(name).__file__ or "")
        for node in ast.walk(ast.parse(path.read_text())):
            names = [one.name for one in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom):
                names = [f"{node.module}.{one.name}" for one in node.names]
            if any(f"{one}.".startswith(f"{package}.") for one in names):
                using.add(name)
    return using


def test_every_function_that_asks_a_model_is_in_it() -> None:
    """A new one that nobody added to the fixed task makes this fail."""
    asking = set()
    for name in modules():
        module = importlib.import_module(name)
        if getattr(module, "Ask", None) is not reviewer.Ask:
            continue  # On the command line, "Ask" is about asking the owner.
        path = Path(module.__file__ or "")
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                takes = {
                    arg.arg for arg in [*node.args.args, *node.args.kwonlyargs]
                    if arg.annotation is not None and ast.unparse(arg.annotation) == "Ask"
                }  # fmt: skip
                calls = {
                    ast.unparse(one.func) for one in ast.walk(node) if isinstance(one, ast.Call)
                }
                if takes & calls:
                    asking.add(f"{name}.{node.name}")
    assert len(asking) > 5
    assert asking - PASS_ON == fingerprint.sent()[1]


# Code for the container, and the file that opens the page in the browser. No model gets them.
NO_PROMPT = {
    f"facilitator.verify.{name}"
    for name in ("evidence._RUNNER", "evidence._WATCHER", "trials._HELPERS", "trials._TRIAL_RUNNER")
} | {"facilitator.page.command.JUMP", "facilitator.core.trying._INSIDE"}


def test_every_prompt_is_in_it() -> None:
    """Also one in a branch of a function that the fixed task does not reach."""
    left = set()
    for name in modules():
        for key, value in vars(importlib.import_module(name)).items():
            if isinstance(value, str) and key.lstrip("_").isupper() and "{" in value:
                if len(value) > 60 and not fingerprint.is_sent(value):
                    left.add(f"{name}.{key}")
    assert left == NO_PROMPT


def test_nothing_in_it_depends_on_where_things_are_in_memory() -> None:
    assert " at 0x" not in json.dumps(fingerprint.sent()[0])
