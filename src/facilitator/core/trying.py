"""Lets the owner try what a step built, in a container of its own.

What an agent wrote would run with the owner's rights if they started it themselves. Here it gets a
copy of the files as the step left them, in a folder that is deleted afterwards. It has no network
and sees no other file of this computer. So it can't sign anything either.

The page only opens a window for it. It never runs the program, and never shows what it prints.
"""

from __future__ import annotations

import contextlib
import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from pathlib import Path

from facilitator.core.build import Build
from facilitator.workspace.sandbox import Sandbox, docker_env
from facilitator.workspace.snapshots import all_files

LONGEST = 100_000  # Characters of a change that are shown.
MOST_WAYS = 5
_STARTS = re.compile(r"""^if\s+__name__\s*==\s*['"]__main__['"]""", re.MULTILINE)
_NOT_THE_PROGRAM = re.compile(
    r"(^|/)(tests?|conftest\.py|setup\.py|test_[^/]*|[^/]*_test\.py)(/|$)"
)
# How to open a window with a program in it: the terminals that we know, and their own words for it.
TERMINALS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("gnome-terminal", ("--",)),
    ("ptyxis", ("--",)),
    ("konsole", ("-e",)),
    ("xfce4-terminal", ("-x",)),
    ("mate-terminal", ("-x",)),
    ("kitty", ()),
    ("alacritty", ("-e",)),
    ("x-terminal-emulator", ("-e",)),
    ("xterm", ("-e",)),
)
# The first program gets Ctrl+C, and the shell around it stays. It takes no settings of the files.
_INSIDE = """trap : INT
{first}
export PS1="trying> "
exec bash --noprofile --norc -i
"""


def step_named(build: Build, said: str) -> str:
    """The step that the owner means. A step's name is no number, so "3" is short for "S3"."""
    built = build.standing().built
    for id in (said, said.upper(), f"S{said}"):
        if id in built:
            return id
    if not built:
        raise ValueError("No step is built yet, so there is nothing to try.")
    raise ValueError(f"{said} isn't built as it stands in the plan now. Built: {', '.join(built)}")


def commit_of(build: Build, step: str) -> str:
    """The files that the verdict on this step is about. If a step before it changed since then, it
    was looked at again, on the files as they are now."""
    verdict = build.verdicts().get(step)
    if verdict and verdict.again:
        return build.snapshots.head()
    return build.standing().built[step].commit.name


def ways(folder: Path) -> list[str]:
    """How the program in these files may be started. The shortest path first."""
    found = list[tuple[int, str]]()
    for path in all_files(folder):
        name, whole = path.as_posix(), folder / path
        if path.suffix != ".py" or _NOT_THE_PROGRAM.search(name) or not name.isprintable():
            continue
        if whole.is_symlink() or whole.stat().st_size > 1_000_000:
            continue
        above = path.parent.parts
        if path.name == "__main__.py" and above:
            lead = "PYTHONPATH=src " if above[0] == "src" and len(above) > 1 else ""
            module = ".".join(above[1:] if lead else above)
            found.append((len(above) - 1, f"{lead}python3 -m {shlex.quote(module)}"))
        elif _STARTS.search(whole.read_text("utf-8", errors="replace")):
            found.append((len(above), f"python3 {shlex.quote(name)}"))
    return [how for _, how in sorted(found)]


def inside(folder: Path, base: Sandbox, name: str, first: str) -> list[str]:
    """The command that opens the container: the agent's locks, with a terminal and no way out."""
    box = replace(base, clone=folder, proxy_dir=None, locked=())
    args = box.run_args(name, ["-c", _INSIDE.format(first=first or ":")], {})
    at = args.index("--interactive") + 1
    return [*args[:at], "--tty", "--entrypoint", "bash", *args[at:]]


def greeting(step: str, goal: str, how: Sequence[str]) -> list[str]:
    lines = [
        f"--- {step}: {goal} ---",
        "This is a copy of the files as this step left them. The program has no network and sees "
        "none of your own files.",
        "What it saves is gone when you close this. Nothing of it counts as your judgement.",
    ]
    if len(how) == 1:
        lines.append(f"It starts now. To start it again: {how[0]}")
    elif how:
        lines += ["To start it, type one of these:", *(f"  {one}" for one in how[:MOST_WAYS])]
    else:
        lines.append(
            "We found no program in it that starts by itself. To try its functions, type: python3"
        )
    return [*lines, "To close it: exit", ""]


