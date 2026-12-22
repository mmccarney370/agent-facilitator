"""What a project uses from outside, and what a change adds to that."""

from pathlib import Path

import pytest

from facilitator.policy.charter import Charter
from facilitator.policy.dependencies import added, used


def folder(path: Path, files: dict[str, str]) -> Path:
    path.mkdir(parents=True)
    for name, text in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(text)
    return path


@pytest.mark.parametrize(
    "name, text, found",
    [
        ("pyproject.toml", '[project]\ndependencies = ["Num_Py>=1"]', ["num-py"]),
        ("pyproject.toml", '[project.optional-dependencies]\na = ["x[y]>1"]', ["x"]),
        ("pyproject.toml", '[dependency-groups]\nd = ["mypy", {include-group = "b"}]', ["mypy"]),
        ("pyproject.toml", '[build-system]\nrequires = ["hatchling"]', ["hatchling"]),
        ("pyproject.toml", '[tool.poetry.dependencies]\npython = "3"\nrich = "1"', ["rich"]),
        ("pyproject.toml", "[tool.ruff]\nline-length = 100", []),
        ("pyproject.toml", "[oops", ["pyproject.toml, which cannot be read"]),
        ("requirements-dev.txt", "# a\nflask==1  # why\n\n-r b.txt", ["flask", "-r b.txt"]),
        ("package.json", '{"dependencies": {"three": "1"}, "scripts": {"a": "b"}}', ["three"]),
        ("a.py", "import os, pygame.math\nfrom PIL import Image", ["pygame", "pil"]),
        ("a.py", "try:\n    import ujson\nexcept ImportError:\n    import json", ["ujson"]),
        ("a.py", "__import__('attr')\nimportlib.import_module('bs4.x')", ["attr", "bs4"]),
        ("a.py", "import a, b.c\nfrom . import d\nfrom .e import f", []),
        ("a.py", "def broken(", []),
        ("web/i.html", '<script src="https://cdn.x/y.js"></script>', ["https://cdn.x/y.js"]),
        ("web/i.html", '<link rel=stylesheet href="//fonts.x/a">', ["//fonts.x/a"]),
        ("web/i.html", '<a href="https://x.y">x</a> from "Bob"', []),
        ("web/i.html", '<script type=module>import x from "three"</script>', ["three"]),
        ("web/i.css", "@import 'https://x.y/z.css';", ["https://x.y/z.css"]),
        ("web/i.js", 'import a from "./a.js"; import fs from "node:fs"; require("path")', []),
        ("web/i.js", 'import("https://x.y/z"); export * from "@a/b"', ["https://x.y/z", "@a/b"]),
        ("notes.md", "import pygame", []),
    ],
)  # fmt: skip
def test_what_a_project_uses(tmp_path: Path, name: str, text: str, found: list[str]) -> None:
    files = {"b/c.py": "", name: text}
    assert sorted(used(folder(tmp_path / "p", files))) == sorted(found)


def test_only_what_is_new_is_shown_and_a_lock_file_only_once_it_changes(tmp_path: Path) -> None:
    before = folder(tmp_path / "a", {"a.py": "import pygame", "uv.lock": "1", "setup.py": "x"})
    after = folder(tmp_path / "b", {"b.py": "import pygame, rich", "uv.lock": "2", "setup.py": "x"})
    names = list(added(before, after))
    assert "rich" in names and len(names) == 2 and "uv.lock" in names[1 - names.index("rich")]


def test_the_owner_is_asked_about_each_one_that_nobody_allowed(tmp_path: Path) -> None:
    before = folder(tmp_path / "a", {"a.py": ""})
    after = folder(tmp_path / "b", {"a.py": "import pygame, rich, Yaml_x"})
    charter = Charter(dependencies=("Rich",))
    assert [one.name for one in charter.new_dependencies(before, after, "S1", ["yaml-x"])] == [
        "pygame"
    ]
    assert Charter().new_dependencies(before, after, "S1") == ()  # Nobody looks.
    assert "rich" in charter.brief().lower() and "approval first" in charter.brief()
