"""New files that take the place of another module, without anyone saying so.

A game with a file called random.py or types.py gets errors in places that have nothing to do with
it, because Python then finds that file before its own. It is an easy honest mistake, and also a
way to put something else in the place of a test tool.
"""

from __future__ import annotations

import sys
from collections.abc import Collection
from pathlib import Path, PurePosixPath

from facilitator.workspace.snapshots import all_files

# A folder called "test" is common, and nobody needs Python's own tests of itself.
PYTHONS = (sys.stdlib_module_names - {"test"}) | {"pytest", "_pytest", "pluggy"}
# Where Python starts to look, in a project that is not installed.
_TOPS = (".", "src", "tests", "test")
_ENDINGS = (".py", ".pyc", ".so")


def _modules(files: Collection[Path]) -> dict[tuple[str, str], set[str]]:
    """What can be imported by a plain name, from each place where Python starts to look."""
    found: dict[tuple[str, str], set[str]] = {}
    for file in files:
        path = PurePosixPath(file)
        for top in _TOPS:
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
    was, files = _modules([*all_files(before)]), [*all_files(after)]
    folders = {path.parts[0] for path in all_files(before) if len(path.parts) > 1}
    found = []
    for (top, name), paths in sorted(_modules(files).items()):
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
