"""Looks at a command before a person is asked to run it, without running any of it.

A command handed over unchecked can fail on something a glance would have shown: a program that is
not installed, a module the interpreter lacks, a script or folder that is not there. This finds
those. It cannot tell whether the command does what was meant.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path

# Separators after which a new command starts.
_JOINS = {"&&", "||", ";", "|", "&"}
# Words that come before the program they run.
_WRAPPERS = {"sudo", "nice", "nohup", "time", "env", "exec", "command"}
_PYTHONS = ("python", "python3", "pypy3")
# Built into the shell, so there is no program to find.
_BUILTINS = {
    "set", "export", "unset", "source", ".", "alias", "read", "wait", "trap", "ulimit", "umask",
    "shopt", "pushd", "popd", "exit", "return", "true", "false", "test", "[", "echo", "printf",
}  # fmt: skip


def _commands(text: str) -> Iterator[list[str]]:
    lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|")
    lexer.whitespace_split = True
    words: list[str] = []
    for word in lexer:
        if word in _JOINS:
            if words:
                yield words
            words = []
        else:
            words.append(word)
    if words:
        yield words


def _program(words: Sequence[str]) -> tuple[str, list[str]]:
    rest = list(words)
    while rest and (rest[0] in _WRAPPERS or ("=" in rest[0] and not rest[0].startswith("="))):
        word = rest.pop(0)
        while word in ("nice", "sudo") and rest and rest[0].startswith("-"):
            rest.pop(0)  # Their own options, such as "nice -n 10".
            if word == "nice" and rest and rest[0].isdigit():
                rest.pop(0)
    return (rest[0], rest[1:]) if rest else ("", [])


def _found(program: str, here: Path) -> str | None:
    if "/" in program:
        path = Path(os.path.expanduser(program))
        path = path if path.is_absolute() else here / path
        return str(path) if path.is_file() and os.access(path, os.X_OK) else None
    return shutil.which(program)


def _has_module(python: str, module: str, here: Path) -> bool:
    spec = f"import importlib.util, sys; sys.exit(importlib.util.find_spec({module!r}) is None)"
    try:
        done = subprocess.run(  # noqa: S603 - the interpreter was found on this machine
            [python, "-c", spec], cwd=here, capture_output=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def _is_python(program: str) -> bool:
    name = Path(program).name
    return name in _PYTHONS or name.startswith("python3.")


def problems(text: str, here: Path) -> list[str]:
    """What would stop the command, run in folder `here`. Empty if nothing was found."""
    try:
        commands = list(_commands(text))
    except ValueError as error:
        return [f"cannot be read: {error}"]
    found: list[str] = []
    for words in commands:
        program, args = _program(words)
        if not program:
            continue
        if program == "cd":
            target = Path(os.path.expanduser(args[0])) if args else Path.home()
            here = target if target.is_absolute() else here / target
            if not here.is_dir():
                found.append(f"cd: there is no folder {here}")
                break  # Nothing after this can be judged from the right place.
            continue
        if program in _BUILTINS:
            continue
        path = _found(program, here)
        if path is None:
            found.append(f"{program}: not installed, or not found from {here}")
            continue
        if _is_python(program) and args:
            if args[0] == "-m" and len(args) > 1 and not _has_module(path, args[1], here):
                found.append(f"{program} has no module {args[1]}")
            elif not args[0].startswith("-") and not (here / args[0]).is_file():
                found.append(f"{program}: there is no script {args[0]} in {here}")
    if len(commands) > 1 and not any(join in text for join in ("&&", "||", "set -e")):
        found.append("the steps are not joined with &&, so a failure would not stop the rest")
    return found
