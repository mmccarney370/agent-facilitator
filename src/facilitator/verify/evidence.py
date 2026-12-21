"""Gathers evidence about a worker's changes without trusting the worker.

Everything runs on a copy of the work, in a container with no network.
"""

from __future__ import annotations

import asyncio
import difflib
import json
import secrets
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Literal

from facilitator.workspace.sandbox import Sandbox
from facilitator.workspace.snapshots import replace_contents

Files = Mapping[str, str]
Outcome = Literal["passed", "failed", "invalid"]


@dataclass(frozen=True)
class CheckResult:
    name: str
    outcome: Outcome
    detail: str = ""


@dataclass(frozen=True)
class RequirementCheck:
    """A piece of Python that raises if the requirement with this id is not met."""

    requirement: str
    code: str


def diff(before: Files, after: Files) -> str:
    parts: list[str] = []
    for name in sorted({*before, *after}):
        old, new = before.get(name, ""), after.get(name, "")
        parts += difflib.unified_diff(
            old.splitlines(keepends=True), new.splitlines(keepends=True), f"a/{name}", f"b/{name}"
        )
    return "".join(parts)


# Runs inside the container, with the checks and a secret word on standard input. Each check
# gets its own process. It passes only if it runs to its last line and prints the secret, so
# work that exits early with success is not taken for a pass.
_RUNNER = r"""
import json, subprocess, sys
job = json.load(sys.stdin)
CHILD = '''
import sys, traceback
def raises(expected, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except expected:
        return
    raise AssertionError(f"{expected} was not raised")
source, secret = sys.stdin.read().split("\\0")
sys.path.insert(0, "/workspace")
scope = {"__name__": "check", "raises": raises}
try:
    exec(compile(source, "<check>", "exec"), scope)
except BaseException as error:
    frames = traceback.extract_tb(error.__traceback__)
    # Is the check itself broken, rather than the work?
    if isinstance(error, SyntaxError):
        own = error.filename == "<check>"
    elif isinstance(error, ModuleNotFoundError):
        own = error.name == "pytest"
    else:
        own = isinstance(error, NameError) and frames[-1].filename == "<check>"
    print("INVALID" if own else "FAILED", type(error).__name__, error, file=sys.stderr)
    sys.exit(3 if own else 1)
print(secret)
'''
results = []
for source in job["checks"]:
    try:
        done = subprocess.run([sys.executable, "-P", "-c", CHILD], input=source + "\0" + job["secret"],
                              capture_output=True, text=True, timeout=job["seconds"])
        ok = done.returncode == 0 and job["secret"] in done.stdout
        outcome = "passed" if ok else "invalid" if done.returncode == 3 else "failed"
        detail = "" if ok else (done.stderr.strip().splitlines() or ["stopped early"])[-1]
    except subprocess.TimeoutExpired:
        outcome, detail = "failed", "timed out"
    results.append([outcome, detail[:300]])
print(job["secret"] + json.dumps(results))
"""  # noqa: E501


async def _run(
    files: Files | Path, argv: Sequence[str], stdin: str, limit: float, base: Sandbox | None = None
) -> tuple[int, str]:
    """`base` holds what the project needs to run. Its own folder is replaced by a copy."""
    with tempfile.TemporaryDirectory(prefix="facilitator-verify-") as temp:
        if isinstance(files, Path):
            replace_contents(files, Path(temp))
            files = {}
        for name, content in files.items():
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError(f"path leaves the project: {name}")
            target = Path(temp, path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)  # noqa: ASYNC240 - small local files
        sandbox = replace(base, clone=Path(temp)) if base else Sandbox(Path(temp))
        command = sandbox.command(argv, {})
        process = await asyncio.create_subprocess_exec(
            *command.argv,
            env=dict(command.env),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(stdin.encode()), limit)
        except TimeoutError:
            return -1, "timed out"
        finally:
            if command.cleanup is not None:
                await command.cleanup()
        return process.returncode or 0, output.decode(errors="replace")


# Each line is run in its own process, on code from before the work.
_WATCHER = r"""
import json, subprocess, sys
job = json.load(sys.stdin)
CHILD = '''
import contextlib, io, sys
setup, line, secret = sys.stdin.read().split("\\0")
sys.path.insert(0, "/workspace")
scope = {"__name__": "look"}
try:
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(setup, "<setup>", "exec"), scope)
        found = repr(eval(compile(line.strip(), "<line>", "eval"), scope))
except BaseException as error:
    found = f"raises {type(error).__name__}: {error}"
print(secret + found)
'''
found = []
for setup, line in job["lines"]:
    try:
        done = subprocess.run([sys.executable, "-P", "-c", CHILD], capture_output=True, text=True,
                              input="\0".join([setup, line, job["secret"]]), timeout=job["seconds"])
        _, ran, text = done.stdout.partition(job["secret"])
        found.append(text.strip()[:500] if ran else None)
    except subprocess.TimeoutExpired:
        found.append(None)
print(job["secret"] + json.dumps(found))
"""


async def run_lines(
    files: Files | Path,
    lines: Sequence[tuple[str, str]],
    limit: float = 60,
    *,
    base: Sandbox | None = None,
    seconds: float = 10,  # For each line.
) -> list[str | None]:
    """What each expression gives after its setup, or None if that could not be found out."""
    if not lines:
        return []
    secret = secrets.token_hex(16)
    job = json.dumps({"secret": secret, "seconds": seconds, "lines": list(lines)})
    _, output = await _run(files, ["python3", "-I", "-c", _WATCHER], job, limit, base)
    _, ran, answer = output.rpartition(secret)
    return json.loads(answer) if ran else [None] * len(lines)


async def run_configured_checks(
    files: Files, commands: Mapping[str, Sequence[str]], limit: float = 120
) -> list[CheckResult]:
    """Run the project's own checks. They come from config, never from the worker."""
    results = []
    for name, argv in commands.items():
        code, output = await _run(files, argv, "", limit)
        results.append(CheckResult(name, "failed" if code else "passed", output[-500:]))
    return results


async def run_requirement_checks(
    files: Files | Path,
    checks: Sequence[RequirementCheck],
    limit: float = 180,
    *,
    base: Sandbox | None = None,
    seconds: float = 10,  # For each check.
) -> list[CheckResult]:
    if not checks:
        return []
    secret = secrets.token_hex(16)
    job = json.dumps(
        {"secret": secret, "seconds": seconds, "checks": [check.code for check in checks]}
    )
    _, output = await _run(files, ["python3", "-I", "-c", _RUNNER], job, limit, base)
    _, found, answer = output.rpartition(secret)
    if not found:
        return [CheckResult(check.requirement, "failed", output[-300:]) for check in checks]
    rows = json.loads(answer)
    return [
        CheckResult(check.requirement, outcome, detail)
        for check, (outcome, detail) in zip(checks, rows, strict=True)
    ]
