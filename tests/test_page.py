"""The locks of the page, each attacked, and what waits for the owner. No model and no browser."""

from __future__ import annotations

import asyncio
import json
import stat
import subprocess
import sys
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from test_build import Says, go, planned, project  # noqa: F401
from test_planner_desk import at_the_charter

from facilitator import cli
from facilitator.core import build as b
from facilitator.core import setup as s
from facilitator.core.control import Halted
from facilitator.core.coordinator import needs
from facilitator.core.waiting import shown
from facilitator.page import command, server
from facilitator.page.server import Page
from facilitator.page.waiting import Gone, Item, Waiting
from facilitator.policy.proposal import Answered, Proposal
from facilitator.verify.stop import Evidence, Judged, OlderTests

Call = Callable[..., Any]


class Told(list[str]):
    def __call__(self, text: str) -> None:
        self.append(text)


@pytest.fixture
async def page(tmp_path: Path) -> AsyncIterator[Page]:
    made = Page(Waiting(tmp_path / "home"), Told())
    await made.start()
    yield made
    await made.stop()


async def send(page: Page, path: str, body: Any = None, **more: Any) -> tuple[int, str, Any]:
    """As our own page would do it, apart from what `more` says. Headers that are None are left
    out."""
    ours = {"Origin": page.address, "Host": f"127.0.0.1:{page.port}"}
    headers = {k: v for k, v in (ours | more.pop("headers", {})).items() if v is not None}
    method, data = more.pop("method", "POST"), more.pop("data", json.dumps(body or {}))
    if method == "POST":
        headers = {"Content-Type": "application/json"} | headers
    async with (
        aiohttp.ClientSession(skip_auto_headers=["Content-Type"]) as http,
        http.request(method, page.address + path, data=data, headers=headers, **more) as answer,
    ):
        return answer.status, await answer.text(), answer.headers


# Each address that our page sends to, and what it would send.
EVERY = (
    "/waiting", "/answer", "/here", "/idea", "/idea/do", "/idea/own", "/build", "/build/do",
    "/step/change", "/step/try",
)  # fmt: skip
BODIES: dict[str, dict[str, Any]] = {
    "/answer": {"key": "x", "say": "right"},
    "/idea/do": {"say": "", "words": "", "test": "", "word": ""},
    "/idea/own": {"text": "a list"},
    "/build/do": {"key": "x", "word": ""},
    "/step/change": {"key": "x"},
    "/step/try": {"key": "x"},
}


async def inside(page: Page) -> dict[str, str]:
    """The header that our page sends once it is in."""
    status, text, _ = await send(page, "/enter", {"ticket": page.ticket()})
    assert status == 200
    return {"X-Facilitator": json.loads(text)["secret"]}


# --- Another computer ---


async def test_it_listens_on_this_computer_only(page: Page) -> None:
    assert page.address.startswith("http://127.0.0.1:")
    assert page._runner and page._runner.addresses == [("127.0.0.1", page.port)]
    for other in ("127.0.0.2", "::1"):  # This computer too, but not that one address.
        with pytest.raises(OSError):
            await asyncio.open_connection(other, page.port)
    source = await asyncio.to_thread(Path(server.__file__).read_text)
    assert "environ" not in source and "argv" not in source  # Nothing can change it.


# --- A website, and another page on this computer ---


