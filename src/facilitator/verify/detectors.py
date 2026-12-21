"""Looks through any Python project for four mistakes that have the same shape everywhere.

Each detector gives places to look at, not verdicts. Text and syntax cannot show what the author
meant, so a finding is a note for the owner until we have measured how often a detector is right.
None of them runs the project's code.

- `unread_settings`: a setting that is offered, and that no code reads.
- `partial_modes`: a check that is made in one operating mode, in code that ignores the others.
- `fail_open`: an error inside a check that lets the check pass or carry on.
- `missing_promises`: a name in the documents that is nowhere in the code.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable, Collection, Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath

from facilitator.workspace.snapshots import MAX_READ, all_files

_TESTS = re.compile(r"(^|/)(tests?|testing)/|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$")
_EXAMPLES = re.compile(r"(^|/)\.?env\.(example|sample|template)$|(^|/)\.env\.dist$")
_DOCS = re.compile(r"\.(md|rst|txt)$|(^|/)(LICENSE|NOTICE)$")
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass(frozen=True)
class Finding:
    detector: str
    where: str  # File and line.
    what: str


class Project:
    """The text of a project, read once."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.paths = {name.as_posix() for name in all_files(root)}
        self.text: dict[str, str] = {}
        for name in sorted(self.paths):
            path = root / name
            if path.is_symlink() or path.stat().st_size > MAX_READ:
                continue
            try:
                self.text[name] = path.read_text()
            except UnicodeDecodeError:
                continue

    @cached_property
    def code(self) -> dict[str, str]:
        """Everything that can act: not documents, tests or example settings."""
        skip = (_TESTS, _EXAMPLES, _DOCS)
        return {n: t for n, t in self.text.items() if not any(p.search(n) for p in skip)}

    @cached_property
    def trees(self) -> dict[str, ast.Module]:
        found = {}
        for name, text in self.code.items():
            if name.endswith(".py"):
                try:
                    found[name] = ast.parse(text)
                except (SyntaxError, ValueError):
                    continue
        return found


def _acting(tree: ast.Module) -> str:
    """The names and strings in Python code. Comments and docstrings only talk about a setting."""
    said = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            found.append(node.id)
        elif isinstance(node, ast.Attribute):
            found.append(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) not in said:
                found.append(node.value)
    return "\n".join(found)


def unread_settings(project: Project) -> Iterator[Finding]:
    fields: dict[str, tuple[str, int]] = {}
    for name, tree in project.trees.items():
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and any(
                ast.unparse(base).split(".")[-1] == "BaseSettings" for base in node.bases
            ):
                for item in node.body:
                    if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                        fields[item.target.id.lower()] = (name, item.lineno)
    uses: dict[str, int] = {}
    for text in project.code.values():
        for word in _WORD.findall(text):
            uses[word.lower()] = uses.get(word.lower(), 0) + 1
    for field, (name, line) in fields.items():
        if uses.get(field, 0) <= 1 and field != "model_config":  # Only where it is declared.
            yield Finding("unread_settings", f"{name}:{line}", f"nothing reads {field}")
    code = "\n".join(
        _acting(project.trees[name]) if name in project.trees else text
        for name, text in project.code.items()
    )

    def is_read(offered: str) -> bool:
        if re.search(rf"\b{offered}\b", code):
            return True
        low = offered.lower()
        if not fields or "__" in offered:  # No settings class, or one with settings inside it.
            return low in uses
        # A settings class only takes its own fields, perhaps with a prefix in front.
        return any(low == field or low.endswith("_" + field) for field in fields)

    for name, text in project.text.items():
        if _EXAMPLES.search(name):
            for number, shown in enumerate(text.splitlines(), 1):
                offered = re.match(r"\s*(?:export\s+)?([A-Z][A-Z0-9_]+)=", shown)
                if offered and not is_read(offered[1]):
                    yield Finding(
                        "unread_settings", f"{name}:{number}", f"nothing reads {offered[1]}"
                    )


def _modes(project: Project) -> dict[str, set[str]]:
    """Enums that name ways of running, and their members."""
    found = {}
    for tree in project.trees.values():
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and re.search(r"Mode$|Environment$|Env$", node.name):
                members = {
                    target.id
                    for item in node.body
                    if isinstance(item, ast.Assign)
                    for target in item.targets
                    if isinstance(target, ast.Name)
                }
                if len(members) > 1 and any("Enum" in ast.unparse(base) for base in node.bases):
                    found[node.name] = members
    return found


def _functions(tree: ast.AST) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            yield node


