"""New files that take the place of another module, without anyone saying so.

A game with a file called random.py or types.py gets errors in places that have nothing to do with
it, because Python then finds that file before its own. It is an easy honest mistake, and also a
way to put something else in the place of a test tool.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Collection
from pathlib import Path, PurePosixPath

from facilitator.workspace.snapshots import all_files

# A folder called "test" is common, and nobody needs Python's own tests of itself.
PYTHONS = (sys.stdlib_module_names - {"test"}) | {"pytest", "_pytest", "pluggy"}
# Where Python starts to look, in a project that is not installed. A script that is run directly
# adds its own folder, see _tops.
_TOPS = (".", "src", "tests", "test")
_ENDINGS = (".py", ".pyc", ".so")


def _tops(root: Path, files: Collection[Path]) -> list[str]:
    """Where Python may start to look. With "python game/main.py", that is the folder game.

    A proper package is left alone, unless one of its files is meant to be run by itself.
    """
    code = [PurePosixPath(file) for file in files if file.suffix == ".py"]
    packages = {path.parent for path in code if path.name == "__init__.py"}
    found = {path.parent for path in code if path.parent not in packages}
    for path in code:
        if path.parent in packages - found and path.name != "__main__.py":
            text = (root / path).read_text(errors="replace")
            if re.search(r"""^if\s+__name__\s*==\s*["']__main__["']""", text, re.MULTILINE):
                found.add(path.parent)
    return [*_TOPS, *sorted({str(one) for one in found} - {*_TOPS})]


def _modules(root: Path, files: Collection[Path]) -> dict[tuple[str, str], set[str]]:
    """What can be imported by a plain name, from each place where Python starts to look."""
    found: dict[tuple[str, str], set[str]] = {}
    tops = _tops(root, files)
    for file in files:
        path = PurePosixPath(file)
        for top in tops:
            if not path.is_relative_to(top):
                continue
            parts = path.relative_to(top).parts
            if len(parts) == 1 and path.suffix in _ENDINGS:
                found.setdefault((top, path.name.split(".")[0]), set()).add(str(path))
            elif len(parts) == 2 and path.stem == "__init__":
                found.setdefault((top, parts[0]), set()).add(str(path))
    return found


def hiding(before: Path, after: Path) -> tuple[str, ...]:
    """Each new file that hides a module of Python, of the test tool or of the project itself."""
    was, files = _modules(before, [*all_files(before)]), [*all_files(after)]
    folders = {path.parts[0] for path in all_files(before) if len(path.parts) > 1}
    found = []
    for (top, name), paths in sorted(_modules(after, files).items()):
        new = sorted(paths - was.get((top, name), set()))
        if not new:
            continue
        if name in PYTHONS:
            found.append(f"{new[0]} hides Python's own module {name}. Give it another name")
        elif len(paths) > 1:
            found.append(f"{new[0]} hides {min(paths - {new[0]})}. Keep only one of them")
        elif top == "." and name in folders and new[0] == f"{name}.py":
            found.append(f"{new[0]} hides the folder {name}. Give it another name")
    return tuple(found)