@pytest.mark.parametrize(
    "wrong",
    [
        {"Host": "evil.example"},  # It made its own name point here.
        {"Host": "evil.example:{port}"},
        {"Host": "localhost:{port}"},
        {"Host": "127.0.0.1"},
        {"Origin": "https://evil.example"},
        {"Origin": "http://127.0.0.1:1"},  # Another program's page on this computer.
        {"Origin": "http://localhost:{port}"},
        {"Origin": "null"},  # A frame without rights, or a file.
        {"Origin": None},
        {"X-Facilitator": None},
        {"X-Facilitator": ""},
        {"X-Facilitator": "guess"},
        {"Content-Type": "text/plain"},  # What a form can send without asking first.
        {"Content-Type": "application/x-www-form-urlencoded"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
async def test_who_lacks_one_thing_gets_nothing(page: Page, wrong: dict[str, str | None]) -> None:
    secret = await inside(page)
    bad = {k: v.replace("{port}", str(page.port)) if v else v for k, v in wrong.items()}
    example = next(card["acts"][0] for card in page.ideas.view()["cards"][2:] if card["acts"])
    for path in EVERY:
        # Each of these would do something if it came from our own page.
        body = BODIES.get(path, {}) | ({"key": example["key"]} if path == "/idea/do" else {})
        assert (await send(page, path, body, headers=secret | bad))[:2] == (403, "No.\n")
    assert not page.ideas.own() and page.ideas.at is None
    if "X-Facilitator" not in wrong:
        ticket = {"ticket": page.ticket()}
        assert (await send(page, "/enter", ticket, headers=bad))[0] == 403
        assert (await send(page, "/enter", ticket))[0] == 200  # It was good, and is not used up.
    assert (await send(page, "/waiting", headers=secret))[0] == 200
    # And from our own page, the same two do what they say.
    assert (await send(page, "/idea/own", BODIES["/idea/own"], headers=secret))[0] == 200
    said = BODIES["/idea/do"] | {"key": example["key"]}
    assert json.loads((await send(page, "/idea/do", said, headers=secret))[1])["done"]
    assert page.ideas.own() == "a list" and page.ideas.at
    page.ideas.close()


def test_no_address_of_the_page_is_left_out_here(page: Page) -> None:
    routes = [one for one in page._app().router.routes() if one.method == "POST"]
    assert {one.resource.canonical for one in routes if one.resource} == {*EVERY, "/enter"}


async def test_the_secret_never_goes_into_a_cookie_and_no_other_page_may_read(page: Page) -> None:
    secret = await inside(page)
    answers = [
        await send(page, "/", method="GET", data=None),
        await send(page, "/page.js", method="GET", data=None),
        await send(page, "/page.css", method="GET", data=None),
        await send(page, "/waiting", headers=secret),
        await send(page, "/waiting"),
        await send(page, "/nothing", headers=secret),
        await send(page, "/", method="OPTIONS", data=None),
    ]
    assert [status for status, *_ in answers] == [200, 200, 200, 200, 403, 404, 403]
    for _, text, headers in answers:
        assert not [name for name in headers if name.lower().startswith("access-control")]
        assert "Set-Cookie" not in headers and headers["X-Frame-Options"] == "DENY"
        rules = headers["Content-Security-Policy"]
        assert "default-src 'none'" in rules and "frame-ancestors 'none'" in rules
        assert "unsafe" not in rules and "http" not in rules
        assert headers["Cross-Origin-Resource-Policy"] == "same-origin"
        assert headers["Cache-Control"] == "no-store" and headers["Server"] == "facilitator"
        assert secret["X-Facilitator"] not in text
    # Coming from elsewhere, only the empty page opens, and only in a tab of its own.
    tab = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"}
    for path, where, wanted in (
        ("/", "document", 200), ("/", "iframe", 403), ("/", "script", 403),
        ("/page.js", "document", 403), ("/page.js", "script", 403),
    ):  # fmt: skip
        got = await send(
            page, path, method="GET", data=None, headers=tab | {"Sec-Fetch-Dest": where}
        )
        assert got[0] == wanted, (path, where)
    # Even the empty page is not for a name that points here.
    assert (await send(page, "/", method="GET", data=None, headers={"Host": "evil.example"}))[
        0
    ] == 403


async def test_the_page_brings_nothing_from_elsewhere_and_shows_text_as_text() -> None:
    folder = Path(server.__file__).parent / "static"
    files = {path.name: path.read_text() for path in folder.iterdir()}
    assert set(files) == {"page.html", "page.js", "page.css"}
    assert sum(len(text.encode()) for text in files.values()) < 100_000
    for text in files.values():
        assert "http://" not in text and "https://" not in text and "@import" not in text
    for way in ("innerHTML", "outerHTML", "insertAdjacent", "document.write", "eval(", "Function("):
        assert way not in files["page.js"]
    assert "<script>" not in files["page.html"] and "style=" not in files["page.html"]


async def test_odd_requests_end_in_no(page: Page) -> None:
    secret = await inside(page)
    whole = BODIES["/idea/do"]
    for path, odd in (
        ("/idea/do", {}), ("/idea/do", {"key": "x"}), ("/idea/do", whole | {"key": 1}),
        ("/idea/do", whole | {"key": "x", "word": ["sign"]}), ("/idea/own", {}),
        ("/idea/own", {"text": 5}), ("/idea/own", {"text": None}),
    ):  # fmt: skip
        assert (await send(page, path, odd, headers=secret))[0] == 400, (path, odd)
    guess = whole | {"key": "0" * 64, "word": "sign"}
    answer = json.loads((await send(page, "/idea/do", guess, headers=secret))[1])
    assert not answer["done"] and "nothing was done" in answer["told"][0]
    long = {"text": "x" * server.MOST_BYTES}
    assert (await send(page, "/idea/own", long, headers=secret))[0] == 413
    assert not page.ideas.own() and page.ideas.at is None
    for data, status in (
        ("{", 400), ("[]", 400), ('{"key": 1, "say": "right"}', 400), ('{"key": "x"}', 400),
        (json.dumps({"key": "x" * server.MOST_BYTES, "say": ""}), 413),
    ):  # fmt: skip
        assert (await send(page, "/answer", data=data, headers=secret))[0] == status
    _, text, _ = await send(page, "/answer", {"key": "x", "say": "right"}, headers=secret)
    assert not json.loads(text)["done"]
    secret |= {"Content-Type": "application/json"}
    for method in ("GET", "PUT", "OPTIONS"):  # The last one asks whether another page may.
        assert (await send(page, "/waiting", method=method, headers=secret))[0] == 403


# --- Another account on this computer ---


async def test_a_ticket_works_once_and_for_a_minute(tmp_path: Path) -> None:
    now, told = [100.0], Told()
    page = Page(Waiting(tmp_path), told, clock=lambda: now[0])
    await page.start()
    try:
        assert (await send(page, "/enter", {"ticket": ""}))[0] == 403  # Before there is one.
        old = page.ticket()
        ticket = page.ticket()
        assert (await send(page, "/enter", {"ticket": old}))[0] == 403  # A new one voids it.
        now[0] += server.TICKET_SECONDS
        assert (await send(page, "/enter", {"ticket": ticket}))[0] == 403
        assert not page.stolen.is_set() and not told
        ticket = page.ticket()
        now[0] += server.TICKET_SECONDS - 1
        assert (await send(page, "/enter", {"ticket": ticket}))[0] == 200
        assert "opened in a browser" in told[0]
    finally:
        await page.stop()


async def test_the_half_hour_begins_when_the_last_page_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "BEAT", 0.05)  # It notices with the next one.
    now = [100.0]
    page = Page(Waiting(tmp_path), Told(), clock=lambda: now[0])
    await page.start()
    try:
        headers = await inside(page) | {"Origin": page.address}
        async with aiohttp.ClientSession(headers=headers) as http:
            async with http.post(f"{page.address}/here", json={}) as here:
                assert await here.content.read(1) == b"." and page.open == 1
                now[0] = 9000.0
        for _ in range(100):
            await asyncio.sleep(0.05)
            if not page.open:
                break
        assert not page.open and page.last_open == 9000.0
    finally:
        await page.stop()


async def test_if_somebody_was_faster_the_page_closes_for_both(page: Page) -> None:
    ticket = page.ticket()
    _, text, _ = await send(page, "/enter", {"ticket": ticket})
    thief = {"X-Facilitator": json.loads(text)["secret"]}
    assert (await send(page, "/waiting", headers=thief))[0] == 200
    page.ticket()  # Also when a newer one is out.
    assert (await send(page, "/enter", {"ticket": ticket}))[0] == 403
    assert page.stolen.is_set()
    assert (await send(page, "/waiting", headers=thief))[0] == 403


def left_over(folder: Path) -> list[Path]:
    return list(folder.glob("*.html"))


async def test_the_ticket_stands_in_a_private_file_and_in_no_command_line(tmp_path: Path) -> None:
    told, seen, codes = Told(), list[str](), list[int]()

    def browser(address: str) -> bool:
        path = Path(address.removeprefix("file://"))
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        text = path.read_text()
        seen.append(text.split('"')[3])
        assert seen[-1].split("#")[1] not in address  # All that others could see.
        return True

    async def use() -> None:
        while not seen:
            await asyncio.sleep(0.01)
        where, ticket = seen[0].split("/#")
        assert left_over(tmp_path)
        for wanted in (200, 403):  # The second one is somebody else, or was the first.
            async with (
                aiohttp.ClientSession() as http,
                http.post(
                    f"{where}/enter", json={"ticket": ticket}, headers={"Origin": where}
                ) as got,
            ):
                codes.append(got.status)
                assert got.status == wanted

    user = asyncio.create_task(use())
    serving = command.serve(tmp_path / "home", browser, told, folder=tmp_path)
    ended = await asyncio.wait_for(serving, 20)
    await user
    assert ended == 1 and codes == [200, 403] and "STOP: something else" in told[-1]
    assert not left_over(tmp_path)  # The file is gone.
    assert seen[0].split("#")[1] not in "".join(told)


async def test_the_file_is_gone_after_a_minute_and_said_if_no_browser_opens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(command, "TICKET_SECONDS", 0.05)
    page, told = Page(Waiting(tmp_path), Told()), Told()
    page.say = told
    await command.show(page, lambda _: False, tmp_path)
    assert "Open this file yourself" in told[0] and not left_over(tmp_path)


# --- How it begins and ends ---


async def test_it_ends_when_no_page_is_open_for_long_and_not_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(server, "BEAT", 0.05)  # It notices with the next one.
    told, asked = Told(), list[int]()

    async def browser(where: str, ticket: str) -> None:
        async with aiohttp.ClientSession(headers={"Origin": where}) as http:
            async with http.post(f"{where}/enter", json={"ticket": ticket}) as got:
                secret = {"X-Facilitator": (await got.json())["secret"]}
            async with http.post(f"{where}/here", json={}, headers=secret) as here:
                assert await here.content.read(1) == b"."
                await asyncio.sleep(2.5)  # Longer than `idle`. A hidden page does no more.
                async with http.post(f"{where}/waiting", json={}, headers=secret) as still:
                    asked.append(still.status)

    tasks = []
    loop = asyncio.get_running_loop()

    def opener(address: str) -> bool:
        where, ticket = Path(address[7:]).read_text().split('"')[3].split("/#")
        tasks.append(asyncio.run_coroutine_threadsafe(browser(where, ticket), loop))
        return True

    again = tmp_path / "home" / command.AGAIN
    serving = asyncio.create_task(
        command.serve(tmp_path / "home", opener, told, idle=1.2, folder=tmp_path)
    )
    assert await asyncio.wait_for(serving, 20) == 0
    assert asked == [200] and "No page was open for a while" in told[-1]
    assert not again.exists()


async def test_a_second_command_only_opens_the_page_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home, opened = tmp_path / "home", list[str]()
    code = (
        "import sys, pathlib, facilitator.page.command as c; from pathlib import Path\n"
        f"Path.home = classmethod(lambda _: Path({str(tmp_path)!r}))\n"
        "def show(a): print('OPENED', flush=True); return True\n"
        f"c.run(Path({str(home)!r}), show)"
    )
    first = await asyncio.create_subprocess_exec(
        sys.executable, "-c", code, stdout=asyncio.subprocess.PIPE
    )
    assert first.stdout
    try:
        while b"OPENED" not in await asyncio.wait_for(first.stdout.readline(), 20):
            pass
        ran = await asyncio.to_thread(command.run, home, opened.append)
        assert ran == 0 and not opened and "running already" in capsys.readouterr().out
        assert b"OPENED" in await asyncio.wait_for(first.stdout.readline(), 20)
    finally:
        first.terminate()
        await first.wait()


# --- The coding agent, in its container ---


@pytest.mark.docker
async def test_the_container_of_an_agent_does_not_reach_the_page(page: Page) -> None:
    from facilitator.workspace.sandbox import IMAGE

    code = f"import socket; socket.create_connection(('127.0.0.1', {page.port}), 3)"
    done = await asyncio.to_thread(
        subprocess.run,
        ["docker", "run", "--rm", "--network", "none", "--entrypoint", "python3", IMAGE,
         "-c", code],
        capture_output=True, text=True,
    )  # fmt: skip
    assert done.returncode and "refused" in done.stderr
    assert (
        '"--network", "none"' in (Path(s.__file__).parents[1] / "workspace/sandbox.py").read_text()
    )


# --- What waits ---


def of(waiting: Waiting, kind: str) -> list[Item]:
    return [one for one in waiting.items() if one.kind == kind]


def add_config(where: Path) -> None:
    path = s.config_path(where)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"project = {json.dumps(str(where))}\n")


MARK = "ZEBRA-VERDICT"


async def test_a_marked_verdict_is_in_no_byte_before_the_owner_has_judged(
    project: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def judged(self: Says, *_: Any) -> Judged:
        older = OlderTests(state="passed", names=(f"t.py::{MARK}",), unseen=(f"t.py::{MARK}",))
        return Judged("not_done", (MARK,), False, evidence=Evidence(older=older))

    monkeypatch.setattr(Says, "__call__", judged)
    add_config(project)
    build = planned(project)
    await go(build, project)
    assert MARK in (build.folder / "store" / "history.jsonl").read_text()
    page = Page(Waiting(s.home()), Told())
    await page.start()
    try:
        secret = await inside(page)
        sent = []
        for path in ("/", "/page.js", "/page.css"):
            sent.append(await send(page, path, method="GET", data=None))
        sent.append(await send(page, "/build", headers=secret))
        view = json.loads(sent[-1][1])
        sent.append(await send(page, "/waiting", headers=secret))
        items = json.loads(sent[-1][1])["items"]
        built = [card["step"] for card in view["cards"] if card["step"]]
        assert len(built) == 2
        for key in (*built, *(one["key"] for one in items)):
            for path in ("/step/change", "/step/try"):
                sent.append(await send(page, path, {"key": key}, headers=secret))
            assert "diff --git a/a.py" in sent[-2][1] and "facilitator try S" in sent[-1][1]
        assert [one["title"] for one in items] == ["Is step S1 right? Add one.",
                                                   "Is step S2 right? Add two."]  # fmt: skip
        # An answer that is none, or that names something else, says nothing either.
        for key, say in ((items[0]["key"], "yes"), (items[0]["key"], ""), ("x", "right")):
            sent.append(await send(page, "/answer", {"key": key, "say": say}, headers=secret))
        bytes_ = "".join(f"{text}{dict(headers)}" for _, text, headers in sent).lower()
        for word in (MARK.lower(), "not_done", "not done", "older tests"):
            assert word not in bytes_, word
        assert len(build.to_judge()) == 2

        said = {"key": items[0]["key"], "say": "wrong"}
        _, text, _ = await send(page, "/answer", said, headers=secret)
        told = json.loads(text)
        assert told["done"] and "you said wrong. The verifier says: not done." in told["told"][0]
        assert MARK in told["told"][1]
        # The other step is as hidden as before.
        assert MARK not in json.dumps(told["items"]) and len(told["items"]) == 1
        assert build.verdicts()["S1"].owner == "wrong" and build.to_judge() == ["S2"]
        # It can't be judged twice.
        _, text, _ = await send(page, "/answer", said | {"say": "right"}, headers=secret)
        assert not json.loads(text)["done"] and build.verdicts()["S1"].owner == "wrong"
    finally:
        await page.stop()


async def test_the_items_are_the_same_whatever_the_verdict_is(
    project: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Not the text, not the order, and not the number of them."""
    seen = []
    for number, state in enumerate(("done", "not_done", "unproven")):
        home = project.parent / f"home{number}"
        monkeypatch.setenv("FACILITATOR_HOME", str(home))
        await go(planned(project), project, state=state)
        text = json.dumps([one.model_dump(exclude={"key"}) for one in Waiting(home).items()])
        text = text.replace(str(home), "HOME")
        for name, _, _ in planned(project).snapshots.commits():
            text = text.replace(name, "COMMIT")
        seen.append(text)
    assert seen[0] == seen[1] == seen[2] and "Is step S1 right" in seen[0]


async def test_what_the_page_does_is_what_the_commands_do(project: Path) -> None:  # noqa: F811
    add_config(project)
    build = planned(project, sign=False)
    waiting = Waiting(s.home())
    [plan] = waiting.items()
    assert plan.kind == "sign" and not plan.choices and plan.go == "build"  # It is signed there.
    assert plan.project == "game" and plan.texts[-1].says == f"facilitator start {project}"
    with pytest.raises(Gone):
        waiting.answer(plan.key, "yes")
    planned(project)
    assert not waiting.items()
    await go(build, project)
    assert [one.kind for one in waiting.items()] == ["judge", "judge"]
    step = waiting.items()[0]
    found = waiting.step(step.key)
    assert found and found[1:] == (project, "S1") and not waiting.step(plan.key)
    assert waiting.answer(step.key, "right") == [
        "Recorded: you said right. The verifier says: unproven."
    ]
    assert build.verdicts()["S1"].owner == "right"


async def test_a_question_is_shown_in_full_and_answered_once(
    project: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    add_config(project)
    build = planned(project)
    asked = [Proposal(about="dependency", step="S1", name=name, new="a.py") for name in "xy"]
    answered: list[tuple[str, bool]] = []

    class Asks(type(build)):  # type: ignore[misc]
        def questions(self) -> list[Proposal]:
            return [one for one in asked if one.name not in dict(answered)]

        def answer(self, proposal: Proposal, *, allow: bool) -> None:
            answered.append((proposal.name, allow))

    monkeypatch.setattr("facilitator.page.waiting.Build", Asks)
    waiting = Waiting(s.home())
    first, second = of(waiting, "allow")
    assert shown(build, asked[0]).strip() == first.texts[0].says
    with pytest.raises(Gone):  # It must not count as a no.
        waiting.answer(first.key, "perhaps")
    assert not answered
    assert waiting.answer(first.key, "refuse") == ["Recorded: not allowed. 1 more to answer here."]
    with pytest.raises(Gone):
        waiting.answer(first.key, "allow")
    [told] = waiting.answer(second.key, "allow")
    assert told == f"Recorded: allowed. To let the build go on: facilitator start {project}"
    assert answered == [("x", False), ("y", True)]


async def test_a_click_counts_only_for_what_the_owner_read(
    project: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Also if the page can't show the difference, and if the files on the disk look untouched."""
    add_config(project)
    build = planned(project)
    asked = [Proposal(about="dependency", step="S1", name="x", new="a.py")]
    monkeypatch.setattr(type(build), "questions", lambda self: list(asked))
    monkeypatch.setattr(type(build), "answer", lambda *_, **__: pytest.fail("it counted"))
    monkeypatch.setattr("facilitator.page.waiting.shown", lambda *_: "It looks the same.")
    monkeypatch.setattr(Waiting, "_stamp", lambda *_: "the same")
    waiting = Waiting(s.home())
    [item] = of(waiting, "allow")
    asked[:] = [Proposal(about="dependency", step="S1", name="x", new="b.py")]
    with pytest.raises(Gone):
        waiting.answer(item.key, "allow")
    [other] = of(waiting, "allow")
    assert other.texts == item.texts and other.key != item.key


async def test_the_oldest_comes_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("a", "b", "c"):
        (tmp_path / "projects" / name).mkdir(parents=True)
    since = {"a": 2.0, "b": 3.0, "c": 1.0}

    def read(folder: Path) -> Any:
        yield since[folder.name], Item(kind="look", project=folder.name, title="x"), None

    monkeypatch.setattr("facilitator.page.waiting._project", read)
    assert [one.project for one in Waiting(tmp_path).items()] == ["c", "a", "b"]


async def test_a_paused_build_goes_on_only_after_a_click(project: Path) -> None:  # noqa: F811
    build = planned(project)
    (build.folder / "waits").touch()
    (build.folder / "paused").write_text("a game")
    waiting = Waiting(s.home())
    assert not of(waiting, "go on")  # Nothing runs, so it is a leftover.
    with build.store.only_run():
        [item] = of(waiting, "go on")
        assert item.texts[0].says == "a game" and not (build.folder / "go-on").exists()
        assert waiting.answer(item.key, "go on") == ["It goes on after the next calm stretch."]
        assert (build.folder / "go-on").exists()


async def test_a_build_that_stopped_for_the_owner_is_listed(
    project: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = planned(project)
    build.ended_by("it needs you:\nWhich of the two?")
    [item] = Waiting(s.home()).items()
    assert item.kind == "look" and "Which of the two?" in item.texts[0].says
    asked = Proposal(about="dependency", step="S1", name="rich", new="a.py")
    answer = Answered(proposal=asked, says="refuse")
    monkeypatch.setattr(b.Build, "_asked", lambda self: ([asked], [answer]))
    build.ended_by(f"it needs you:\nWhich of the two?\n{needs(asked)}")
    [item] = Waiting(s.home()).items()  # What has an answer is not asked for once more.
    assert item.title == "A build has stopped because it needs you"
    assert item.texts[0].says == "it needs you:\nWhich of the two?"
    build.ended_by(f"it needs you:\n{needs(asked)}")
    [item] = Waiting(s.home()).items()
    assert item.title == "A build can go on" and "facilitator start" in item.texts[1].says
    build.ended_by(Halted("owner", "you stopped it").why)
    assert not Waiting(s.home()).items()


def test_ideas_are_listed_until_they_are_signed(tmp_path: Path) -> None:
    folder = tmp_path / "ideas"
    at = at_the_charter(folder)
    before = {path: path.read_bytes() for path in folder.iterdir()}
    waiting = Waiting(tmp_path)
    [item] = waiting.items()
    assert item.title == "A charter isn't signed" and item.project == "x"
    assert "27 lines. 4 of them still need your decision" in item.texts[0].says
    assert {path: path.read_bytes() for path in folder.iterdir()} == before  # It only looks.
    for number in (1, 2, 3, 4):
        at.keep(number)
    at.sign_charter(at.charter.digest())
    assert waiting.items()[0].title == "The steps of a plan aren't signed"
    (folder / "x-draft-1.json").write_text("{}")  # Put aside earlier. It waits for nobody.
    assert len(waiting.items()) == 1


async def test_one_broken_project_hides_no_other(project: Path) -> None:  # noqa: F811
    build = planned(project)
    await go(build, project)
    broken = s.home() / "projects" / "broken"
    broken.mkdir()
    (broken / "plan.json").write_text('{"steps": "secret words"')
    items = Waiting(s.home()).items()
    assert [one.kind for one in items].count("judge") == 2
    [bad] = [one for one in items if one.kind == "look"]
    assert bad.project == "broken" and "secret words" not in str(bad)


async def test_nothing_is_worked_out_again_while_nothing_changes(
    project: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = planned(project)
    await go(build, project)
    waiting = Waiting(s.home())
    first = waiting.items()
    runs: list[Any] = []
    real = subprocess.run

    def counted(*args: Any, **more: Any) -> Any:
        runs.append(args)
        return real(*args, **more)

    monkeypatch.setattr(subprocess, "run", counted)
    assert waiting.items() == first and not runs
    build.judge("S1", "right")  # In the terminal, say.
    assert len(waiting.items()) == 1 and runs


def test_the_command_is_there(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path))
    seen: list[Path] = []

    def run(home: Path) -> int:
        seen.append(home)
        return 0

    monkeypatch.setattr(command, "run", run)
    assert cli.main(["open"]) == 0 and seen == [tmp_path]