@contextlib.contextmanager
def _terminal_kept() -> Iterator[None]:
    """The program writes to the owner's terminal. Afterwards it is as before, and nothing that was
    typed or answered meanwhile lands in the owner's own shell."""
    try:
        before = termios.tcgetattr(0)
    except termios.error:  # No terminal. Then there is nothing to put back.
        yield
        return
    try:
        yield
    finally:
        with contextlib.suppress(termios.error):  # The window is gone.
            termios.tcsetattr(0, termios.TCSAFLUSH, before)


def _ended(number: int, _: object) -> None:
    raise SystemExit(128 + number)


def try_step(build: Build, base: Sandbox, said: str, say: Callable[[str], object] = print) -> int:
    """Until the owner closes it. Nothing in the project changes by it."""
    step = step_named(build, said)
    goal = build.plan().named()[step].goal.splitlines()[0]
    name = f"facilitator-try-{secrets.token_hex(6)}"
    # Closing the window must not leave a container or a copy behind.
    old = {one: signal.signal(one, _ended) for one in (signal.SIGHUP, signal.SIGTERM)}
    try:
        with tempfile.TemporaryDirectory(
            prefix="facilitator-try-", ignore_cleanup_errors=True
        ) as temp:
            folder = Path(temp, "files")
            build.snapshots.write_tree(commit_of(build, step), folder)
            how = ways(folder)
            args = inside(folder, base, name, how[0] if len(how) == 1 else "")
            for line in greeting(step, goal, how):
                say(line)
            try:
                with _terminal_kept():
                    code = subprocess.run(args, env=docker_env(), check=False).returncode  # noqa: S603
            finally:
                # Also if the owner detached from it with the keys that docker has for that.
                subprocess.run(  # noqa: S603
                    ["docker", "rm", "--force", name],  # noqa: S607
                    env=docker_env(), check=False, capture_output=True,
                )  # fmt: skip
    finally:
        for one, before in old.items():
            signal.signal(one, before)
    if code == 125:  # Docker's own number for "the container did not start".
        raise RuntimeError("The container did not start, so nothing was tried.")
    say("Closed. The copy is deleted.")
    return 0


def words(project: Path, step: str) -> list[str]:
    return ["facilitator", "try", step, str(project)]


def open_window(project: Path, step: str) -> bool:
    """A terminal of its own, with `facilitator try` in it. False if none could be opened."""
    # Some terminals run as one program for all windows, and wouldn't pass these on.
    kept = [f"{one}={os.environ[one]}" for one in ("FACILITATOR_HOME", "PYTHONPATH")
            if one in os.environ]  # fmt: skip
    ours = ["env", *kept, sys.executable, "-m", "facilitator.cli", "try", step, str(project),
            "--wait"]  # fmt: skip
    for program, more in TERMINALS:
        if (path := shutil.which(program)) is None:
            continue
        try:
            window = subprocess.Popen(  # noqa: S603
                [path, *more, *ours], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, start_new_session=True,
            )  # fmt: skip
            if window.wait(timeout=3) == 0:
                return True
        except subprocess.TimeoutExpired:
            return True  # It is open, and ends with its window.
        except OSError:
            continue
    return False


def changed(build: Build, step: str) -> str:
    """What a step changed in the files, without what our own history says about it."""
    row = build.standing().built.get(step)
    if row is None:
        raise ValueError(f"{step} isn't built as it stands in the plan now")
    where = build.folder / "record" / "record.git"
    done = subprocess.run(  # noqa: S603
        ["git", f"--git-dir={where}", "show", "--format=", "--no-color", "--no-ext-diff",  # noqa: S607
         "--no-textconv", row.commit.name],
        env={"PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1",
             "GIT_CONFIG_GLOBAL": os.devnull},
        capture_output=True, check=False,
    )  # fmt: skip
    if done.returncode:
        raise RuntimeError("the change can't be read from the project's history")
    text = done.stdout.decode("utf-8", errors="replace").strip("\n")
    if len(text) > LONGEST:
        left = len(text) - LONGEST
        text = f"{text[:LONGEST]}\n\nIt goes on for {left:,} more characters. All of it, in the "
        text += f"terminal: {build.change(step)}"
    return text or "It changed no file."
