"""A project's standing rules, as its owner wrote them, checked at every stop.

A charter is a file kept outside the agent's folder, so the agent cannot change it. It has four
parts, and plain code decides the first three:

- `blocked`: never the agent's to change. The change is thrown away and the run ends. No step can
  allow it.
- `owner`: the owner decides first. The run ends with the change uncommitted, unless the owner
  approved that area for the step.
- `separate` and `forbidden`: rules that a lint can check. A breach is a finding about the work.
  Only new breaches count, so the agent is not blamed for what was there before.
- `judged`: rules that need reading. A reviewer's notes on these go to the owner and decide nothing.

These checks read text and paths. They stop honest mistakes and plain attempts, but code can be
written so that a search does not find it. What makes a real order impossible is that the container
has no network and no login for a broker, and that the owner decides what leaves the run's record.
"""

from __future__ import annotations

import ast
import re
import tomllib
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict

from facilitator.workspace.snapshots import MAX_READ, added_lines, changed_files


def _compiles(pattern: str) -> str:
    try:
        re.compile(pattern)
    except re.error as error:
        raise ValueError(f"not a valid pattern: {pattern}") from error
    return pattern


Pattern = Annotated[str, AfterValidator(_compiles)]


class _Part(BaseModel):
    # A misspelt key must not quietly switch a rule off.
    model_config = ConfigDict(frozen=True, extra="forbid")


class Area(_Part):
    """Part of a project. In `paths`, "*" also matches "/", and a folder covers all it holds."""

    name: str
    paths: tuple[str, ...] = ()
    # Matched against each line that a change adds, in any file.
    text: tuple[Pattern, ...] = ()
    # Folders in which a new folder counts as touching this area. "." is the project itself.
    new_folders_in: tuple[str, ...] = ()


class Separate(_Part):
    """The packages directly inside `folder` must not import each other."""

    name: str
    folder: str
    package: str  # How that folder is imported, such as "shop.parts".


class Forbidden(_Part):
    """Text that no added line may hold."""

    name: str
    text: Pattern
    paths: tuple[str, ...] = ("*.py",)


@dataclass(frozen=True)
class Findings:
    blocked: tuple[str, ...] = ()
    owner: tuple[str, ...] = ()
    broken: tuple[str, ...] = ()


class Charter(_Part):
    blocked: tuple[Area, ...] = ()
    owner: tuple[Area, ...] = ()
    separate: tuple[Separate, ...] = ()
    forbidden: tuple[Forbidden, ...] = ()
    judged: tuple[str, ...] = ()

    def off_limits(
        self, before: Path, after: Path, approved: Collection[str] = ()
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """What the change touches that is blocked, and that the owner must decide on."""
        changed = changed_files(before, after)
        blocked = [hit for area in self.blocked for hit in _touched(area, changed, before, after)]
        owner = [
            hit
            for area in self.owner
            if area.name not in approved
            for hit in _touched(area, changed, before, after)
        ]
        return tuple(blocked), tuple(owner)

    def inspect(self, before: Path, after: Path, approved: Collection[str] = ()) -> Findings:
        blocked, owner = self.off_limits(before, after, approved)
        broken = [
            f"{rule.name}: {hit}"
            for rule in self.separate
            for hit in sorted(crossings(after, rule) - crossings(before, rule))
        ]
        for name in changed_files(before, after):
            for rule in self.forbidden:
                if _covers(rule.paths, name):
                    broken += [
                        f"{rule.name}: {name.as_posix()}: {line.strip()[:120]}"
                        for line in _added(before / name, after / name)
                        if re.search(rule.text, line)
                    ]
        return Findings(blocked, owner, tuple(broken))

    def locked(self, project: Path) -> tuple[str, ...]:
        """Blocked files and folders that exist, to be mounted read-only for the agent."""
        found = {
            path.relative_to(project).as_posix()
            for area in self.blocked
            for pattern in area.paths
            for path in project.glob(pattern)
            if not path.is_symlink()
        }
        # A folder that is locked already covers what it holds.
        return tuple(
            sorted(
                name for name in found
                if not any(parent.as_posix() in found for parent in PurePosixPath(name).parents)
            )
        )  # fmt: skip

    def brief(self) -> str:
        """What the agent is told."""
        lines = [f"- Never change this: {area.name}" for area in self.blocked]
        lines += [f"- Only with the owner's approval: {area.name}" for area in self.owner]
        lines += [f"- {rule.name}" for rule in self.separate]
        lines += [f"- {rule.name}" for rule in self.forbidden]
        lines += [f"- {rule}" for rule in self.judged]
        return "\n".join(lines)


def load(path: Path) -> Charter:
    charter = Charter.model_validate(tomllib.loads(path.read_text()))
    for area in (*charter.blocked, *charter.owner):
        if not (area.paths or area.text or area.new_folders_in):
            raise ValueError(f"nothing is covered by the area {area.name!r}")
    return charter


def _covers(patterns: Collection[str], name: Path) -> bool:
    text = name.as_posix()
    return any(fnmatchcase(text, p) or fnmatchcase(text, p.rstrip("/") + "/*") for p in patterns)


def _added(before: Path, after: Path) -> Iterator[str]:
    for line in added_lines(before, after):
        yield line.decode("utf-8", "replace")


def _touched(area: Area, changed: Collection[Path], before: Path, after: Path) -> Iterator[str]:
    for name in changed:
        shown = f"{area.name}: {name.as_posix()}"
        new = after / name
        if _covers(area.paths, name):
            yield shown
        elif not area.text:
            pass
        elif new.is_file() and new.stat().st_size > MAX_READ:
            yield f"{shown} is too large to search"
        else:
            for line in _added(before / name, new):
                if any(re.search(pattern, line) for pattern in area.text):
                    yield f"{shown}: {line.strip()[:120]}"
    for parent in area.new_folders_in:
        folders = {
            name.relative_to(parent).parts[0]
            for name in changed
            if name.is_relative_to(parent) and len(name.relative_to(parent).parts) > 1
        }
        for folder in sorted(folders):
            if not (before / parent / folder).exists() and (after / parent / folder).exists():
                yield f"{area.name}: new folder {Path(parent, folder).as_posix()}"


def crossings(project: Path, rule: Separate) -> set[str]:
    """Every import from one package to another that `rule` keeps apart."""
    root = project / rule.folder
    if not root.is_dir():
        return set()
    packages = {path.name for path in root.iterdir() if path.is_dir()}
    found = set()
    for path in root.glob("*/**/*.py"):
        if path.is_symlink() or not path.is_file():
            continue
        inside = path.relative_to(root)
        shown = path.relative_to(project).as_posix()
        try:
            tree = ast.parse(path.read_bytes())
        except (SyntaxError, ValueError):
            found.add(f"{shown} cannot be read as Python")
            continue
        for module in _imports(tree, [*rule.package.split("."), *inside.parts[:-1]]):
            if module.startswith(rule.package + "."):
                other = module.removeprefix(rule.package + ".").split(".")[0]
                if other != inside.parts[0] and other in packages:
                    found.add(f"{shown} imports {rule.package}.{other}")
    return found


def _imports(tree: ast.AST, package: list[str]) -> Iterator[str]:
    """Full names of what a file imports. `package` is where the file is, for relative imports."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = ".".join([*base, *([node.module] if node.module else [])])
            yield from (f"{module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Call):  # importlib.import_module("name") and __import__("name")
            called = ast.unparse(node.func).split(".")[-1]
            if called in ("import_module", "__import__") and node.args:
                name = node.args[0]
                if isinstance(name, ast.Constant) and isinstance(name.value, str):
                    yield name.value
