"""What a project uses from outside, so that the owner is asked before that grows.

It reads what the project declares, what its Python and scripts import, and what its pages load
from the web. Reading text finds honest additions. Code can be written so that this does not see
it, and then it still has no network to fetch anything from.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from facilitator.workspace.snapshots import MAX_READ, all_files

# These can add a dependency in ways that are not worth reading, so any change is shown.
OPAQUE = frozenset(
    "setup.py setup.cfg Pipfile Pipfile.lock poetry.lock uv.lock pdm.lock package-lock.json "
    "yarn.lock pnpm-lock.yaml environment.yml Cargo.toml go.mod Gemfile".split()
)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_LOADED = re.compile(
    r"<(?:script|link|iframe)\b[^>]*?\b(?:src|href)\s*=\s*[\"']?((?:https?:)?//[^\s\"'>]+)", re.I
)
_INSIDE = re.compile(r"<script\b[^>]*>(.*?)</script", re.I | re.S)
_CSS = re.compile(r"(?:@import\s+|url\()\s*[\"']?((?:https?:)?//[^\s\"')]+)", re.I)
_SCRIPT = re.compile(r"(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\(\s*)[\"']([^\"'\n]+)[\"']")
# What Node.js brings along, when it is named without "node:".
_NODE = frozenset(
    "assert buffer child_process crypto events fs http https module net os path process stream "
    "test timers url util vm worker_threads zlib".split()
)
_PAGES, _SCRIPTS = {".html", ".htm", ".svg", ".css"}, {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"}


def plain(name: str) -> str:
    """The same name for all ways to write it, as Python's package index has it."""
    return re.sub(r"[-_.]+", "-", name).lower() if _NAME.fullmatch(name) else name


def _required(items: Any) -> Iterator[str]:
    for item in items if isinstance(items, list) else []:
        if isinstance(item, str) and (found := _NAME.match(item.strip())):
            yield found[0]


def _from_pyproject(text: str) -> Iterator[str]:
    data = tomllib.loads(text)
    project, tool = data.get("project", {}), data.get("tool", {})
    yield from _required(data.get("build-system", {}).get("requires"))
    yield from _required(project.get("dependencies"))
    for group in (*project.get("optional-dependencies", {}).values(),
                  *data.get("dependency-groups", {}).values()):  # fmt: skip
        yield from _required(group)
    poetry = tool.get("poetry", {})
    for part in (poetry, *poetry.get("group", {}).values()):
        yield from (name for name in part.get("dependencies", {}) if name != "python")


def _from_requirements(text: str) -> Iterator[str]:
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        if line.startswith("-") or "://" in line:
            yield line  # Another file, another index or an address: shown as it stands.
        elif found := _NAME.match(line):
            yield found[0]


def _from_package(text: str) -> Iterator[str]:
    data = json.loads(text)
    for kind in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        yield from data.get(kind, {})


def _from_python(text: str, own: set[str]) -> Iterator[str]:
    for node in ast.walk(ast.parse(text)):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            names = [node.module or ""]
        elif isinstance(node, ast.Call) and node.args:
            called = ast.unparse(node.func).split(".")[-1]
            first = node.args[0]
            if called in ("import_module", "__import__") and isinstance(first, ast.Constant):
                names = [str(first.value)]
        for name in names:
            top = name.split(".")[0]
            if top and top not in sys.stdlib_module_names and top not in own:
                yield top


def _from_script(text: str) -> Iterator[str]:
    for name in _SCRIPT.findall(text):
        if not name.startswith((".", "/", "node:")) or name.startswith("//"):
            parts = name.split("/")
            address = "://" in name or name.startswith(("//", "@"))
            if address or parts[0] not in _NODE:
                yield name if address else parts[0]


def used(folder: Path) -> dict[str, str]:
    """Each dependency, with the first file that names it."""
    files = [path for path in all_files(folder) if not (folder / path).is_symlink()]
    own = {path.stem for path in files if path.suffix == ".py"}
    own |= {part for path in files for part in path.parent.parts}
    found: dict[str, str] = {}
    for path in sorted(files):
        full, names = folder / path, list[str]()
        if path.name in OPAQUE:
            found.setdefault(f"what {path} asks for: {hash_of(full)}", str(path))
            continue
        listed = path.name.startswith("requirements") and path.suffix in (".txt", ".in")
        if not (listed or path.name in ("pyproject.toml", "package.json")
                or path.suffix in {".py", *_PAGES, *_SCRIPTS}):  # fmt: skip
            continue
        try:
            if full.stat().st_size > MAX_READ:
                raise ValueError("too large to search")
            text = full.read_text()
            if listed:
                names = [*_from_requirements(text)]
            elif path.name == "pyproject.toml":
                names = [*_from_pyproject(text)]
            elif path.name == "package.json":
                names = [*_from_package(text)]
            elif path.suffix == ".py":
                names = [*_from_python(text, own)]
            else:
                names = [*_LOADED.findall(text), *_CSS.findall(text)]
                inside = text if path.suffix in _SCRIPTS else "\n".join(_INSIDE.findall(text))
                names += _from_script(inside)
        except (ValueError, SyntaxError, AttributeError, TypeError):
            # Code that cannot be read does not run, and the checks say so. A list of dependencies
            # that cannot be read is the owner's to look at.
            if path.suffix != ".py":
                names = [f"{path}, which cannot be read"]
        for name in names:
            found.setdefault(plain(name), str(path))
    return found


def hash_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def added(before: Path, after: Path) -> dict[str, str]:
    """What the work uses that the project did not use before."""
    old = used(before)
    return {name: where for name, where in used(after).items() if name not in old}
