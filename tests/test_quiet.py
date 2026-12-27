"""Quiet mode, with made-up load. Nothing here looks at the real machine or its graphics card."""

import asyncio
import contextlib
import os
import subprocess
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from aiohttp import web
from pydantic import SecretStr
from test_build import PLAN, chosen, planned

from facilitator import cli, pause
from facilitator.agents.base import TurnEnded
from facilitator.agents.turn import TurnLimits, run_turn
from facilitator.core import build as b
from facilitator.core import notices, quiet, setup
from facilitator.core import session as session_module
from facilitator.core.control import Budgets, Clock, Limits
from facilitator.core.coordinator import Ended
from facilitator.workspace import sandbox as sandbox_module
from facilitator.workspace.credential_proxy import ANTHROPIC, NO_KEY, CredentialProxy

RULES = quiet.Rules(every=60)  # One look a minute, so 5 looks are 5 minutes.


class Made:
    """A made-up machine: how busy it is, who is on the card, and what time it is."""

    def __init__(self) -> None:
        self.share, self.plugged, self.card, self.own = 0.0, True, set[int](), {7}
        self.hour, self.asleep = 12, 0.0
        self._used = self._all = 0

    def processors(self) -> tuple[int, int]:
        self._used += round(1000 * self.share)
        self._all += 1000
        return self._used, self._all

    def watch(self, own: Any = None) -> quiet.Watch:
        machine = quiet.Machine(
            processors=self.processors, plugged_in=lambda: self.plugged,
            card=lambda: set(self.card), ours=lambda: set(self.own),
            slept=lambda: self.asleep, now=lambda: datetime(2026, 12, 24, self.hour),
            own=own or (lambda: 0.0),
        )  # fmt: skip
        return quiet.Watch(RULES, machine)

    def minutes(self, watch: quiet.Watch, count: int, share: float | None = None) -> None:
        self.share = self.share if share is None else share
        for _ in range(count):
            watch.look()


def test_it_starts_only_after_a_calm_stretch_15_minutes_by_day_and_5_at_night() -> None:
    made = Made()
    watch = made.watch()
    made.minutes(watch, 15, share=0.1)
    assert "calm for some minutes first" in watch.waits_for()  # 15 looks are 14 minutes.
    made.minutes(watch, 1)
    assert watch.waits_for() == ""
    made.hour, night = 23, made.watch()
    made.minutes(night, 6, share=0.1)
    assert night.waits_for() == ""


def test_a_short_burst_in_a_long_calm_is_not_calm() -> None:
    """Averaged over 15 minutes it would be. Somebody was building for 5 of them."""
    made = Made()
    watch = made.watch()
    made.minutes(watch, 6, share=0.05)
    made.minutes(watch, 5, share=0.6)
    made.minutes(watch, 5, share=0.05)
    assert watch.waits_for() == "other work uses the processors"
    made.minutes(watch, 12, share=0.05)
    assert watch.waits_for() == ""


def test_it_waits_for_the_plug_and_for_a_free_card() -> None:
    made = Made()
    watch = made.watch()
    made.minutes(watch, 16, share=0.05)
    made.plugged = False
    assert watch.waits_for() == "the computer is not plugged in"
    made.plugged, made.card = True, {7, 99}  # Our own server and somebody else's work.
    assert watch.waits_for() == "other work needs the graphics card"
    made.card = {7}
    assert watch.waits_for() == ""


def test_it_gives_the_computer_back_for_each_of_four_reasons() -> None:
    made = Made()
    watch = made.watch()
    made.minutes(watch, 3, share=0.9)
    assert watch.must_stop() == ""  # Three busy minutes are not five.
    made.minutes(watch, 3)
    assert watch.must_stop() == "other work needs the processors"
    watch.fresh()
    made.minutes(watch, 6, share=0.3)  # Our own work, and no more.
    assert watch.must_stop() == ""
    made.card = {7, 99}
    assert watch.must_stop() == "other work needs the graphics card"
    made.card, made.plugged = {7}, False
    assert watch.must_stop() == "the computer is not plugged in"
    made.plugged, made.asleep = True, 600.0
    assert watch.must_stop() == "the computer slept"


