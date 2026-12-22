"""Which single commands an agent may run.

A command is taken apart into its words before any rule looks at it, and a rule matches words and
never the raw text. So "make test && git push" cannot pass as a make command. Whatever could hide
a second command, or depends on what a shell makes of it, is refused.

What an allowed command does is another matter: `python3 x.py` runs whatever the agent wrote into
that file. The container without a network is what holds that back, and these rules are not.
"""

from __future__ import annotations

import shlex
from collections.abc import Sequence
from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from typing import Any

from facilitator.agents.base import ToolCall

ANY_MORE = "..."  # As the last word of a rule: any further words.
# Programs that run what they are given as another command.
WRAPPERS = frozenset(
    "sh bash dash zsh ksh fish env xargs eval exec source . sudo su nohup nice timeout time "
    "command builtin setsid stdbuf watch parallel busybox".split()
)
# Outside of quotes, each of these means something to a shell.
_SPECIAL = frozenset(";&|<>()`$\n\r#*?[]{}~!")
_SPECIAL_IN_QUOTES = frozenset("`$!")


class Refused(ValueError):
    """Why a command cannot be judged, or is not allowed."""


def words(text: str) -> list[str]:
    """The program and its arguments, if it is one plain command."""
    quote, escaped = "", False
    for sign in text:
        if escaped:
            escaped = False
        elif sign == "\\" and quote != "'":
            escaped = True
        elif quote:
            if sign == quote:
                quote = ""
            elif quote == '"' and sign in _SPECIAL_IN_QUOTES:
                raise Refused(f"{sign!r} means something to the shell, even in double quotes")
        elif sign in "'\"":
            quote = sign
        elif sign in _SPECIAL:
            raise Refused(f"only one plain command at a time, without {sign!r}")
    try:
        found = shlex.split(text)
    except ValueError as error:
        raise Refused(f"cannot be read: {error}") from error
    if not found:
        raise Refused("there is no command")
    if "=" in found[0]:
        raise Refused("no settings in front of a command")
    if PurePosixPath(found[0]).name in WRAPPERS:
        raise Refused(f"{found[0]} runs other commands")
    return found


def given(call: ToolCall) -> str:
    """The command that an agent asks to run, from its input and never from its title."""
    raw: Any = call.raw_input
    command = raw.get("command") if isinstance(raw, dict) else None
    if isinstance(raw, dict) and raw.get("run_in_background"):
        raise Refused("nothing may run in the background")
    if isinstance(command, list) and all(isinstance(one, str) for one in command):
        # Codex always hands its command to a shell itself. What is inside is what counts.
        if len(command) == 3 and PurePosixPath(command[0]).name in ("sh", "bash"):
            if command[1] in ("-c", "-lc"):
                return str(command[2])
        return shlex.join(command)
    if not isinstance(command, str):
        raise Refused("it does not say which command")
    return command


def _fits(rule: Sequence[str], command: Sequence[str]) -> bool:
    if rule[-1] == ANY_MORE:
        rule, command = rule[:-1], [*command[: len(rule) - 1]]
    return len(rule) == len(command) and all(map(fnmatchcase, command, rule))


def refusal(call: ToolCall, rules: Sequence[Sequence[str]]) -> str:
    """Why the agent may not run this, or nothing if it may."""
    try:
        command = words(given(call))
    except Refused as error:
        return str(error)
    if any(_fits(rule, command) for rule in rules):
        return ""
    return f"{command[0]} is not allowed like this"
