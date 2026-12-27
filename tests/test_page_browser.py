"""The page in a real browser: Chrome without a window, with an empty profile of its own."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import shutil
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import aiohttp
import practice
import pytest
from aiohttp import web

from facilitator.core import build
from facilitator.page import command
from facilitator.page.server import Page
from facilitator.page.waiting import Gone, Item, Say, Text, Waiting

CHROME = next(filter(None, map(shutil.which, ("google-chrome", "chromium", "chrome"))), None)
pytestmark = pytest.mark.skipif(CHROME is None, reason="needs Chrome")
EVIL = "<img src=x onerror='window.hit=1'><script>window.hit=1</script>"


class Made(Waiting):
    """Two steps to judge. Their text comes from an agent that tries to become part of the page."""

    def __init__(self) -> None:
        super().__init__(Path("/nowhere"))
        self.said: list[tuple[str, str]] = []

    def items(self) -> list[Item]:
        judged = {key for key, _ in self.said}
        found = [
            Item(
                kind="judge", project=f"game {EVIL}", title=f"Is step S{n} right? {EVIL}",
                texts=(Text(head="It has to hold", says=f"one() gives {n}.\nAnd: {EVIL}"),
                       Text(says=EVIL + "x" * 300, how="as it is")),
                choices=tuple(Say(say=one, label=one) for one in ("right", "wrong", "unsure")),
                before="You can't change yours afterwards.", button="Save my judgement",
            ).marked()
            for n in (1, 2)
        ]  # fmt: skip
        return [one for one in found if one.key not in judged]

    def answer(self, key: str, said: str) -> list[str]:
        if key not in {one.key for one in self.items()}:
            raise Gone
        self.said.append((key, said))
        return [f"Recorded: you said {said}. The verifier says: ZEBRA."]


class Tab:
    """One page of the browser, driven as its own tools do it."""

    def __init__(self, socket: aiohttp.ClientWebSocketResponse) -> None:
        self.socket, self.number = socket, 0

    async def do(self, what: str, **more: Any) -> Any:
        self.number += 1
        await self.socket.send_json({"id": self.number, "method": what, "params": more})
        while (said := await self.socket.receive_json(timeout=20)).get("id") != self.number:
            pass
        assert "error" not in said, said
        return said["result"]

    async def run(self, code: str) -> Any:
        said = await self.do(
            "Runtime.evaluate", expression=code, returnByValue=True, awaitPromise=True
        )
        assert "exceptionDetails" not in said, said
        return said["result"].get("value")

    async def until(self, code: str) -> None:
        for _ in range(100):
            if await self.run(code):
                return
            await asyncio.sleep(0.1)
        raise AssertionError(f"never true: {code}\n{await self.run('document.body.innerText')}")

    async def click(self, label: str, nth: int = 0) -> None:
        """With the mouse, as the owner does it."""
        where = await self.run(
            f"(() => {{ const b = [...document.querySelectorAll('button')].filter("
            f"b => b.textContent === {json.dumps(label)})[{nth}]; b.scrollIntoView();"
            "const r = b.getBoundingClientRect(); return [r.x + 5, r.y + 5]; })()"
        )
        for kind in ("mousePressed", "mouseReleased"):
            await self.do("Input.dispatchMouseEvent", type=kind, x=where[0], y=where[1],
                          button="left", clickCount=1)  # fmt: skip

    async def press(self, key: str, code: int, text: str) -> None:
        for kind in ("keyDown", "keyUp"):
            await self.do("Input.dispatchKeyEvent", type=kind, key=key, code=key, text=text,
                          windowsVirtualKeyCode=code)  # fmt: skip


@pytest.fixture
async def tab(tmp_path: Path) -> AsyncIterator[Tab]:
    assert CHROME
    profile = tmp_path / "profile"
    chrome = await asyncio.create_subprocess_exec(
        CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
        "--disable-background-networking", "--disable-component-update", "--disable-sync",
        *(["--no-sandbox"] if os.environ.get("CI") else []),
        "--remote-debugging-port=0", f"--user-data-dir={profile}", "about:blank",
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
    )  # fmt: skip
    try:
        port = profile / "DevToolsActivePort"
        for _ in range(200):
            if await asyncio.to_thread(port.exists):
                break
            await asyncio.sleep(0.1)
        await asyncio.sleep(0.2)
        number = (await asyncio.to_thread(port.read_text)).splitlines()[0]
        async with aiohttp.ClientSession() as http:
            async with http.get(f"http://127.0.0.1:{number}/json") as got:
                target = next(one for one in await got.json() if one["type"] == "page")
            async with http.ws_connect(target["webSocketDebuggerUrl"], max_msg_size=0) as socket:
                yield Tab(socket)
    finally:
        with contextlib.suppress(ProcessLookupError):
            chrome.terminate()
        await chrome.wait()


@pytest.fixture
async def page() -> AsyncIterator[Page]:
    made = Page(Made(), lambda _: None)
    await made.start()
    yield made
    await made.stop()


async def open_it(page: Page, tab: Tab, folder: Path, items: int = 2) -> None:
    """By the same file that the owner's browser gets."""
    text = command.JUMP.format(address=page.address, ticket=page.ticket())
    with command.ticket_file(text, folder) as path:
        await tab.do("Page.enable")
        await tab.do("Page.navigate", url=path.as_uri())
        await tab.until(f"document.querySelectorAll('section').length === {items}")


