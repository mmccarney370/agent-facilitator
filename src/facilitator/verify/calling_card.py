"""Shows how a project's code is called: its signatures, imports, and calls made by its tests.

Plain code builds it, so nothing on it is a guess. Models that write checks often go wrong by
calling the code in a way that it does not support.
"""

from __future__ import annotations

import ast
from pathlib import PurePosixPath

from facilitator.verify.evidence import Files

_CALLS_SHOWN = 3
_Function = ast.FunctionDef | ast.AsyncFunctionDef


def _is_test(name: str) -> bool:
    path = PurePosixPath(name)
    return path.name.startswith("test_") or path.stem.endswith("_test") or "tests" in path.parts


def _module(name: str) -> str:
    parts = PurePosixPath(name).with_suffix("").parts
    parts = parts[1:] if parts[0] == "src" else parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _is_public(name: str) -> bool:
    return not name.startswith("_") or (name.startswith("__") and name.endswith("__"))


def _signature(node: _Function) -> str:
    start = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    marks = "".join(f"@{ast.unparse(mark)} " for mark in node.decorator_list)
    return f"{marks}{start} {node.name}({ast.unparse(node.args)}){returns}"


def _calls(tests: list[ast.Module], module: str) -> dict[str, list[str]]:
    """The calls in tests that import the module, by the last part of the name they call."""
    found: dict[str, list[str]] = {}
    for tree in tests:
        nodes = list(ast.walk(tree))
        # What the test calls a thing may differ from its real name.
        real: dict[str, str] = {}
        uses = False
        for node in nodes:
            if isinstance(node, ast.ImportFrom) and node.module == module:
                uses = True
                real |= {alias.asname or alias.name: alias.name for alias in node.names}
            elif isinstance(node, ast.Import):
                uses |= any(alias.name == module for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                uses |= any(f"{node.module}.{alias.name}" == module for alias in node.names)
        if not uses:
            continue
        for node in nodes:
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Name) and node.func.id in real:
                name = real[node.func.id]
            elif isinstance(node.func, ast.Attribute):
                name = node.func.attr
            else:
                continue
            text = ast.unparse(node)
            if text not in found.setdefault(name, []):
                found[name].append(text)
    return found


def calling_card(files: Files) -> str:
    """Files that are not valid Python are left out."""
    trees: dict[str, ast.Module] = {}
    for name, text in files.items():
        if name.endswith(".py"):
            try:
                trees[name] = ast.parse(text)
            except SyntaxError:
                continue
    tests = [tree for name, tree in trees.items() if _is_test(name)]
    sections = []
    for name, tree in trees.items():
        if _is_test(name) or not _module(name):
            continue
        calls = _calls(tests, _module(name))
        lines: list[str] = []

        def add(
            node: _Function,
            indent: str,
            lines: list[str] = lines,
            calls: dict[str, list[str]] = calls,
        ) -> None:
            lines.append(indent + _signature(node))
            shown = calls.get(node.name, [])[:_CALLS_SHOWN]
            lines.extend(f"{indent}    called in the tests as: {call}" for call in shown)

        for node in tree.body:
            if isinstance(node, _Function) and _is_public(node.name):
                add(node, "")
            elif isinstance(node, ast.ClassDef) and _is_public(node.name):
                bases = ", ".join(ast.unparse(base) for base in node.bases)
                marks = "".join(f"@{ast.unparse(mark)} " for mark in node.decorator_list)
                lines.append(
                    f"{marks}class {node.name}({bases})" if bases else f"{marks}class {node.name}"
                )
                for call in calls.get(node.name, [])[:_CALLS_SHOWN]:
                    lines.append(f"    created in the tests as: {call}")
                for item in node.body:
                    if isinstance(item, _Function) and _is_public(item.name):
                        add(item, "    ")
                    elif isinstance(item, ast.AnnAssign):
                        lines.append(f"    {ast.unparse(item)}")
        if lines:
            imports = [
                ast.unparse(n) for n in tree.body if isinstance(n, ast.Import | ast.ImportFrom)
            ]
            head = [f"{name}, imported as: {_module(name)}"]
            head += [f"it imports: {'; '.join(imports)}"] if imports else []
            sections.append("\n".join([*head, *lines]))
    return "\n\n".join(sections)
