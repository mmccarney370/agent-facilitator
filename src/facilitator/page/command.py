"""`facilitator open`: starts the server, opens the browser, and ends with Ctrl+C or when idle."""

from __future__ import annotations

import asyncio
import contextlib
import fcntl
import os
import secrets
import webbrowser
from collections.abc import Callable, Iterator
from html import escape
from pathlib import Path

from facilitator.page.server import TICKET_SECONDS, Page
from facilitator.page.waiting import Waiting

IDLE = 30 * 60.0  # Seconds without an open page.
EVERY = 1.0
AGAIN = "page.again"
# The browser reads the ticket from this file, so it stands in no command line that another account
# could read. It is behind the "#", so no server gets it in an address either.
JUMP = """<!doctype html>
<meta charset="utf-8">
<title>Agent Facilitator</title>
<script>location.replace("{address}/#{ticket}")</script>
<p>Opening the page of the Agent Facilitator. It needs JavaScript.</p>
"""
STOLEN = """
STOP: something else has used the key of this page as well. We can't tell which of the two was your
browser, so the page is closed for both. If you didn't open the same file twice yourself, a program
under your own account did it. Look at what waits for you before you go on: facilitator status"""


@contextlib.contextmanager
def ticket_file(text: str, folder: Path | None = None) -> Iterator[Path]:
    """In the home folder itself: some browsers may not read hidden folders. Gone after use."""
    path = (folder or Path.home()) / f"facilitator-open-{secrets.token_hex(8)}.html"
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(text)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


async def show(page: Page, opener: Callable[[str], object], folder: Path | None = None) -> None:
    """Hands the browser a ticket, and takes the file away once it is used or too old."""
    text = JUMP.format(address=escape(page.address), ticket=page.ticket())
    with ticket_file(text, folder) as path:
        if not await asyncio.to_thread(opener, path.as_uri()):
            page.say(f"No browser could be opened. Open this file yourself within a minute: {path}")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(page.entered.wait(), TICKET_SECONDS)


async def serve(
    home: Path,
    opener: Callable[[str], object],
    say: Callable[[str], object] = print,
    *,
    idle: float = IDLE,
    folder: Path | None = None,
) -> int:
    page, again = Page(Waiting(home), say), home / AGAIN
    await page.start()
    say(f"The page is open at {page.address}, for this computer only. To end it: Ctrl+C")
    shows = [asyncio.create_task(show(page, opener, folder))]
    try:
        while not page.stolen.is_set():
            if again.exists():  # Another `facilitator open` was typed.
                again.unlink(missing_ok=True)
                shows.append(asyncio.create_task(show(page, opener, folder)))
            if not page.open and page.clock() - page.last_open > idle:
                say("No page was open for a while, so this has ended. To begin: facilitator open")
                return 0
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(page.stolen.wait(), EVERY)
        say(STOLEN)
        return 1
    finally:
        for one in shows:
            one.cancel()
        await asyncio.gather(*shows, return_exceptions=True)
        await page.stop()


def run(home: Path, opener: Callable[[str], object] = webbrowser.open) -> int:
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (home / "page.lock").open("a+") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            (home / AGAIN).touch()
            print("It is running already, so it opens the page in your browser once more.")
            return 0
        (home / AGAIN).unlink(missing_ok=True)
        try:
            return asyncio.run(serve(home, opener))
        except KeyboardInterrupt:
            print("\nThe page is closed. A build that is running goes on.")
            return 0