async def test_the_owner_reads_and_judges(page: Page, tab: Tab, tmp_path: Path) -> None:
    await open_it(page, tab, tmp_path)
    made = page.waiting
    assert isinstance(made, Made)
    assert await tab.run("location.href") == f"{page.address}/"  # No ticket, no secret.
    assert await tab.run("document.cookie") == ""
    assert await tab.run("document.title") == "(2) Agent Facilitator"

    # What an agent wrote stays text.
    assert await tab.run("document.querySelectorAll('main img, main script').length") == 0
    assert await tab.run("window.hit === undefined")
    assert "gives 1.\nAnd: <img" in await tab.run("document.body.innerText")  # On its own line.
    assert (await tab.run("document.querySelector('h2').textContent")).endswith(EVIL)

    # A click by a script inside the page does nothing, and neither does Enter.
    buttons = "document.querySelectorAll('section button')"
    assert await tab.run(f"{buttons}[3].disabled")
    await tab.run(f"{buttons}[1].click()")
    assert await tab.run(f"{buttons}[3].disabled")
    await tab.run(f"{buttons}[1].focus()")
    await tab.press("Enter", 13, "\r")
    assert await tab.run(f"{buttons}[3].disabled")
    await tab.click("wrong")
    assert not await tab.run(f"{buttons}[3].disabled")
    assert await tab.run(f"{buttons}[1].getAttribute('aria-pressed')") == "true"
    await tab.run(f"{buttons}[3].click()")
    await tab.run(f"{buttons}[3].focus()")
    await tab.press("Enter", 13, "\r")
    await asyncio.sleep(0.3)
    assert made.said == [] and "ZEBRA" not in await tab.run("document.body.innerText")

    # The owner's own click does it, and only then the verdict is there.
    key = made.items()[0].key
    await tab.click("Save my judgement")
    await tab.until("document.querySelectorAll('section').length === 1")
    assert made.said == [(key, "wrong")]
    assert "The verifier says: ZEBRA" in await tab.run("document.getElementById('told').innerText")

    # Loading it again keeps it open, and the space bar presses a button.
    await tab.do("Page.reload")
    await tab.until("document.querySelectorAll('section').length === 1")
    await tab.run(f"{buttons}[2].focus()")
    await tab.press(" ", 32, " ")
    assert not await tab.run(f"{buttons}[3].disabled")
    await tab.click("Save my judgement")
    await tab.until("document.body.innerText.includes('Nothing waits for you.')")
    assert [said for _, said in made.said] == ["wrong", "unsure"]

    await page.stop()
    await tab.run("look()")
    assert "facilitator open" in await tab.run("document.body.innerText")


async def test_it_fits_a_narrow_window(page: Page, tab: Tab, tmp_path: Path) -> None:
    await tab.do("Emulation.setDeviceMetricsOverride", width=360, height=740,
                 deviceScaleFactor=1, mobile=False)  # fmt: skip
    await open_it(page, tab, tmp_path)
    assert await tab.run("document.documentElement.scrollWidth") <= 360
    heights = "[...document.querySelectorAll('button')].map(b => b.getBoundingClientRect().height)"
    assert min(await tab.run(heights)) >= 44
    sizes = (
        "[...document.querySelectorAll('body *')]"
        ".map(e => parseFloat(getComputedStyle(e).fontSize))"
    )
    assert min(await tab.run(sizes)) >= 16
    if where := os.environ.get("SHOW_PAGE"):  # To look at it: a folder for the pictures.
        for name, width in (("narrow", 360), ("wide", 1100)):
            await tab.do("Emulation.setDeviceMetricsOverride", width=width, height=900,
                         deviceScaleFactor=1, mobile=False)  # fmt: skip
            shot = await tab.do("Page.captureScreenshot", captureBeyondViewport=True)
            data = base64.b64decode(shot["data"])
            await asyncio.to_thread(Path(where, f"{name}.png").write_bytes, data)


async def test_it_asks_for_news_only_while_it_is_seen(page: Page, tab: Tab, tmp_path: Path) -> None:
    await open_it(page, tab, tmp_path)
    await tab.run(
        "window.asked = 0; const real = fetch; window.fetch = (...a) => "
        "{ window.asked += a[0] === '/waiting'; return real(...a); };"
        "Object.defineProperty(document, 'hidden', { get: () => window.away, configurable: true })"
    )
    await tab.run("window.away = true; look()")
    assert await tab.run("window.asked") == 0
    assert page.open == 1  # We still know that it is there.
    await tab.run("window.away = false; look()")
    assert await tab.run("window.asked") == 1


