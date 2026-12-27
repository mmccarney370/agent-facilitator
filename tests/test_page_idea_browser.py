"""The screen "My idea" in a real browser: Chrome without a window, with an empty profile."""

from __future__ import annotations

import asyncio
import base64
import json
import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from test_page_browser import CHROME, EVIL, Tab, open_it, tab
from test_page_idea import Owner
from test_planner_charter import EXAMPLES, SHARED

from facilitator.page.idea import Ideas
from facilitator.page.server import Page
from facilitator.page.waiting import Waiting

__all__ = ["tab"]
pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Chrome")
TEXT = "document.body.innerText"
TOLD = "document.getElementById('told').innerText"
SIGNED = "scripted-shared-costs.json"


@pytest.fixture
async def page(tmp_path: Path) -> AsyncIterator[Page]:
    """With one example, in which the idea and a suggestion try to become part of the page."""
    script = json.loads((EXAMPLES / "shared-costs.json").read_text())
    text = json.dumps(script).replace("In one main currency", f"In one {json.dumps(EVIL)[1:-1]}")
    folder = tmp_path / "played"
    await asyncio.to_thread(folder.mkdir)
    await asyncio.to_thread((folder / "shared-costs.json").write_text, text)
    home = tmp_path / "home"
    made = Page(Waiting(home, folder), lambda _: None, ideas=Ideas(home, folder))
    await made.start()
    yield made
    await made.stop()


async def picture(tab: Tab, name: str, width: int = 360) -> None:
    """To look at it: SHOW_PAGE is a folder for the pictures."""
    if where := os.environ.get("SHOW_PAGE"):
        await tab.do("Emulation.setDeviceMetricsOverride", width=width, height=900,
                     deviceScaleFactor=1, mobile=False)  # fmt: skip
        shot = await tab.do("Page.captureScreenshot", captureBeyondViewport=True)
        data = base64.b64decode(shot["data"])
        await asyncio.to_thread(Path(where, f"{name}-{width}.png").write_bytes, data)
        await tab.do("Emulation.setDeviceMetricsOverride", width=360, height=740,
                     deviceScaleFactor=1, mobile=False)  # fmt: skip


async def type_in(tab: Tab, where: str, text: str) -> None:
    await tab.run(f"document.querySelector({json.dumps(where)}).focus()")
    await tab.do("Input.insertText", text=text)


async def fits(tab: Tab) -> None:
    assert await tab.run("document.documentElement.scrollWidth") <= 360
    seen = "[...document.querySelectorAll('button, summary, input, textarea')].filter(b => b.offsetParent)"  # noqa: E501
    assert min(await tab.run(f"{seen}.map(b => b.getBoundingClientRect().height)")) >= 44
    sizes = "[...document.querySelectorAll('body *')].map(e => parseFloat(getComputedStyle(e).fontSize))"  # noqa: E501
    assert min(await tab.run(sizes)) >= 16


