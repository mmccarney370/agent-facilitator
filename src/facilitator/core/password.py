"""An option of the owner: a whole plan, and money, need the password of their computer.

- **The system asks, and not we.** It opens a window of its own, as it does when software is
  installed. We only hear yes or no, so no part of this tool ever sees the password.
- **Without a clear yes, nothing is signed.** That includes a system that can't ask, and one that
  would say yes without asking.
- **It needs one file in a folder of the system,** with the three questions. Only the owner can
  put it there, after they have read it.
- **What it can't stop:** a program with the owner's rights that writes into our files itself, or
  one that has read the password. `docs/interface.md` says so to the owner.
"""

from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path
from typing import Literal

from facilitator.core.setup import home

What = Literal["plan", "money", "option"]
NAME = "io.github.mmccarney370.agent-facilitator"
ACTIONS: dict[What, str] = {
    "plan": f"{NAME}.sign-plan",
    "money": f"{NAME}.allow-money",
    "option": f"{NAME}.change-option",
}
POLICY = Path(__file__).with_name(f"{NAME}.policy")  # What the owner reads.
INSTALLED = Path("/usr/share/polkit-1/actions") / POLICY.name  # Where the system reads it.
PKCHECK = Path("/usr/bin/pkcheck")
YES, NO, WOULD_ASK, CLOSED = 0, 1, 2, 3  # What it answers, see `man pkcheck`.
SOON = 10.0  # Seconds for an answer without a window.
SAID = {
    NO: "Your system said no. Perhaps the password wasn't right, or you are not logged in at this "
    "computer itself.",
    WOULD_ASK: "Your system couldn't open its window for the password.",
    CLOSED: "You closed the window for the password.",
}
NOTHING = "So nothing was signed or changed."


class NotConfirmed(ValueError):
    """There is no yes from the system. The text is for the owner."""


def switch() -> Path:
    """The option is on as long as this file is there."""
    return home() / "ask-for-my-password"


def on() -> bool:
    return os.path.lexists(switch())


def install() -> str:
    """The one command with which the owner puts the file in its place."""
    return shlex.join(["sudo", "install", "-m", "644", str(POLICY), str(INSTALLED)])


def cant_ask() -> str:
    """Why the system can't ask, for the owner. Empty if it can."""
    if not PKCHECK.exists():
        return "This computer has no polkit, the part of the system that asks for a password."
    try:
        same = INSTALLED.read_bytes() == POLICY.read_bytes()
    except FileNotFoundError:
        return "The file with the questions isn't in the system's folder yet."
    return (
        "" if same else "The file in the system's folder isn't the one that belongs to this tool."
    )


def confirm(what: What) -> None:
    """Returns only if the option is off, or after a yes from the system."""
    if on():
        ask(what)


def ask(what: What) -> None:
    """Opens the system's window, and waits as long as the owner needs."""
    if why := cant_ask():
        raise NotConfirmed(f"{why} {NOTHING} To see what is missing: facilitator password")
    # Asked without a window first. A yes here would mean that nobody has to type anything.
    if (quietly := _answer(what, window=False)) != WOULD_ASK:
        unasked = "Your system would say yes without asking for your password."
        why = unasked if quietly == YES else SAID.get(quietly, SAID[WOULD_ASK])
        raise NotConfirmed(f"{why} {NOTHING}")
    if (said := _answer(what, window=True)) != YES:
        raise NotConfirmed(f"{SAID.get(said, SAID[WOULD_ASK])} {NOTHING}")


def _answer(what: What, *, window: bool) -> int:
    """It is told which question to ask and for which program, and nothing else."""
    # The number alone could belong to another program by now. With its start it can't.
    begun = Path("/proc/self/stat").read_text().rpartition(")")[2].split()[19]
    words = ["--action-id", ACTIONS[what], "--process", f"{os.getpid()},{begun},{os.getuid()}"]
    words += ["--allow-user-interaction"] if window else []
    try:
        # Without our variables: one of them could lead to another program than the system's.
        done = subprocess.run(  # noqa: S603 - a fixed program with fixed words
            [str(PKCHECK), *words], env={}, stdin=subprocess.DEVNULL, capture_output=True,
            check=False, timeout=None if window else SOON,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return WOULD_ASK if window else NO
    return done.returncode


def turn(*, to: bool) -> str:
    """Either way needs the password, so that a program that clicks can't turn it off."""
    if on() == to:
        return f"It is {'on' if to else 'off'} already."
    try:
        ask("option")
    except NotConfirmed as error:
        more = "" if to else (
            f"\nIf your system can't ask any more, you can delete this file yourself: {switch()}"
        )  # fmt: skip
        raise NotConfirmed(f"{error}{more}") from error
    if to:
        switch().parent.mkdir(parents=True, exist_ok=True)
        switch().touch(mode=0o600)
        return "It is on. A whole plan now needs your computer's password, also one with money."
    switch().unlink()
    return "It is off. A whole plan needs only your yes again."


def told() -> str:
    """How it stands, and what to do to turn it on."""
    lines = [f"The question for your computer's password is {'on' if on() else 'off'}.", ""]
    lines += [
        "With it on, nothing is built before you have typed the password for the whole plan. Each "
        "plan that changes needs it again, and so does each sum of money.",
        "Your system asks, in a window of its own. This tool never sees the password.",
        "It stops a program that only clicks and types. It doesn't stop one that changes our "
        "files, or one that has read your password.",
        "",
    ]
    if why := cant_ask():
        lines += [why]
        if PKCHECK.exists():
            lines += [
                "1. Read the file. It gives nobody a right to anything:", f"   {POLICY}",
                "2. Put it there. This is the only step that needs sudo:", f"   {install()}",
                "3. Then type: facilitator password on",
            ]  # fmt: skip
    else:
        lines += [f"To turn it {'off' if on() else 'on'}: facilitator password "
                  f"{'off' if on() else 'on'}"]  # fmt: skip
    return "\n".join(lines)