async def test_another_page_on_this_computer_gets_nowhere(
    page: Page, tab: Tab, tmp_path: Path
) -> None:
    """It knows our address, and tries all that a page can send."""
    await open_it(page, tab, tmp_path)
    app = web.Application()

    async def evil(_: web.Request) -> web.Response:
        return web.Response(text="<!doctype html><body>evil", content_type="text/html")

    app.add_routes([web.get("/", evil)])
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    try:
        await tab.do("Page.navigate", url=f"http://127.0.0.1:{runner.addresses[0][1]}/")
        await tab.until("document.body.innerText === 'evil'")
        assert await tab.run("sessionStorage.length") == 0  # Our secret is not for this port.
        got = await tab.run(
            """(async () => {
              const to = ADDRESS, found = [], body = JSON.stringify({ key: "x", say: "right" });
              const tries = [
                { method: "POST", body, headers: { "Content-Type": "application/json" } },
                { method: "POST", body, mode: "no-cors" },
                { method: "GET" },
                { method: "POST", body, credentials: "include" },
              ];
              for (const how of tries) for (const path of ["/", "/waiting", "/answer"]) {
                try {
                  const answer = await fetch(to + path, how);
                  found.push(answer.type === "opaque" ? "" : await answer.text());
                } catch { found.push(""); }
              }
              const frame = document.createElement("iframe");
              frame.src = to + "/";
              document.body.append(frame);
              await new Promise((done) => setTimeout(done, 500));
              try { found.push(frame.contentDocument?.body?.innerText ?? ""); }
              catch { found.push(""); }
              return found.join("");
            })()""".replace("ADDRESS", json.dumps(page.address))
        )
        assert got == ""
        assert isinstance(page.waiting, Made) and page.waiting.said == []
    finally:
        await runner.cleanup()


async def test_the_practice_project_does_what_its_text_says(
    tab: Tab, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The things to try, as `practice.py` tells the owner to do them."""
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path))  # Both are put back afterwards.
    monkeypatch.setitem(vars(build), "run_requirement_checks", None)
    home = await asyncio.to_thread(practice.made_up, tmp_path)
    page = Page(Waiting(home), lambda _: None)
    await page.start()
    try:
        await open_it(page, tab, tmp_path, 3)
        text, told = "document.body.innerText", "document.getElementById('told').innerText"
        assert "The verifier says" not in await tab.run(text)
        await tab.click("Right")
        await tab.click("Save my judgement")
        await tab.until("document.querySelectorAll('section').length === 2")
        assert "The verifier says: done" in await tab.run(told)

        await tab.click("Wrong")
        await tab.press("Enter", 13, "\r")
        await asyncio.sleep(0.3)
        assert await tab.run("document.querySelectorAll('section').length") == 2
        await tab.click("Save my judgement")
        await tab.until("document.querySelectorAll('section').length === 1")
        assert "The verifier says: not done" in await tab.run(told)

        await tab.click("Don't allow it")
        await tab.click("Save my answer")
        await tab.until(f"{text}.includes('A build can go on')")
        assert "Recorded: not allowed." in await tab.run(told)
        assert "needs you" not in await tab.run(text)

        await tab.click("The build")
        await tab.until(f"{text}.includes('Go on with free models')")
        await tab.run("document.querySelector('details summary').click()")
        await tab.until(f"{text}.includes('+def is_right')")
        await tab.run(
            "[...document.querySelectorAll('button')].find(b => b.textContent.startsWith('Go on'))"
            ".click()"  # A script's click, which must not count.
        )
        await asyncio.sleep(0.3)
        assert not page.builds._started
        await tab.click("Try it")
        await tab.until(f"{text}.includes('No window could be opened')")
        assert "facilitator try S1" in await tab.run(text)
        monkeypatch.setattr(sys, "executable", "/bin/false")  # It asks no model server.
        await tab.click("Go on with free models")
        await tab.until(f"{text}.includes('a fault of the tool')")
        await tab.do("Emulation.setDeviceMetricsOverride", width=360, height=800,
                     deviceScaleFactor=1, mobile=False)  # fmt: skip
        wide = "document.documentElement.scrollWidth <= 360"
        assert await tab.run(wide)
        if folder := os.environ.get("SHOTS"):
            for width in (360, 900):
                await tab.do("Emulation.setDeviceMetricsOverride", width=width, height=2600,
                             deviceScaleFactor=1, mobile=False)  # fmt: skip
                shot = await tab.do("Page.captureScreenshot", format="png")
                kept = Path(folder, f"build-{width}.png")
                await asyncio.to_thread(kept.write_bytes, base64.b64decode(shot["data"]))
    finally:
        await page.stop()
