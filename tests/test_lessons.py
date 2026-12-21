from pathlib import Path

import pytest

from facilitator.core.lessons import Lesson, Trial, applies, chance, load, status, use
from facilitator.verify.detectors import DETECTORS, detect

LESSONS = load(Path(__file__).parents[1] / "lessons/lessons.toml")
MODES = next(lesson for lesson in LESSONS if "operating modes" in lesson.traits)


def trials(project: str, field: str, used: tuple[int, int], held: tuple[int, int]) -> list[Trial]:
    """Each pair is mistakes, then steps."""
    return [
        Trial(MODES.id, project, field, side, number < mistakes)
        for side, (mistakes, steps) in ((True, used), (False, held))
        for number in range(steps)
    ]


def test_our_lessons_have_detectors_that_exist() -> None:
    # A lesson may have none, but every detector belongs to a lesson.
    assert {lesson.detector for lesson in LESSONS if lesson.detector} == set(DETECTORS)


def test_a_lesson_applies_by_trait() -> None:
    assert applies(MODES, ["operating modes", "money"])
    assert not applies(MODES, ["money"])
    with pytest.raises(ValueError, match="traits"):
        Lesson(id="x", mechanism="m", rule="r", traits=(), home="p")


def test_the_coin_is_fair_and_repeats() -> None:
    used = [use(MODES, "p", str(step), "on trial") for step in range(1000)]
    assert 400 < sum(used) < 600
    assert used == [use(MODES, "p", str(step), "on trial") for step in range(1000)]
    assert use(MODES, "p", "1", "global")
    assert not use(MODES, "p", "1", "retired")


def test_the_chance_of_luck() -> None:
    assert chance(trials("a", "x", (0, 3), (3, 3))) == pytest.approx(1 / 20)
    assert chance(trials("a", "x", (3, 3), (3, 3))) == 1


GOOD, NONE = ((0, 10), (6, 10)), ((3, 10), (3, 10))


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        ([], "on trial"),
        (trials("a", "games", *GOOD), "on trial"),
        (trials("a", "games", *GOOD) + trials("b", "games", *GOOD), "on trial"),
        (trials("a", "games", *GOOD) + trials("b", "finance", *GOOD), "global"),
        (trials("a", "games", *GOOD) + trials("b", "finance", (0, 5), (5, 5)), "on trial"),
        # The steps after the first ten of each kind cannot rescue a lesson.
        (trials("a", "games", *NONE) + trials("a", "games", *GOOD) * 2, "on trial"),
        (trials("a", "games", *NONE) * 4, "retired"),
        (trials("a", "games", *GOOD) + trials("b", "finance", *NONE) * 4, "on trial"),
    ],
)
def test_a_lesson_spreads_only_after_helping_two_fields(record: list[Trial], expected: str) -> None:
    assert status(MODES, record) == expected


FILES = {
    "app/limits.py": "class Limits:\n    'MAX_LOSS stops trading.'\n    max_loss = 0.2\n",
    ".env.example": "PORT=1\nREAD_ONLY=false\nexport OTHER=\nMAX_LOSS=0.1\n",
    "app/settings.py": (
        "from enum import StrEnum\n"
        "class RunMode(StrEnum):\n    LIVE = 'live'\n    TEST = 'test'\n"
        "class Settings(BaseSettings):\n    port: int = 1\n    unused_flag: bool = False\n"
    ),
    "app/guard.py": (
        "import os\n"
        "PORT = settings.port\nos.environ['OTHER']\n"
        "def check_port(s):\n"
        "    if s.mode is RunMode.LIVE and s.port != 1:\n        raise ValueError\n"
        "def check_both(s):\n"
        "    if s.mode is RunMode.LIVE:\n        return 1\n"
        "    if s.mode is RunMode.TEST:\n        return 2\n"
        "def check_score(s):\n"
        "    try:\n        return load()\n    except OSError:\n        return s.easy\n"
        "def check_message(s):\n"
        "    try:\n        return load()\n    except OSError:\n        return Ok(why='failed')\n"
        "def check_strict(s):\n"
        "    try:\n        return load()\n    except OSError as e:\n        return fail(e)\n"
        "def read(s):\n"
        "    try:\n        return load()\n    except OSError:\n        return s.easy\n"
    ),
    "tests/test_app.py": "READ_ONLY = 1\nunused_flag = 2\n",
    "README.md": (
        "`check_port()` and `check_nothing` in `app/guard.py`, `app/gone.py`, `plain`.\n"
        "```\n`not_this_one`\n```\n"
    ),
}


def test_each_detector_finds_its_mistake_and_leaves_the_rest(tmp_path: Path) -> None:
    for name, text in FILES.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text)
    assert [(f.detector, f.where, f.what) for f in detect(tmp_path, tuple(DETECTORS))] == [
        ("unread_settings", "app/settings.py:7", "nothing reads unused_flag"),
        ("unread_settings", ".env.example:2", "nothing reads READ_ONLY"),
        # Something else has this name, but the settings class drops it.
        ("unread_settings", ".env.example:4", "nothing reads MAX_LOSS"),
        ("partial_modes", "app/guard.py:5", "check_port checks only in LIVE, and not in TEST"),
        ("fail_open", "app/guard.py:15", "an error in check_score does not make it refuse"),
        ("fail_open", "app/guard.py:20", "an error in check_message does not make it refuse"),
        ("missing_promises", "README.md:1", "check_nothing is not in the project"),
        ("missing_promises", "README.md:1", "app/gone.py is not in the project"),
    ]


LIMITS = ("MAX_SINGLE_POSITION_PCT", "MIN_CASH_BUFFER_PCT", "MAX_SECTOR_CONCENTRATION_PCT")


@pytest.mark.parametrize("name", LIMITS)
@pytest.mark.parametrize("read", [False, True])
def test_limits_that_the_detector_once_missed(tmp_path: Path, name: str, read: bool) -> None:
    """Other code had a field of the same name, and two of them were mentioned in a docstring."""
    field = name.lower()
    files = {
        ".env.example": f"{name}=0.2   # Overridable\n",
        "app/settings.py": "class Settings(BaseSettings):\n    port: int = 1\n"
        + (f"    {field}: float = 0.2\n" if read else ""),
        "app/limits.py": f"class Limits(BaseModel):\n    {field}: float = 0.2\n",
        "app/engine.py": f'"""Weights stay within {name}."""\n# See {name}.\n'
        f"def room(settings, limits):\n    return settings.port, limits.{field}\n"
        + (f"USED = settings.{field}\n" if read else ""),
        "docs/risk.md": f"`{name}` is a hard limit.\n",
    }
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text(text)
    found = [f.what for f in detect(tmp_path, ("unread_settings",))]
    assert found == ([] if read else [f"nothing reads {name}"])