async def test_from_the_idea_to_the_signed_charter(page: Page, tab: Tab, tmp_path: Path) -> None:
    await tab.do("Emulation.setDeviceMetricsOverride", width=360, height=740,
                 deviceScaleFactor=1, mobile=False)  # fmt: skip
    await open_it(page, tab, tmp_path, 3)  # Nothing waits, so it opens here.
    ideas, owner = page.ideas, Owner(page.ideas)

    # The owner's own idea: Enter makes a new line, and what they typed is kept.
    await type_in(tab, "#own", "a list for\nthe shop")
    await tab.press("Enter", 13, "\r")
    await type_in(tab, "#own", "text us a reminder")
    await tab.until(f"{TEXT}.includes('Saved on this computer')")
    assert ideas.own() == "a list for\nthe shop\ntext us a reminder"
    assert '"text us a reminder": it needs reminders' in await tab.run(TEXT)
    await fits(tab)
    await picture(tab, "1-home")
    await picture(tab, "1-home", 1000)
    await tab.do("Page.reload")
    await tab.until("document.querySelector('#own')?.value.endsWith('a reminder')")

    # A script inside the page can't open, answer or sign anything.
    await tab.run("document.querySelectorAll('section button').forEach(b => b.click())")
    await asyncio.sleep(0.2)
    assert ideas.at is None
    await tab.click("Open it")
    await tab.until(f"{TEXT}.includes('Question 1 of 8')")
    at = ideas.at
    assert at
    await fits(tab)
    await picture(tab, "2-question")
    await picture(tab, "2-question", 1000)
    save = "[...document.querySelectorAll('button')].find(b => b.textContent === 'Save and go on')"
    assert await tab.run(f"{save}.disabled")  # Nothing is chosen beforehand.
    assert not await tab.run("document.querySelectorAll('[aria-pressed=true]').length")
    await tab.run("document.querySelectorAll('.answers button').forEach(b => b.click())")
    assert await tab.run(f"{save}.disabled")

    # News takes nothing away that the owner has typed, and typing undoes a choice.
    first = "document.querySelector('.answers button')"
    label = await tab.run(f"{first}.textContent")
    await tab.click(label)
    assert await tab.run(f"{first}.getAttribute('aria-pressed')") == "true"
    await type_in(tab, "textarea", "mine")
    assert await tab.run(f"{first}.getAttribute('aria-pressed')") == "false"
    ideas._changed(["Something new."])
    await tab.run("look()")
    await tab.until(f"{TOLD}.includes('Something new.')")
    assert await tab.run("document.querySelector('textarea').value") == "mine"
    await tab.press("Enter", 13, "\r")
    await tab.run(f"{save}.focus()")
    await tab.press("Enter", 13, "\r")
    await asyncio.sleep(0.2)
    assert not at.draft.answers
    await tab.click(label)
    await tab.press(" ", 32, " ")
    await tab.click("Save and go on")
    await tab.until(f"{TEXT}.includes('Question 2 of 8')")
    assert at.draft.answers[0].how == "option"
    assert await tab.run("scrollY") == 0

    # What a model wrote stays text. Then on to the charter.
    for word in SHARED[1:3]:
        await owner.types([word])
    await tab.run("look()")
    await tab.until(f"{TEXT}.includes('In one <img')")
    assert await tab.run("window.hit === undefined && !document.querySelector('main img')")
    for word in SHARED[3:]:
        await owner.types([word])
    await tab.run("look()")
    await tab.until(f"{TEXT}.includes('Your charter: 27 lines, not signed')")
    await fits(tab)
    await picture(tab, "3-charter")
    await picture(tab, "3-charter", 1000)
    assert "input" not in await tab.run("document.body.innerHTML")
    for left in (3, 2, 1, 0):
        await tab.click("Keep this")
        await tab.until(f"[...document.querySelectorAll('button')].filter("
                        f"b => b.textContent === 'Keep this').length === {left}")  # fmt: skip

    # To sign, they type the word and press the button. Enter does nothing.
    path = tmp_path / "home" / "ideas" / SIGNED
    sign = (
        "[...document.querySelectorAll('button')].find(b => b.textContent === 'Sign the charter')"
    )
    assert await tab.run(f"{sign}.disabled && document.querySelector('input').value === ''")
    await type_in(tab, "input", "yes")
    assert await tab.run(f"{sign}.disabled")
    await tab.run("document.querySelector('input').select()")
    await type_in(tab, "input", "sign")
    assert not await tab.run(f"{sign}.disabled")
    await tab.press("Enter", 13, "\r")
    await tab.run(f"{sign}.focus()")
    await tab.press("Enter", 13, "\r")
    await tab.run(f"{sign}.click()")
    await asyncio.sleep(0.3)
    assert not await asyncio.to_thread(path.exists)
    await tab.click("Sign the charter")
    await tab.until(f"{TEXT}.includes('The plan: 7 steps, 0 signed')")
    assert await asyncio.to_thread(path.exists)
    assert "Signed: all 27 lines." in await tab.run(TOLD)
    await fits(tab)
    await picture(tab, "4-steps")
    await picture(tab, "4-steps", 1000)

    # From the other screen the way leads back here.
    await tab.run("scrollTo(0, 0)")
    await tab.run("document.getElementById('to-waiting').focus()")
    await tab.press(" ", 32, " ")
    await tab.until(f'{TEXT}.includes("The steps of a plan aren\'t signed")')
    await tab.click("Go to My idea")
    await tab.until(f"{TEXT}.includes('The plan: 7 steps, 0 signed')")