def test_a_card_that_cannot_be_asked() -> None:
    made = Made()
    watch = made.watch()
    made.minutes(watch, 16, share=0.05)
    watch.machine.card = lambda: None
    assert "cannot be asked" in watch.waits_for() and "cannot be asked" in watch.blind()


SERVER, RUNNER, GAME = 100, 101, 500


def test_a_model_server_of_another_account_is_known_if_it_is_the_only_one() -> None:
    """The standard installation on Linux. A review found the card unwatched there, and a wait
    that never ended because our own loaded model counted as somebody else's work."""
    parents = {SERVER: 1, RUNNER: SERVER, GAME: 1}

    def ours(servers: set[int]) -> set[int] | None:
        return quiet.our_servers(
            [11434],
            by_port=lambda port: set(),  # Another account's server does not show its port to us.
            servers=lambda: servers,
            with_children=lambda roots: quiet.family(roots, parents),
        )

    assert ours({SERVER}) == {SERVER, RUNNER}
    made = Made()
    watch = made.watch()
    watch.machine.ours = lambda: ours({SERVER})
    made.card = {RUNNER}  # Our own model is loaded.
    made.minutes(watch, 16, share=0.05)
    assert watch.waits_for() == "" and watch.must_stop() == ""  # It no longer waits for itself.
    made.card = {RUNNER, GAME}
    assert watch.must_stop() == "other work needs the graphics card"  # And it no longer misses it.
    assert watch.waits_for() == "other work needs the graphics card"
    assert watch.blind() == ""


def test_with_several_model_servers_it_says_that_it_does_not_watch_the_card() -> None:
    by_port = {"by_port": lambda port: set[int]()}
    assert quiet.our_servers([11434], servers=lambda: {100, 200}, **by_port) is None
    assert quiet.our_servers([11434], servers=lambda: set(), **by_port) is None
    made = Made()
    watch = made.watch()
    watch.machine.ours = lambda: None
    made.card = {GAME}
    made.minutes(watch, 16, share=0.05)
    assert watch.must_stop() == "" and watch.waits_for() == ""  # Not judged, in neither way.
    assert "does NOT watch the graphics card" in watch.blind()
    # A server of our own account is found by its port, whatever else runs here.
    found = quiet.our_servers(
        [11435],
        by_port=lambda port: {7},
        servers=lambda: {100, 200},
        with_children=lambda roots: set(roots) | {8},
    )
    assert found == {7, 8}


def test_this_machines_model_servers_are_read_without_extra_rights() -> None:
    assert all(isinstance(one, int) for one in quiet.model_servers())
    stand_in = subprocess.Popen(["bash", "-c", "exec -a /opt/x/ollama sleep 30", "bash", "serve"])
    try:
        time.sleep(0.3)
        assert stand_in.pid not in quiet.model_servers()  # `sleep 30` is no server.
    finally:
        stand_in.kill()
        stand_in.wait()


PMON = """# gpu         pid   type     sm    mem    enc    dec    jpg    ofa    command
# Idx           #    C/G      %      %      %      %      %      %    name
    0       5189     G      -      -      -      -      -      -    Xorg
    0       6001     G      3      1      -      -      -      -    gnome-shell
    0       7002     G     85     40      -      -      -      -    game.x86_64
    0     321234     C     93     99      -      -      -      -    llama-server
    0       8003   C+G      0      2      -      -      -      -    blender
    0          -     -      -      -      -      -      -      -    -
"""


def test_a_game_counts_and_the_desktop_does_not() -> None:
    """The list of programs that compute leaves a game out. The table of all programs has it."""
    # 8003 draws and computes, as a browser can, and is idle: it counts as little as the desktop.
    assert quiet.really_using(PMON) == {7002, 321234}
    assert quiet.really_using(PMON, graphics=2) == {6001, 7002, 321234}  # The limit is a setting.
    assert quiet.really_using(PMON.replace("C+G      0", "C+G     35")) == {7002, 321234, 8003}
    assert quiet.Rules().graphics == quiet.GRAPHICS == 20
    assert quiet.really_using("") == set()
    made = Made()
    watch = made.watch()
    made.own, made.card = {321234}, quiet.really_using(PMON)
    assert watch.must_stop() == "other work needs the graphics card"
    made.card = quiet.really_using("\n".join(PMON.splitlines()[:4] + PMON.splitlines()[5:6]))
    assert made.card == {321234} and watch.must_stop() == ""  # Only the desktop and ourselves.


