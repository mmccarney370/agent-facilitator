"""Second solutions as they are kept, and the comparison with them at a stop and in a full pass.

A second solution was written on top of the files from before its step. When later steps have
changed files that it builds on, a difference says nothing about the work any more, and agreeing
says nothing either. Then there is no second opinion. What it builds on is worked out from its
imports, and in doubt it is everything.
"""

from __future__ import annotations

import ast
import asyncio
import json
import re
from collections.abc import Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from pathlib import Path, PurePosixPath

from facilitator.verify import trials
from facilitator.verify.second import question
from facilitator.verify.step import Step, digest
from facilitator.verify.stop import Second
from facilitator.workspace.sandbox import Sandbox
from facilitator.workspace.snapshots import changed_files

# Code that can load a module by a name that is worked out while it runs.
_LOADS = re.compile(r"\b(importlib|__import__|runpy|pkgutil|exec|eval|execfile)\b")
# Code that can read a file of the project which is not a module.
_READS = re.compile(
    r"\b(open|read_text|read_bytes|fdopen|glob|rglob|iterdir|listdir|scandir|walk|resources"
    r"|get_data|connect|fileinput|loadtxt|subprocess|system|popen|Popen)\b"
)


def texts(folder: Path) -> dict[str, str]:
    """Every file that is text."""
    found = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and not path.is_symlink():
            try:
                found[str(path.relative_to(folder))] = path.read_text()
            except UnicodeDecodeError:
                continue
    return found


def pack(before: Mapping[str, str], solution: Mapping[str, str]) -> tuple[str, dict[str, str]]:
    """The name of a solution, and the texts to keep. The files before it are kept only once."""
    base = json.dumps(dict(sorted(before.items())))
    wrote = {name: text for name, text in sorted(solution.items()) if before.get(name) != text}
    text = json.dumps({"base": digest(base), "wrote": wrote})
    return digest(text), {digest(base): base, digest(text): text}


def base_of(text: str) -> str:
    """The name of the text with the files that a kept solution builds on."""
    return str(json.loads(text)["base"])


def unpack(name: str, kept: Mapping[str, str]) -> tuple[dict[str, str], set[str]]:
    """All files of a kept solution, and the names of those that it wrote itself."""
    one = json.loads(kept[name])
    return json.loads(kept[one["base"]]) | one["wrote"], set(one["wrote"])


def _imported(code: str, package: Sequence[str]) -> set[str]:
    """The modules that some code imports, as paths. `package` is the folder that it is in."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Import):
            found |= {one.name.replace(".", "/") for one in node.names}
        elif isinstance(node, ast.ImportFrom):
            up = list(package[: len(package) - node.level + 1]) if node.level else []
            whole = "/".join([*up, *(node.module or "").split(".")]).strip("/")
            found |= {whole, *(f"{whole}/{one.name}".strip("/") for one in node.names)}
    return found - {""}


def builds_on(files: Mapping[str, str], scripts: Sequence[str]) -> set[str] | None:
    """The project's modules that the scripts load, one through the other. None: any file at all.

    A module counts if its path ends like the import, so that a "src" folder does not hide it.
    """
    modules = {
        str(PurePosixPath(name).with_suffix("")).removesuffix("/__init__"): name
        for name in files
        if name.endswith(".py")
    }
    found: set[str] = set()
    waiting = [("", code) for code in scripts]
    while waiting:
        name, code = waiting.pop()
        if _LOADS.search(code):
            return None
        try:
            wanted = _imported(code, PurePosixPath(name).parent.parts if name else ())
        except (SyntaxError, ValueError):
            return None
        # Loading a module also runs the packages that it is in.
        wanted |= {str(up) for one in wanted for up in PurePosixPath(one).parents} - {"."}
        for module, path in modules.items():
            if path not in found and any(
                module == one or module.endswith(f"/{one}") for one in wanted
            ):
                found.add(path)
                waiting.append((path, files[path]))
    return found


def changed_below(
    files: Mapping[str, str], wrote: set[str], scripts: Sequence[str], then: Path, now: Path
) -> list[str]:
    """What a solution builds on and later steps changed: files that it did not write itself."""
    changed = {str(path) for path in changed_files(then, now)} - wrote
    modules = builds_on(files, scripts)
    if modules is None:
        return sorted(changed)
    reads = any(_READS.search(code) for code in [*scripts, *(files[name] for name in modules)])
    return sorted(
        name for name in changed if name in modules or (reads and not name.endswith(".py"))
    )


def _numbers(step: Step, solutions: Sequence[Mapping[str, str]]) -> list[float]:
    codes = []
    for files in solutions:
        for name, code in files.items():
            if name.endswith(".py") and name in step.brief():
                try:
                    ast.parse(code)
                except (SyntaxError, ValueError):
                    continue
                codes.append(code)
    return trials.numbers_in(step.brief(), codes)


async def compare(
    step: Step,
    solutions: Sequence[str],
    scripts: Sequence[str],
    kept: Mapping[str, str],
    work: Path,
    *,
    cases: int,
    then: Path | None = None,  # The work when it was committed, if later steps came after it.
    gate: AbstractAsyncContextManager[object],
    base: Sandbox | None = None,
) -> Second:
    """What the kept solutions say about the work. The same code runs at a stop and at the end."""

    def nothing(why: str) -> Second:
        return Second(
            state="no second opinion", why=why, solutions=tuple(solutions), trials=tuple(scripts),
            cases=cases,
        )  # fmt: skip

    if not scripts:
        return nothing("no script that makes up cases could be used")
    if len(solutions) < 2:
        return nothing(trials.Opinion(len(solutions)).why)
    codes = [kept[name] for name in scripts]
    unpacked = [unpack(name, kept) for name in solutions]
    if then is not None:
        below = {
            name
            for files, wrote in unpacked
            for name in changed_below(files, wrote, codes, then, work)
        }
        if below:
            return nothing(f"later steps changed what they build on: {', '.join(sorted(below))}")
    numbers = _numbers(step, [files for files, _ in unpacked])

    async def run(files: Mapping[str, str]) -> trials.Runs:
        async with gate:
            return await trials.run_trials(files, codes, numbers, seeds=cases, base=base)

    others = await asyncio.gather(*(run(files) for files, _ in unpacked))
    async with gate:
        found, _ = await trials.judge(texts(work), codes, numbers, others, seeds=cases, base=base)
    if found.state == "differs":
        return nothing("").model_copy(update={"state": "differs", "why": question(found.cases[0])})
    if found.state == "agrees":
        return nothing("").model_copy(update={"state": "agrees"})
    return nothing(found.why)
