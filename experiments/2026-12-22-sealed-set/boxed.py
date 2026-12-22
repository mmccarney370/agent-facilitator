"""Runs Python for an author in our own container: only their folder is there, and no network.

    box FILE.py ARGUMENTS...     # or `box -` with the code on standard input

`authors.py` puts a small script named `box` outside of the author's folder, which starts this with
that folder as the first argument.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

from facilitator.agents.process import AgentCommand
from facilitator.workspace.sandbox import WORKSPACE, Sandbox

SECONDS = 90


async def clean(command: AgentCommand) -> None:
    if command.cleanup is not None:
        await command.cleanup()


def main(folder: Path, args: list[str]) -> int:
    here = Path.cwd().resolve()
    if not here.is_relative_to(folder):
        print("run this from inside your folder", file=sys.stderr)
        return 2
    inside = f"{WORKSPACE}/{here.relative_to(folder)}"
    given = [arg.replace(str(folder), WORKSPACE) for arg in args]
    # The limit is in the container too, so that nothing stays behind if this is killed.
    argv = ["timeout", "-k", "2", str(SECONDS), "env", "-C", inside, "python3", *given]
    command = Sandbox(folder).command(
        argv, {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1"}
    )
    try:
        return subprocess.run(command.argv, env=dict(command.env), timeout=SECONDS + 15).returncode
    except subprocess.TimeoutExpired:
        return 124
    finally:
        asyncio.run(clean(command))


if __name__ == "__main__":
    os.umask(0o022)
    raise SystemExit(main(Path(sys.argv[1]).resolve(), sys.argv[2:]))