def test_our_own_server_and_what_it_started_are_known() -> None:
    parents = {10: 1, 11: 10, 12: 11, 20: 1, 21: 20}
    assert quiet.family([10], parents) == {10, 11, 12}
    assert quiet.family([], parents) == set()
    assert os.getpid() in quiet.family([os.getppid()])  # The real table of this machine.


async def test_the_time_of_a_pause_counts_against_nobody(tmp_path: Path) -> None:
    gate, clock = pause.Gate(), Clock(tmp_path)
    clock.tick("c1")
    before = pause.now()
    gate.close("other work needs the processors")
    await asyncio.sleep(0.3)
    assert pause.now() - before < 0.05  # The clock stands still.
    gate.close("the computer is not plugged in")  # Another reason is not another pause.
    await asyncio.sleep(0.2)
    gate.open()
    clock.tick("c1")
    used = clock.checks
    assert used.step < 0.1 and clock.today(used) < 0.1 and gate.pauses == 1
    little = Budgets(step=0.005, day=0.005, whole=0.005)  # 0.3 seconds each.
    assert not clock.over(Limits(checks=little))
    await asyncio.sleep(0.4)
    clock.tick("c1")
    assert used.step >= 0.35 and clock.over(Limits(checks=Budgets(step=0.005, day=1, whole=1)))


async def test_an_agent_that_waits_at_the_gate_is_not_cut_off_as_idle(tmp_path: Path) -> None:
    """Its turn may be silent for 0.2 seconds. The pause lasts longer, and is nobody's time."""
    gate, cancelled = pause.Gate(), list[str]()

    class Waiting:
        async def prompt(self, session: str, text: str) -> AsyncIterator[Any]:
            await gate.wait()  # As its request does at the proxy.
            yield TurnEnded(reason="finished")

        async def cancel(self, session: str) -> None:
            cancelled.append(session)

        async def stop(self) -> None:
            cancelled.append("stopped")

    gate.close("other work needs the processors")
    limits = TurnLimits(wall=0.4, idle=0.2, poll=0.05)
    turn = asyncio.create_task(
        run_turn(Waiting(), "s", "go", lambda call: "allow", limits)  # type: ignore[arg-type]
    )
    await asyncio.sleep(0.8)
    assert not turn.done() and not cancelled
    gate.open()
    result = await asyncio.wait_for(turn, 5)
    assert result.stopped_by == "agent" and not cancelled
    # Without a pause, the same silence is cut off as it always was.
    silent = asyncio.create_task(asyncio.sleep(5))

    class Silent(Waiting):
        async def prompt(self, session: str, text: str) -> AsyncIterator[Any]:
            with contextlib.suppress(asyncio.CancelledError):
                await silent
            yield TurnEnded(reason="cancelled")

        async def cancel(self, session: str) -> None:
            silent.cancel()

    result = await asyncio.wait_for(
        run_turn(Silent(), "s", "go", lambda call: "allow", limits),  # type: ignore[arg-type]
        5,
    )
    assert result.stopped_by == "idle_timeout"


