"""Changes to single older tests: finding them, and putting in those that the owner allowed.

The project's older tests are put back before they run, so a session cannot get past one by
changing it. When a step is meant to change what an older test expects, the owner decides about
that one test. Nothing else in its file changes with it, not even a helper that it uses.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from facilitator.policy.proposal import Proposal
from facilitator.verify.suite import is_setting, settings

Tests = Mapping[str, bytes]


@dataclass(frozen=True)
class _Test:
    first: int  # The first and last of its lines, counted from 0. The last is not included.
    last: int
    source: str


def _tests(content: bytes) -> dict[str, _Test] | None:
    """Every test in a file, by name. None if it cannot be read, or two have the same name."""
    try:
        text = content.decode()
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    lines = text.splitlines(keepends=True)
    found: dict[str, _Test] = {}
    clear = True

    def look(body: Sequence[ast.stmt], inside: str) -> None:
        nonlocal clear
        for node in body:
            if isinstance(node, ast.ClassDef):
                look(node.body, f"{inside}{node.name}.")
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                name = inside + node.name
                first = min([node.lineno, *(item.lineno for item in node.decorator_list)]) - 1
                last = node.end_lineno or node.lineno
                clear = clear and name not in found
                if node.name.startswith("test"):
                    found[name] = _Test(first, last, "".join(lines[first:last]))

    look(tree.body, "")
    return found if clear else None


def changes(step: str, old: Tests, new: Tests) -> list[Proposal]:
    """Each older test that is no longer as it was, as something to ask the owner about."""
    found = []
    for path, content in old.items():
        if is_setting(path):
            continue
        was, now = _tests(content), _tests(new.get(path, b""))
        if was is None or now is None:
            continue
        for name, test in was.items():
            source = now[name].source if name in now else ""
            if source.rstrip() != test.source.rstrip():
                found.append(
                    Proposal(
                        about="older test", step=step, name=f"{path}::{name}",
                        old=test.source, new=source,
                    )
                )  # fmt: skip
    return found


def changed_settings(step: str, old: Tests, new: Tests) -> list[Proposal]:
    """Each file that steers the tests, if the work adds, changes or removes what it says."""
    return [
        Proposal(
            about="test settings", step=step, name=path,
            old=old.get(path, b"").decode(errors="replace"),
            new=new.get(path, b"").decode(errors="replace"),
        )
        for path in sorted({*old, *new})
        if is_setting(path) and settings(path, old.get(path)) != settings(path, new.get(path))
    ]  # fmt: skip


def put_in(tests: Tests, allowed: Sequence[Proposal]) -> tuple[dict[str, bytes], tuple[str, ...]]:
    """The tests with each allowed change, and which of them fitted.

    One fits only if the test is still exactly as the owner saw it.
    """
    found, fitted = dict(tests), []
    for change in allowed:
        if change.about == "test settings":
            if found.get(change.name, b"").decode(errors="replace") == change.old:
                found[change.name] = change.new.encode()
                if not change.new:
                    del found[change.name]
                fitted.append(change.digest())
            continue
        path, _, name = change.name.partition("::")
        test = (_tests(found.get(path, b"")) or {}).get(name)
        if test is None or test.source != change.old:
            continue
        lines = found[path].decode().splitlines(keepends=True)
        indent = lines[test.first][: len(lines[test.first]) - len(lines[test.first].lstrip())]
        # A class may not be left empty.
        source = (change.new or f"{indent}pass").rstrip("\n") + "\n"
        text = "".join([*lines[: test.first], source, *lines[test.last :]])
        found[path] = text.encode()
        fitted.append(change.digest())
    return found, tuple(fitted)