def partial_modes(project: Project) -> Iterator[Finding]:
    modes = _modes(project)
    for name, tree in project.trees.items():
        for function in _functions(tree):
            named: dict[str, set[str]] = {}
            for node in ast.walk(function):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                    if node.attr in modes.get(node.value.id, ()):
                        named.setdefault(node.value.id, set()).add(node.attr)
            for node in ast.walk(function):
                if not isinstance(node, ast.If) or node.orelse:
                    continue
                refuses = any(isinstance(part, ast.Raise | ast.Return) for part in ast.walk(node))
                for mode, members in named.items():
                    member = next(iter(members))
                    if refuses and len(members) == 1 and f"{mode}.{member}" in _shown(node.test):
                        others = ", ".join(sorted(modes[mode] - members))
                        yield Finding(
                            "partial_modes",
                            f"{name}:{node.lineno}",
                            f"{function.name} checks only in {member}, and not in {others}",
                        )


def _shown(test: ast.expr) -> str:
    return ast.unparse(test)


_GUARD = re.compile(
    r"(?i)(^|_)(check|guard|gate|limit|allow|allowed|valid|validate|verify|auth|authorize|permit"
    r"|permission|filter|safe|can|is|has|require|enforce|within|block|blocked)(_|$)"
)
_REFUSAL = re.compile(
    r"(?i)fail|den(y|ied)|reject|refus|invalid|error|block|unsafe|unhealthy|abort"
)


def fail_open(project: Project) -> Iterator[Finding]:
    for name, tree in project.trees.items():
        for function in _functions(tree):
            if not _GUARD.search(function.name):
                continue
            for node in ast.walk(function):
                if isinstance(node, ast.ExceptHandler) and not _refuses(node):
                    yield Finding(
                        "fail_open",
                        f"{name}:{node.lineno}",
                        f"an error in {function.name} does not make it refuse",
                    )


def _refuses(handler: ast.ExceptHandler) -> bool:
    for node in ast.walk(handler):
        if isinstance(node, ast.Raise):
            return True
        if isinstance(node, ast.Return):
            value = node.value
            if value is None or (isinstance(value, ast.Constant) and not value.value):
                return True
            # Only names count. A message may say "failed" while the result says all is well.
            names = [n.id if isinstance(n, ast.Name) else n.attr for n in ast.walk(value)
                     if isinstance(n, ast.Name | ast.Attribute)]  # fmt: skip
            if any(_REFUSAL.search(name) for name in names):
                return True
    return False


# What looks like code when a document puts it between backticks: snake_case, CamelCase, a call,
# or a path. A single plain word could be anything.
_CODE_NAME = re.compile(
    r"_?[a-z0-9]+(_[a-z0-9]+)+|([A-Z][a-z0-9]+){2,}|[A-Z][A-Z0-9]*(_[A-Z0-9]+)+"
)
_PATH = re.compile(r"[\w.-]+(/[\w.-]+)+/?")


def missing_promises(project: Project) -> Iterator[Finding]:
    known = {
        word for n, t in project.text.items() if not _DOCS.search(n) for word in _WORD.findall(t)
    }
    known |= {word.lower() for word in known}
    folders = {str(parent) for path in project.paths for parent in PurePosixPath(path).parents}
    stems = {part for path in project.paths for part in _WORD.findall(path)}
    for name, text in project.text.items():
        if not _DOCS.search(name):
            continue
        fenced = False
        for number, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("```"):
                fenced = not fenced
            if fenced:
                continue
            for quoted in re.findall(r"`([^`\s]+)`", line):
                promised = quoted.removesuffix("()")
                if _CODE_NAME.fullmatch(promised):
                    there = promised in known or promised.lower() in known or promised in stems
                elif _PATH.fullmatch(promised) and "." not in promised.split("/")[0]:
                    path = promised.rstrip("/")
                    there = any(
                        p == path or p.endswith("/" + path) for p in (*project.paths, *folders)
                    )
                else:
                    continue
                if not there:
                    yield Finding(
                        "missing_promises", f"{name}:{number}", f"{quoted} is not in the project"
                    )


DETECTORS: Mapping[str, Callable[[Project], Iterator[Finding]]] = {
    "unread_settings": unread_settings,
    "partial_modes": partial_modes,
    "fail_open": fail_open,
    "missing_promises": missing_promises,
}


# Only this one was useful often enough in its trial: see lessons/README.md.
ON_BY_DEFAULT = ("unread_settings",)


def detect(root: Path, detectors: Collection[str] = ON_BY_DEFAULT) -> list[Finding]:
    project = Project(root)
    return [finding for name in detectors for finding in DETECTORS[name](project)]