async def test_a_request_waits_at_the_gate_and_one_under_way_ends() -> None:
    seen: list[str] = []
    release = asyncio.Event()

    async def handle(request: web.Request) -> web.Response:
        seen.append("began")
        await release.wait()
        seen.append("ended")
        return web.json_response({"ok": True})

    app = web.Application()
    app.router.add_route("*", "/{path:.*}", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    gate = pause.Gate()
    upstream = replace(ANTHROPIC, base_url=f"http://127.0.0.1:{runner.addresses[0][1]}")
    proxy = CredentialProxy(upstream, SecretStr(NO_KEY), model="here:9b", gate=gate.wait)
    base = await proxy.listen_tcp()
    body = b'{"model": "here:9b", "messages": []}'
    try:
        async with aiohttp.ClientSession(base, headers={"x-api-key": proxy.placeholder}) as agent:

            async def ask() -> int:
                async with agent.post("/v1/messages", data=body) as reply:
                    return reply.status

            first = asyncio.create_task(ask())
            await asyncio.sleep(0.1)
            gate.close("other work needs the graphics card")
            second = asyncio.create_task(ask())
            await asyncio.sleep(0.2)
            assert seen == ["began"]  # The second one has not reached the model.
            release.set()
            assert await first == 200  # What was under way ends as usual.
            await asyncio.sleep(0.1)
            assert seen == ["began", "ended"] and not second.done()
            # Somebody without our token does not wait, and learns nothing.
            async with aiohttp.ClientSession(base) as other:
                async with other.post("/v1/messages", data=body) as reply:
                    assert reply.status == 401
            gate.open()
            assert await asyncio.wait_for(second, 5) == 200
    finally:
        await proxy.close()
        await runner.cleanup()


class Scripted:
    """A watch that says what a test tells it to."""

    def __init__(self, rules: quiet.Rules) -> None:
        self.rules, self.waiting, self.stopping, self.looks = rules, "", "", 0

    def look(self) -> None:
        self.looks += 1

    def fresh(self) -> None:
        pass

    def waits_for(self) -> str:
        return self.waiting

    def must_stop(self) -> str:
        return self.stopping


async def until(what: Any, seconds: float = 3) -> None:
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, "it did not happen"
        await asyncio.sleep(0.01)


async def test_it_pauses_and_goes_on_only_after_the_calm(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    watch, gate, told = Scripted(quiet.Rules(every=0.01, soon=0)), pause.Gate(), list[str]()
    watch.waiting = "other work uses the processors"
    mark = tmp_path / "paused"
    watch.blind = lambda: "it does NOT watch the graphics card"  # type: ignore[attr-defined]
    task = asyncio.create_task(cli._quietly(watch, gate, tmp_path, tell=told.append))  # type: ignore[arg-type]
    await asyncio.sleep(0.1)
    assert gate.why  # It does not even start while somebody else is at work.
    watch.waiting = ""
    await until(lambda: not gate.why)
    watch.stopping = "other work needs the graphics card"
    await until(lambda: gate.why and mark.exists())
    assert mark.read_text() == "other work needs the graphics card"
    watch.stopping, watch.waiting = "", "the processors have to be calm for some minutes first"
    await asyncio.sleep(0.1)
    assert gate.why  # The other work is over, and the calm stretch is not.
    watch.waiting = ""
    await until(lambda: not gate.why and not mark.exists())
    task.cancel()
    said = capsys.readouterr().out
    assert "paused, other work needs the graphics card" in said and "Nothing is lost" in said
    # What it waits for is always said, each reason once.
    assert said.count("it waits, because other work uses the processors.") == 1
    assert "it waits, because the processors have to be calm for some minutes first." in said
    assert said.count("so the build goes on") == 2 and not told
    assert "Quiet mode: it does NOT watch the graphics card." in said and "experimental" in said


async def test_after_three_quick_pauses_it_stays_paused_tells_the_owner_and_waits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """It once ended the build here. A pause is nobody's failure, so the build stays alive."""
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    watch, gate, told = Scripted(quiet.Rules(every=0.01, soon=10)), pause.Gate(), list[str]()
    watch.stopping = "other work needs the processors"  # As our own load would look.
    task = asyncio.create_task(cli._quietly(watch, gate, tmp_path, tell=told.append))  # type: ignore[arg-type]
    await until(lambda: (tmp_path / "waits").exists())
    await asyncio.sleep(0.2)
    assert not task.done() and gate.why  # Not ended, and not going on by itself either.
    assert told == ["paused"] and gate.pauses == 1 + 3
    assert "facilitator resume" in (tmp_path / "paused").read_text()
    watch.stopping = ""  # Calm now. It still waits for the owner.
    await asyncio.sleep(0.2)
    assert gate.why and told == ["paused"]
    (tmp_path / "go-on").touch()  # What `facilitator resume` leaves.
    await until(lambda: not gate.why)
    assert not (tmp_path / "waits").exists() and not (tmp_path / "go-on").exists()
    task.cancel()
    assert "you let it go on" in capsys.readouterr().out
    assert notices.TEXT["paused"] == (
        "A build is paused and waits for you. To see why: facilitator status"
    )


def test_resume_is_the_owners_word_and_does_nothing_without_a_waiting_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    project = tmp_path / "game"
    project.mkdir()
    build = planned(project, PLAN)
    assert cli.main(["resume", str(project)]) == 0
    assert "No build of this project waits" in capsys.readouterr().out
    assert not (build.folder / "go-on").exists()
    (build.folder / "waits").touch()
    assert cli.main(["resume", str(project)]) == 0
    assert (build.folder / "go-on").exists()


class Server:
    """A stand-in for a model server: what it has loaded, and every request that it got."""

    def __init__(self, loaded: dict[str, str] | None = None) -> None:
        self.loaded, self.asked, self.fails = dict(loaded or {}), list[tuple[str, Any]](), False

    def __call__(self, url: str, body: dict[str, object] | None = None, seconds: float = 0) -> Any:
        self.asked.append((url.rsplit("/", 1)[1], body))
        if self.fails:
            raise OSError("no answer")
        if body is not None:
            self.loaded.pop(f"{body['model']}", None)
            return {}
        return {"models": [{"name": k, "expires_at": v} for k, v in self.loaded.items()]}

    def unloads(self) -> list[Any]:
        return [body for path, body in self.asked if path == "generate"]


def test_the_card_is_freed_only_of_a_model_that_this_build_loaded_and_nobody_else_uses() -> None:
    slept: list[float] = []
    # 1. Ours: not there before our first request, and nobody used it while we watched.
    server = Server()
    ours = quiet.Loaded("127.0.0.1:1", "here:9b", server, watch=30)
    ours.before()
    server.loaded["here:9b"] = "22:05"
    said = ours.free(lambda: True, slept.append)
    assert "was taken off the card" in said and slept == [30]
    assert server.unloads() == [{"model": "here:9b", "keep_alive": 0}]
    assert all(body is None or body["model"] == "here:9b" for _, body in server.asked)
    # 2. It was loaded before this build started: somebody else's, so it stays.
    server = Server({"here:9b": "22:05"})
    theirs = quiet.Loaded("127.0.0.1:1", "here:9b", server)
    theirs.before()
    assert "it was loaded before this build started" in theirs.free(lambda: True, slept.append)
    assert not server.unloads()
    # 3. Ours, but somebody else asked it during the pause: the server moved its time on.
    server = Server()
    shared = quiet.Loaded("127.0.0.1:1", "here:9b", server)
    shared.before()
    server.loaded["here:9b"] = "22:05"
    used = lambda _: server.loaded.update({"here:9b": "22:09"})  # noqa: E731
    assert "something else used it during the pause" in shared.free(lambda: True, used)
    assert not server.unloads()
    # 4. The server did not say who loaded it: not sure, so it stays, and it says so.
    server = Server()
    server.fails = True
    unknown = quiet.Loaded("127.0.0.1:1", "here:9b", server)
    unknown.before()
    server.fails = False
    assert "did not say who loaded it" in unknown.free(lambda: True, slept.append)
    assert not server.unloads()
    # 5. A request of our own is still out: unloading now would only load it again.
    server = Server()
    busy = quiet.Loaded("127.0.0.1:1", "here:9b", server)
    busy.before()
    server.loaded["here:9b"] = "22:05"
    assert "a request of our own did not end" in busy.free(lambda: False, slept.append, patience=3)
    assert not server.unloads()
    # 6. The build went on while it watched: the model is needed again, so it stays.
    state = iter([True, False])
    assert "the build went on" in busy.free(lambda: next(state), slept.append)
    # 7. The server fails in the middle: nothing is unloaded on a guess.
    server.fails = True
    assert "did not answer clearly" in busy.free(lambda: True, slept.append)
    assert not server.unloads()
    # A name without a tag is the server's ":latest".
    server = Server()
    plain = quiet.Loaded("127.0.0.1:1", "here", server)
    plain.before()
    server.loaded["here:latest"] = "22:05"
    assert "was taken off the card" in plain.free(lambda: True, slept.append)


def test_the_tools_own_load_is_not_other_work() -> None:
    made = Made()
    own = [0.0]
    watch = made.watch(own=lambda: own[0])

    def minutes(count: int, share: float, ours: float) -> None:
        for _ in range(count):
            own[0] += ours * 10  # Seconds of our own work in a look of 1,000 ticks.
            made.minutes(watch, 1, share)

    minutes(16, 0.1, 0.0)
    assert watch.waits_for() == ""
    minutes(6, 0.9, 0.8)  # Very busy, and nearly all of it is the build itself.
    assert watch.must_stop() == ""
    minutes(6, 0.9, 0.2)  # As busy, and now most of it is somebody else.
    assert watch.must_stop() == "other work needs the processors"
    # Where its own load cannot be told, all of it counts as other work, as before.
    blind = made.watch()
    made.minutes(blind, 6, 0.9)
    assert blind.must_stop() == "other work needs the processors"


def test_own_processor_time_is_read_for_this_program_and_grows_only() -> None:
    before = quiet.used_by([os.getpid()])
    sum(i * i for i in range(2_000_000))
    assert quiet.used_by([os.getpid()]) > before
    assert quiet.used_by([2**22 + 12345]) == 0.0  # A program that is not there.
    child = subprocess.Popen(
        ["bash", "-c", "exec -a docker sleep 30", "run", "--name", "facilitator-test"]
    )
    child.kill()
    child.wait()
    asking = [False]
    own = quiet.Own([1], lambda: asking[0])
    first = own.look()
    sum(i * i for i in range(2_000_000))
    assert own.look() > first
    assert quiet.used_by_containers(set()) == 0.0


async def test_a_local_request_is_taken_back_some_time_into_a_pause_and_a_paid_one_is_not() -> None:
    """So the longest wait for the computer is known, even if the model says nothing."""
    release = asyncio.Event()

    async def slow(request: web.Request) -> web.StreamResponse:
        await release.wait()
        return web.json_response({"ok": True})

    app = web.Application()
    app.router.add_post("/v1/messages", slow)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = runner.addresses[0][1]
    gate = pause.Gate()
    local = replace(ANTHROPIC, base_url=f"http://127.0.0.1:{port}")
    proxy = CredentialProxy(
        local, SecretStr(NO_KEY), model="here:9b",
        gate=gate.wait, paused_for=gate.held, grace=0.3,
    )  # fmt: skip
    body = {"model": "here:9b", "max_tokens": 8, "messages": []}
    url = await proxy.listen_tcp()
    headers = {"x-api-key": proxy.placeholder}
    try:
        async with aiohttp.ClientSession() as http:
            asked = asyncio.create_task(http.post(f"{url}/v1/messages", json=body, headers=headers))
            await until(lambda: proxy.active == 1)
            gate.close("other work needs the processors")
            reply = await asyncio.wait_for(asked, 5)  # Well before the model answers.
            assert reply.status == 503 and "ask again" in await reply.text()
            assert proxy.active == 0 and not proxy.closed
            again = asyncio.create_task(http.post(f"{url}/v1/messages", json=body, headers=headers))
            await asyncio.sleep(0.5)
            assert not again.done() and proxy.active == 0  # It waits at the gate.
            release.set()
            gate.open()
            assert (await asyncio.wait_for(again, 5)).status == 200
    finally:
        gate.open()
        await proxy.close()
        await runner.cleanup()


async def test_a_question_to_the_check_writer_is_taken_back_and_asked_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli, "GRACE", 0.2)
    gate, calls, under_way = pause.Gate(), list[str](), [0]
    release = asyncio.Event()

    async def ask() -> str:
        calls.append("asked")
        assert under_way[0] == 1
        if len(calls) == 1:
            await release.wait()  # The model says nothing for a long time.
        return "the checks"

    asked = asyncio.create_task(cli.patiently(ask, gate, under_way))
    await until(lambda: calls == ["asked"])
    gate.close("other work needs the graphics card")
    await until(lambda: under_way[0] == 0, 5)  # Taken back, so nothing of ours is at work.
    await asyncio.sleep(0.2)
    assert calls == ["asked"] and not asked.done()
    gate.open()
    assert await asyncio.wait_for(asked, 5) == "the checks"
    assert calls == ["asked", "asked"] and under_way[0] == 0


async def test_a_turn_that_a_pause_broke_is_asked_again_and_is_not_the_agents_failure() -> None:
    """Codex may give up a request that waited for hours. That is not its failure."""
    gate, heard = pause.Gate(), list[str]()

    class GivesUp:
        async def prompt(self, session: str, text: str) -> AsyncIterator[Any]:
            heard.append(text)
            if len(heard) == 1:
                gate.close("other work needs the processors")
                gate.open()
                yield TurnEnded(reason="error")
            else:
                yield TurnEnded(reason="finished")

        async def cancel(self, session: str) -> None: ...

        async def stop(self) -> None: ...

    limits = TurnLimits(wall=5, idle=5, poll=0.05)
    turn = await session_module._unpaused(
        GivesUp(),  # type: ignore[arg-type]
        "s", "build the step", lambda call: "allow", limits, lambda: False,
    )  # fmt: skip
    assert turn.ended.reason == "finished" and len(heard) == 2
    assert "Nothing is wrong" in heard[1] and "did not get through" in heard[1]
    # Without a pause, an error is the agent's own, and it is not asked again.
    heard.clear()
    heard.append("so that the next one is the second")

    class Fails(GivesUp):
        async def prompt(self, session: str, text: str) -> AsyncIterator[Any]:
            heard.append(text)
            yield TurnEnded(reason="error")

    turn = await session_module._unpaused(
        Fails(),  # type: ignore[arg-type]
        "s", "build the step", lambda call: "allow", limits, lambda: False,
    )  # fmt: skip
    assert turn.ended.reason == "error" and len(heard) == 2
    # A reply of the model server that could not be read is excused in the same way.
    heard.clear()

    class Unread(GivesUp):
        async def prompt(self, session: str, text: str) -> AsyncIterator[Any]:
            heard.append(text)
            if len(heard) == 1:
                pause.excuse()
                yield TurnEnded(reason="error")
            else:
                yield TurnEnded(reason="finished")

    turn = await session_module._unpaused(
        Unread(),  # type: ignore[arg-type]
        "s", "build the step", lambda call: "allow", limits, lambda: False,
    )  # fmt: skip
    assert turn.ended.reason == "finished" and "could not be read" in heard[1]


async def test_a_command_of_the_agent_is_frozen_some_time_into_a_pause_and_goes_on_after() -> None:
    """It had no limit: a long command kept the processors busy for as long as it liked."""
    done: list[str] = []

    class Command:
        @asynccontextmanager
        async def frozen(self) -> AsyncIterator[None]:
            done.append("frozen")
            try:
                yield
            finally:
                done.append("goes on")

    class Agent:
        command = Command()

    gate = pause.Gate()
    task = asyncio.create_task(cli._held_still(Agent(), gate, after=0.3))
    await asyncio.sleep(0.2)
    assert not done  # No pause, so nothing is frozen.
    gate.close("other work needs the processors")
    await asyncio.sleep(0.15)
    assert not done  # A short pause: the command may still end by itself.
    await until(lambda: done == ["frozen"])
    await asyncio.sleep(0.3)
    assert done == ["frozen"]  # Frozen for the whole pause, and ended by nobody.
    gate.open()
    await until(lambda: done == ["frozen", "goes on"])

    class Taken(Command):  # The checks of a step hold it frozen already.
        @asynccontextmanager
        async def frozen(self) -> AsyncIterator[None]:
            done.append("was frozen already")
            raise RuntimeError("could not freeze container")
            yield

    Agent.command = Taken()
    other = asyncio.create_task(cli._held_still(Agent(), gate, after=0.1))
    gate.close("other work needs the processors")
    await until(lambda: "was frozen already" in done)
    await asyncio.sleep(0.3)
    gate.open()
    await asyncio.sleep(0.3)
    assert done.count("was frozen already") == 1 and not other.done()  # And it did not unfreeze it.
    for one in (task, other):
        one.cancel()
    await cli._held_still("an agent without a container", gate)


async def test_a_pause_freezes_only_the_container_that_this_build_started(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Never a container of another build, of another project or of anybody else."""
    asked: list[tuple[str, ...]] = []

    async def docker(*args: str) -> int:  # A stand-in. No real container is touched.
        asked.append(args)
        return 0

    monkeypatch.setattr(sandbox_module, "_docker", docker)
    ours = sandbox_module.Sandbox(clone=tmp_path).command(["agent"], {})
    theirs = sandbox_module.Sandbox(clone=tmp_path).command(["agent"], {})
    name = ours.argv[ours.argv.index("--name") + 1]
    other = theirs.argv[theirs.argv.index("--name") + 1]
    assert (
        name != other and name.startswith("facilitator-") and len(name) == len("facilitator-") + 12
    )

    class Agent:
        command = ours

    gate = pause.Gate()
    task = asyncio.create_task(cli._held_still(Agent(), gate, after=0.1))
    gate.close("other work needs the processors")
    await until(lambda: asked == [("pause", name)])
    gate.open()
    await until(lambda: asked == [("pause", name), ("unpause", name)])
    task.cancel()
    # Only its own name was ever given to Docker: no list, no pattern, and not the other one.
    assert all(args[1:] == (name,) for args in asked) and other not in str(asked)


def test_the_sleep_lock_ends_with_the_program_that_took_it() -> None:
    """Two of our locks were once left behind for a day, after their program was killed."""
    command = quiet.lock_command(1234)
    assert command[:2] == ["systemd-inhibit", "--what=sleep:idle"]
    assert command[-4:] == ["tail", "--pid=1234", "-f", os.devnull]
    owner = subprocess.Popen(["sleep", "30"])
    awake = quiet.Awake(["tail", f"--pid={owner.pid}", "-f", os.devnull])
    awake.hold(True)
    assert awake.lock is not None and awake.lock.poll() is None
    owner.kill()  # Killed outright: it cannot tidy up after itself.
    owner.wait()
    assert awake.lock.wait(10) == 0  # The lock is gone by itself.
    awake.hold(True)
    awake.hold(False)
    assert awake.lock is None
    assert quiet.Awake(["no-such-program-here"]).possible is False


async def test_a_quiet_build_holds_the_agent_the_checks_and_the_check_writer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    here = setup.Model("here:9b", "", address="127.0.0.1:1", api="ollama")
    monkeypatch.setattr(
        setup, "find", lambda **_: setup.Found((), (here,), setup.Hardware((), 0, 0))
    )
    monkeypatch.setattr(setup, "load", lambda _: chosen())
    project = tmp_path / "game"
    project.mkdir()
    (project / "a.py").write_text("")
    given: list[dict[str, Any]] = []

    @asynccontextmanager
    async def claude(*args: Any, **more: Any) -> AsyncIterator[Any]:
        given.append(more)
        yield "adapter", None

    async def run(self: b.Build, _: Any, start_agent: Any, *__: Any, **more: Any) -> Any:
        async with start_agent():
            await asyncio.wait_for(more["gate"](), 5)  # Held until the made-up machine is calm.
            return Ended("steps_done")

    monkeypatch.setattr(cli, "sandboxed_claude", claude)
    monkeypatch.setattr(b.Build, "run", run)
    monkeypatch.setattr(quiet.Awake, "hold", lambda self, wanted: None)
    watch = Scripted(quiet.Rules(every=0.01))
    watch.waiting = "other work uses the processors"
    build = planned(project, PLAN)
    started = asyncio.create_task(cli._start(build, project, notify=False, watch=watch))  # type: ignore[arg-type]
    await asyncio.sleep(0.2)
    assert not started.done()
    watch.waiting = ""
    assert await asyncio.wait_for(started, 5) == 0
    assert given[0]["gate"] is not None
    assert "waiting for a calm stretch before it starts" in capsys.readouterr().out
    before = pause.now()
    await asyncio.sleep(0.05)
    assert pause.now() > before  # After the run the clock goes again.
