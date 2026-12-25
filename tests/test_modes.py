"""Free only: no paid model, no code that leaves, no key. Three locks, and each holds alone."""

import asyncio
import gzip
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from aiohttp import web
from pydantic import SecretStr
from test_build import PLAN, chosen, planned

from facilitator import cli, pause
from facilitator.agents.sandboxed import CodeWouldLeave, sandboxed_claude, sandboxed_codex
from facilitator.core import build as b
from facilitator.core import modes, setup
from facilitator.core import paid as p
from facilitator.core.coordinator import Ended
from facilitator.workspace.credential_proxy import ANTHROPIC, NO_KEY, OPENAI, CredentialProxy
from facilitator.workspace.exact import Refused
from facilitator.workspace.spending import PRICES, Spending
from facilitator.workspace.whereabouts import Replies, Unreadable, cloud_off, still

KEY = "sk-ant-api03-" + "pretend" * 5
PAID = next(iter(PRICES))
HERE = setup.Model("here:9b", "", address="127.0.0.1:1", api="ollama")


@pytest.mark.parametrize(
    ("models", "mode"),
    [
        (None, "free only"),
        ({}, "free only"),
        ({"allow_cloud": True}, "free only"),
        ({"allow_cloud": True, "cost": "the best"}, "free only"),
        ({"allow_cloud": True, "cost": 3}, "free only"),
        ({"cost": "best quality"}, "free only"),  # Half allowed is not allowed.
        ({"allow_cloud": "yes", "cost": "best quality"}, "free only"),
        ({"allow_cloud": True, "cost": "balanced"}, "balanced"),
        ({"allow_cloud": True, "cost": "best quality"}, "best quality"),
    ],
)
def test_whatever_is_missing_or_half_allowed_is_free_only(models: Any, mode: str) -> None:
    assert modes.of({} if models is None else {"models": models}) == mode


def test_a_mode_that_costs_is_never_saved_without_the_cloud(tmp_path: Path) -> None:
    wrong = setup.Setup("claude", "", "simple", {}, allow_cloud=False, cost="best quality")
    setup.save(wrong, tmp_path / "config.toml")
    assert setup.load(tmp_path / "config.toml")["models"]["cost"] == "free only"  # type: ignore[index]


def test_free_only_is_what_enter_gives_and_all_three_are_shown(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def never(_prompt: str) -> str:
        raise AssertionError("a project without the cloud has nothing to choose")

    assert cli.cost_mode(never, allow_cloud=False) == "free only"
    assert cli.cost_mode(lambda _: "", allow_cloud=True) == "free only"
    assert cli.cost_mode(lambda _: "", allow_cloud=True, saved="balanced") == "balanced"
    said = capsys.readouterr().out
    for mode in modes.MODES:
        assert f"{mode}\n      {modes.TOLD[mode][0]}\n      {modes.TOLD[mode][1]}" in said
    assert "not measured" in modes.TOLD["free only"][1]  # No quality is claimed without a score.


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(
        setup, "find", lambda **_: setup.Found((), (HERE,), setup.Hardware((), 0, 0))
    )
    monkeypatch.setattr(setup, "load", lambda _: chosen())  # It says nothing of a mode.
    (tmp_path / "game").mkdir()
    return tmp_path / "game"


@pytest.mark.parametrize(
    ("ram", "free", "per_token", "why"),
    [(64, 60, 2**17, ""), (64, 8, 2**17, "not enough free memory"), (16, 16, 2**17, "too large"),
     (64, 60, 0, "does not say enough")],
)  # fmt: skip
def test_a_build_does_not_start_with_a_model_that_overloads_the_machine(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    ram: int, free: int, per_token: int, why: str,
) -> None:  # fmt: skip
    """Also if it was chosen on another day, or by hand in the file."""
    large = replace(HERE, size=15 * 2**30, context=2**17, per_token=per_token)
    found = setup.Found((), (large,), setup.Hardware((), ram * 1024, free * 1024))
    monkeypatch.setattr(setup, "find", lambda **_: found)
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("it asked something first"))
    if why:
        assert cli.main(["start", str(project)]) == 1
        assert why in capsys.readouterr().err
    else:
        assert cli.chosen(project, paid=False)[2] == large


def no_key() -> SecretStr:
    raise AssertionError("the key was read in a project that is free only")


def test_lock_one_a_paid_model_is_refused_before_any_question_or_key(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def never(_prompt: str) -> str:
        raise AssertionError("a question was asked")

    monkeypatch.setattr("builtins.input", never)
    monkeypatch.setattr(p, "key", no_key)
    p.keep_key(KEY)  # It is on the machine, and still nothing reads it.
    build = planned(project, PLAN, sign=False)
    assert cli.main(["start", str(project), "--paid", PAID, "--limit", "5"]) == 1
    said = capsys.readouterr().err
    assert "This project is free only, so no paid model is used" in said
    assert p.paid(build.folder) is None


async def test_lock_one_holds_for_a_sum_that_was_allowed_before(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The owner allowed a paid model once, and set the project to free only afterwards."""
    monkeypatch.setattr(p, "key", no_key)
    build = planned(project, PLAN)
    p.allow(build.folder, p.Paid(model=PAID, dollars=5))
    with pytest.raises(modes.NotFree, match="not even one that was allowed before"):
        cli.chosen(project, paid=True)
    with pytest.raises(modes.NotFree):
        await cli._start(build, project)
    assert p.spending(build.folder).spent == 0


class Server:
    """A model server on this machine, which counts what reaches it."""

    def __init__(self) -> None:
        self.seen: list[str] = []
        self.url = ""

    async def handle(self, request: web.Request) -> web.Response:
        body = await request.read()
        self.seen.append(json.loads(body)["model"] if body else request.path)
        return web.json_response({"ok": True})


@pytest.fixture
async def server() -> AsyncIterator[Server]:
    state = Server()
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", state.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    state.url = f"http://127.0.0.1:{runner.addresses[0][1]}"
    yield state
    await runner.cleanup()


def free(url: str, **changed: Any) -> CredentialProxy:
    given: dict[str, Any] = {"api_key": SecretStr(NO_KEY), "model": "here:9b", "free": True}
    return CredentialProxy(replace(ANTHROPIC, base_url=url), **(given | changed))


async def test_lock_two_the_proxy_does_not_start_for_anything_that_is_not_free(
    server: Server, tmp_path: Path
) -> None:
    money = Spending.create(tmp_path / "spending.json", 5)
    for proxy, why in (
        (free(ANTHROPIC.base_url), "api.anthropic.com is not this machine"),
        (free(OPENAI.base_url), "api.openai.com is not this machine"),
        (free("http://192.168.1.20:11434"), "192.168.1.20 is not this machine"),
        (free(server.url, spending=money), "something could be spent"),
        (free(server.url, api_key=SecretStr(KEY)), "a key was given"),  # The third lock.
        (free(server.url, model=None), "no single model was named"),
        (free(server.url, model="big:cloud"), "its name says that it runs in the cloud"),
    ):
        with pytest.raises(Refused, match=why) as refused:
            await proxy.listen_tcp()
        assert KEY not in str(refused.value)
        await proxy.close()
    assert not server.seen


async def test_lock_two_an_agent_that_asks_for_a_paid_model_reaches_nobody(server: Server) -> None:
    """The agent writes its own requests. Here it names a paid model, in every way that we know."""
    proxy = free(server.url)
    base = await proxy.listen_tcp()
    headers = {"x-api-key": proxy.placeholder}
    try:
        async with aiohttp.ClientSession(base, headers=headers) as agent:

            async def asks(body: bytes, **more: str) -> int:
                async with agent.post("/v1/messages", data=body, headers=more) as reply:
                    return reply.status

            def naming(model: object) -> bytes:
                return json.dumps({"model": model, "messages": []}).encode()

            assert await asks(naming("here:9b")) == 200
            assert server.seen == ["here:9b"]
            for body in (
                naming(PAID),
                naming("big:cloud"),
                naming(None),
                naming(["here:9b", PAID]),
                b'{"model": "here:9b", "model": "%s"}' % PAID.encode(),  # Said twice.
                b"{}",
                b"not json",
            ):
                assert await asks(body) == 403
            packed = gzip.compress(naming(PAID))
            assert await asks(packed, **{"Content-Encoding": "gzip"}) == 403
            assert server.seen == ["here:9b"]
            # Whatever changes the proxy while it runs, it does not open.
            proxy.upstream = ANTHROPIC
            assert await asks(naming("here:9b")) == 403
            proxy.upstream = replace(ANTHROPIC, base_url=server.url)
            proxy.api_key = SecretStr(KEY)
            assert await asks(naming("here:9b")) == 403
            proxy.api_key = SecretStr(NO_KEY)
            proxy.model = None
            assert await asks(naming(PAID)) == 403
            assert server.seen == ["here:9b"]
            assert [one.forwarded for one in proxy.records].count(True) == 1
    finally:
        await proxy.close()


async def test_lock_two_no_agent_starts_with_the_cloud_in_a_free_project(tmp_path: Path) -> None:
    local = replace(ANTHROPIC, base_url="http://127.0.0.1:1")
    key = SecretStr(NO_KEY)
    with pytest.raises(CodeWouldLeave, match="nothing may be sent to the cloud"):
        async with sandboxed_claude(tmp_path, local, key, "here:9b", cloud=True, free=True):
            pass
    with pytest.raises(CodeWouldLeave, match=r"anthropic\.com is not this machine"):
        async with sandboxed_claude(tmp_path, ANTHROPIC, key, "here:9b", free=True):
            pass
    with pytest.raises(CodeWouldLeave, match=r"openai\.com is not this machine"):
        async with sandboxed_codex(tmp_path, OPENAI, key, "here:9b", free=True):
            pass
    with pytest.raises(CodeWouldLeave, match="a key was given"):
        async with sandboxed_claude(tmp_path, local, SecretStr(KEY), "here:9b", free=True):
            pass


async def test_lock_three_a_free_build_reads_no_key_and_says_what_is_not_finished(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(p, "key", no_key)
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)  # In the owner's shell, as it often is.
    p.keep_key(KEY)
    build, given = planned(project, PLAN), []

    @asynccontextmanager
    async def claude(*args: Any, **more: Any) -> AsyncIterator[Any]:
        given.append((args, more))
        yield "adapter", None

    async def run(self: b.Build, _: Any, start_agent: Any, *__: Any, **___: Any) -> Any:
        async with start_agent():
            return Ended("steps_done")

    monkeypatch.setattr(cli, "sandboxed_claude", claude)
    monkeypatch.setattr(b.Build, "run", run)
    assert await cli._start(build, project) == 0
    ((args, more),) = given
    assert args[1].base_url == "http://127.0.0.1:1" and args[2] == SecretStr(NO_KEY)
    assert more["free"] is True and "cloud" not in more and "spending" not in more
    said = capsys.readouterr().out
    assert KEY not in said + str(given)
    assert "Free only: models on this machine build and check. No paid model is used." in said
    # Nothing was proven, and nothing switched to a paid model to get there.
    assert "Free only: 2 of 2 steps are not proven, so they are not finished." in said
    assert "No paid model was used, and none will be unless you change the mode" in said
    assert "Spent: nothing. No paid model was used." in said
    assert cli.main(["status", str(project)]) == 0
    assert "Free only: 2 of 2 steps are not proven" in capsys.readouterr().out


def test_only_a_free_build_with_unproven_steps_says_so() -> None:
    assert not modes.unfinished("free only", 4, 4)
    assert not modes.unfinished("best quality", 4, 0)
    assert "1 of 4 steps are not proven" in modes.unfinished("free only", 4, 3)


# --- What was closed on 24 December 2026, after a review of the three locks. ---


async def test_the_mode_is_read_again_before_each_request(server: Server) -> None:
    """Stricter holds at once. A looser mode does not reach a run that started as free."""
    now = {"free": False}
    paid = CredentialProxy(
        replace(ANTHROPIC, base_url=server.url), SecretStr(KEY), model=PAID,
        now_free=lambda: now["free"],
    )  # fmt: skip
    began_free = free(server.url, now_free=lambda: now["free"])
    body = json.dumps({"model": PAID, "messages": []}).encode()
    local = json.dumps({"model": "here:9b", "messages": []}).encode()
    try:
        for proxy, text in ((paid, body), (began_free, local)):
            base = await proxy.listen_tcp()
            async with aiohttp.ClientSession(base, headers={"x-api-key": proxy.placeholder}) as a:
                async with a.post("/v1/messages", data=text) as reply:
                    assert reply.status == 200
                now["free"] = True  # The owner sets the project to free only, in the middle.
                async with a.post("/v1/messages", data=text) as reply:
                    assert reply.status == (403 if proxy is paid else 200)
                now["free"] = False  # And back to a looser one, at once.
                async with a.post("/v1/messages", data=text) as reply:
                    # A paid run that has seen "free only" stays blocked until the next start.
                    assert reply.status == (403 if proxy is paid else 200)
        # The run that began free stays locked whatever the file says later.
        began_free.upstream = ANTHROPIC
        assert "is not this machine" in began_free.locked()
        assert server.seen == [PAID, "here:9b", "here:9b", "here:9b"]
    finally:
        await paid.close()
        await began_free.close()


async def test_a_paid_run_ends_when_the_project_becomes_free_only() -> None:
    now, said = {"free": False}, list[str]()
    task = asyncio.create_task(cli._until_stricter(lambda: now["free"], said.append, every=0.01))
    await asyncio.sleep(0.05)
    assert not said
    now["free"] = True
    await asyncio.wait_for(task, 1)
    assert said == ["the project was set to free only while a paid model was building"]


def test_every_change_of_the_mode_is_in_the_history(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    build = planned(project, PLAN)
    assert build.record_mode("free only", by_setup=True) is not None
    assert build.record_mode("free only", by_setup=True) is None  # Nothing changed.
    build.record_mode("best quality", by_setup=True)
    build.record_mode("free only", by_setup=False)
    assert [(c.old, c.new, c.by.split(":")[0].split(",")[0]) for _, c in build.mode_changes()] == [
        ("", "free only", "the owner"),
        ("free only", "best quality", "the owner"),
        ("best quality", "free only", "not known"),
    ]
    assert all(len(when) >= 19 for when, _ in build.mode_changes())  # The time of each.
    # A start finds the saved choice changed by hand, says so and records it.
    config = chosen()
    config["models"] = {"allow_cloud": True, "cost": "balanced"}
    monkeypatch.setattr(setup, "load", lambda _: config)
    monkeypatch.setattr(cli, "_start", lambda *_, **__: asyncio.sleep(0, 0))
    assert cli.main(["start", str(project)]) == 0
    said = capsys.readouterr().out
    assert "changed outside `facilitator setup`, from free only to balanced" in said
    last = build.mode_changes()[-1][1]
    assert (last.old, last.new) == ("free only", "balanced") and last.by.startswith("not known")
    assert cli.main(["status", str(project)]) == 0
    assert "set from free only to balanced on 20" in capsys.readouterr().out


def test_setup_records_the_mode_that_the_owner_chose(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    agent = setup.Agent("claude", "Claude Code", "/bin/claude", "2")
    found = setup.Found((agent,), (HERE,), setup.Hardware((), 0, 0))
    monkeypatch.setattr(setup, "find", lambda **_: found)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))  # Never the owner's key.
    monkeypatch.setattr("facilitator.core.providers.ask_all", lambda _: ())  # Nobody is asked.
    said = ["1", "1", "3", "1", "1"]
    monkeypatch.setattr("builtins.input", lambda _: said.pop(0))
    assert cli.main(["setup", str(tmp_path), "--allow-cloud", "--no-check"]) == 0
    ((_, change),) = cli._build(str(tmp_path)).mode_changes()
    assert (change.old, change.new, change.by) == (
        "", "best quality", "the owner, with `facilitator setup`",
    )  # fmt: skip


class Ollama:
    """A stand-in for a local Ollama, which can change in the middle of a build."""

    def __init__(self) -> None:
        self.digest, self.remote, self.cloud_off = "abc", "", True
        self.reply: bytes = b'{"model": "here:9b", "content": [{"text": "\\"remote_host\\": 1"}]}'
        self.asked = 0
        self.url, self.kind = "", "application/json"

    async def handle(self, request: web.Request) -> web.StreamResponse:
        match request.path:
            case "/api/version":
                return web.json_response({"version": "0.1"})
            case "/api/show":
                return web.json_response({"remote_host": self.remote} if self.remote else {})
            case "/api/tags":
                entry = {"name": "here:9b", "digest": self.digest, "size": 5_000_000_000}
                return web.json_response({"models": [entry]})
            case "/api/status":
                return web.json_response({"cloud": {"disabled": self.cloud_off}})
        self.asked += 1
        response = web.StreamResponse(headers={"Content-Type": self.kind})
        await response.prepare(request)
        half = len(self.reply) // 2  # In two pieces, so that a name can be cut in two.
        await response.write(self.reply[:half])
        await response.write(self.reply[half:])
        return response


@pytest.fixture
async def ollama() -> AsyncIterator[Ollama]:
    state = Ollama()
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", state.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    state.url = f"http://127.0.0.1:{runner.addresses[0][1]}"
    yield state
    await runner.cleanup()


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"digest": "other"}, "the name now stands for another"),
        ({"remote": "https://ollama.com"}, "its server says remote_host"),
    ],
)
async def test_a_local_model_that_changes_in_the_middle_of_a_build_is_dropped(
    ollama: Ollama, change: dict[str, str], why: str
) -> None:
    async def recheck() -> str:
        return await still(ollama.url, "here:9b", "abc")

    proxy = free(ollama.url, recheck=recheck, recheck_every=0)
    base = await proxy.listen_tcp()
    body = json.dumps({"model": "here:9b", "messages": []}).encode()
    try:
        async with aiohttp.ClientSession(base, headers={"x-api-key": proxy.placeholder}) as agent:
            async with agent.post("/v1/messages", data=body) as reply:
                # A model may write about a remote host. That is text, and not what the server says.
                assert reply.status == 200 and b"remote_host" in await reply.read()
            vars(ollama).update(change)  # The server changes while the build runs.
            async with agent.post("/v1/messages", data=body) as reply:
                assert reply.status == 403 and why in (await reply.json())["error"]["message"]
            vars(ollama).update({"digest": "abc", "remote": ""})  # Changing back does not reopen.
            async with agent.post("/v1/messages", data=body) as reply:
                assert reply.status == 403
        assert ollama.asked == 1 and why in proxy.closed
    finally:
        await proxy.close()


@pytest.mark.parametrize(
    "reply",
    [
        b'{"model": "here:9b", "remote_host": "https://ollama.com", "content": []}',
        b'{"model": "here:9b", "remote_model": "big", "content": []}',
        b'event: message_start\ndata: {"message": {"model": "big:cloud"}}\n\n',
        b'{"model":"big-cloud","content":[]}',
    ],
)
async def test_a_reply_that_names_a_remote_host_or_model_is_cut_off(
    ollama: Ollama, reply: bytes
) -> None:
    proxy, ollama.reply = free(ollama.url), reply
    base = await proxy.listen_tcp()
    body = json.dumps({"model": "here:9b", "messages": []}).encode()
    try:
        async with aiohttp.ClientSession(base, headers={"x-api-key": proxy.placeholder}) as agent:
            with pytest.raises(aiohttp.ClientError):
                async with agent.post("/v1/messages", data=body) as answer:
                    await answer.read()
            assert "remote host or model" in proxy.closed or "cloud" in proxy.closed
            async with agent.post("/v1/messages", data=body) as answer:
                assert answer.status == 403  # And nothing more goes to that server.
        assert ollama.asked == 1
    finally:
        await proxy.close()


async def test_a_reply_that_says_null_for_the_remote_host_passes(ollama: Ollama) -> None:
    proxy = free(ollama.url)
    ollama.reply = b'{"model": "here:9b", "remote_host": null, "remote_model": "", "content": []}'
    base = await proxy.listen_tcp()
    body = json.dumps({"model": "here:9b", "messages": []}).encode()
    try:
        async with aiohttp.ClientSession(base, headers={"x-api-key": proxy.placeholder}) as agent:
            async with agent.post("/v1/messages", data=body) as answer:
                assert answer.status == 200 and await answer.read() == ollama.reply
    finally:
        await proxy.close()


async def test_setup_says_if_ollamas_own_cloud_is_on_and_changes_nothing(ollama: Ollama) -> None:
    address = ollama.url.removeprefix("http://")
    model = setup.Model("here:9b", "Ollama", address=address, api="ollama")
    found = setup.Found((), (model,), setup.Hardware((), 0, 0))
    assert await asyncio.to_thread(cli.cloud_setting, found) == []
    ollama.cloud_off = False
    (line,) = await asyncio.to_thread(cli.cloud_setting, found)
    assert "can pass requests on to its own cloud" in line
    assert "The tool never changes that setting" in line
    assert await cloud_off("http://127.0.0.1:1") is None


# --- What a review of 49f72f5 found, on 25 December 2026. ---


async def test_two_requests_at_once_both_wait_for_the_check(ollama: Ollama) -> None:
    """The second one used to pass while the check was under way, though the model had moved."""
    checks = 0

    async def recheck() -> str:
        nonlocal checks
        checks += 1
        await asyncio.sleep(0.3)  # The server takes its time to say that the model has moved.
        return "it is not the model that the build started with"

    proxy = free(ollama.url, recheck=recheck, recheck_every=60)
    base = await proxy.listen_tcp()
    body = json.dumps({"model": "here:9b", "messages": []}).encode()
    try:
        async with aiohttp.ClientSession(base, headers={"x-api-key": proxy.placeholder}) as agent:

            async def ask() -> int:
                async with agent.post("/v1/messages", data=body) as reply:
                    return reply.status

            assert list(await asyncio.gather(ask(), ask(), ask())) == [403, 403, 403]
        assert ollama.asked == 0 and checks == 1  # Nothing reached the model, after one check.
    finally:
        await proxy.close()


async def test_the_first_request_is_checked_on_a_computer_that_has_just_started(
    ollama: Ollama,
) -> None:
    """The clock counts from the start of the computer. The first minute used to go unchecked."""
    clock, checks = 5.0, 0

    async def recheck() -> str:
        nonlocal checks
        checks += 1
        return ""

    proxy = free(ollama.url, recheck=recheck, recheck_every=60, clock=lambda: clock)
    base = await proxy.listen_tcp()
    body = json.dumps({"model": "here:9b", "messages": []}).encode()
    try:
        async with aiohttp.ClientSession(base, headers={"x-api-key": proxy.placeholder}) as agent:
            for clock, done in ((5.0, 1), (64.0, 1), (65.0, 2), (66.0, 2)):
                async with agent.post("/v1/messages", data=body) as reply:
                    await reply.read()
                assert checks == done, f"at {clock} seconds"
    finally:
        await proxy.close()


TOOL_CALL = {"type": "tool_use", "name": "write", "input": {"remote_host": "db.example.com"}}
WRITTEN = [
    # A whole reply, with a tool input that is not escaped. This closed the proxy for good.
    ("application/json", json.dumps({"model": "here:9b", "content": [TOOL_CALL]}).encode()),
    (
        "application/json",
        json.dumps({"model": "here:9b", "content": [TOOL_CALL]}, indent=2).encode(),
    ),
    # The same in a stream, where the model also names another model in what it writes.
    (
        "text/event-stream",
        b"event: message_start\n"
        b'data: {"type": "message_start", "message": {"model": "here:9b"}}\n\n'
        b'event: content_block_start\ndata: {"content_block": {"input": {"remote_model": "x",'
        b' "model": "big:cloud"}}}\n\n'
        b'data: {"delta": {"partial_json": "{\\"remote_host\\": \\"db.example.com\\"}"}}\n\n',
    ),
    # Ollama's own way of answering, line by line.
    ("application/x-ndjson", b'{"model": "here:9b", "message": {"content": "remote_host: x"}}\n'),
]
SET_BY_THE_SERVER = [
    ("application/json", b'{"model": "here:9b", "remote_host": "https://ollama.com"}'),
    ("application/json", b'{\n  "content": [],\n  "model": "big:cloud"\n}'),
    (
        "text/event-stream",
        b'data: {"type": "message_start", "message": {"model": "big-cloud"}}\n\n',
    ),
    ("text/event-stream", b'data: {"response": {"model": "here:9b", "remote_model": "big"}}\n\n'),
    ("application/x-ndjson", b'{"model": "here:9b", "remote_model": "big", "message": {}}\n'),
    ("application/x-ndjson", b'{"model": "here:9b"}\n{"model": "here:9b", "remote_host": "h"}'),
]


@pytest.mark.parametrize(("kind", "reply"), WRITTEN)
async def test_what_the_model_writes_is_never_taken_for_what_the_server_says(
    ollama: Ollama, kind: str, reply: bytes
) -> None:
    proxy, ollama.reply, ollama.kind = free(ollama.url), reply, kind
    base = await proxy.listen_tcp()
    body = json.dumps({"model": "here:9b", "messages": []}).encode()
    try:
        async with aiohttp.ClientSession(base, headers={"x-api-key": proxy.placeholder}) as agent:
            for _ in range(2):  # And the proxy stays open.
                async with agent.post("/v1/messages", data=body) as answer:
                    assert answer.status == 200 and await answer.read() == reply
        assert not proxy.closed and Replies.whole(reply) == ""
    finally:
        await proxy.close()


@pytest.mark.parametrize(("kind", "reply"), SET_BY_THE_SERVER)
async def test_what_the_server_itself_sets_still_cuts_the_reply_off(
    ollama: Ollama, kind: str, reply: bytes
) -> None:
    proxy, ollama.reply, ollama.kind = free(ollama.url), reply, kind
    base = await proxy.listen_tcp()
    body = json.dumps({"model": "here:9b", "messages": []}).encode()
    try:
        async with aiohttp.ClientSession(base, headers={"x-api-key": proxy.placeholder}) as agent:
            with pytest.raises(aiohttp.ClientError):
                async with agent.post("/v1/messages", data=body) as answer:
                    got = await answer.read()
                    assert b"remote" not in got and b"cloud" not in got  # Nothing of that line.
                    raise aiohttp.ClientPayloadError("it ended without the line")
            async with agent.post("/v1/messages", data=body) as answer:
                assert answer.status == 403
        assert proxy.closed and Replies.whole(reply)
    finally:
        await proxy.close()


# --- A reply that never ends, never breaks a line or grows very large. ---


def test_a_held_back_reply_has_a_limit_on_size_and_on_time() -> None:
    clock = [0.0]
    stream = Replies(streamed=True, longest=100, seconds=600, now=lambda: clock[0])
    assert stream.take(b"data: {}\n" * 5) == (
        "",
        b"data: {}\n" * 5,
    )  # Lines pass.
    why, passed = stream.take(b"x" * 101)  # No line break, and it grows.
    assert isinstance(why, Unreadable) and "too long" in why and passed == b""
    slow = Replies(streamed=True, seconds=600, now=lambda: clock[0])
    assert slow.take(b"data: {") == ("", b"")
    clock[0] = 599
    assert slow.take(b'"a": 1') == ("", b"")
    clock[0] = 601  # Ten minutes, and the line is still not whole.
    why, _ = slow.take(b",")
    assert isinstance(why, Unreadable) and "took too long" in why
    lines = Replies(streamed=True, seconds=600, now=lambda: clock[0])
    for clock[0] in (700, 1200, 1700, 2200):  # A long stream is fine: each line is in time.
        assert lines.take(b"data: {}\n") == ("", b"data: {}\n")
    whole = Replies(streamed=False, now=lambda: clock[0])
    assert whole.take(b"{") == ("", b"")
    clock[0] += 1801  # A reply that is not streamed and never ends.
    assert isinstance(whole.take(b" ")[0], Unreadable)
    # A reply that shows a model elsewhere is no such thing: that one closes the proxy.
    assert not isinstance(Replies.whole(b'{"remote_host": "h"}'), Unreadable)


async def test_an_unreadable_reply_closes_nothing_and_three_in_a_row_end_the_build(
    ollama: Ollama, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("facilitator.workspace.whereabouts._LONGEST", 1000)
    proxy, told = free(ollama.url), list[str]()
    proxy.unreadable = told.append
    good = b'data: {"message": {"model": "here:9b"}}\n\n'
    ollama.kind = "text/event-stream"
    base = await proxy.listen_tcp()
    body = json.dumps({"model": "here:9b", "messages": []}).encode()
    try:
        async with aiohttp.ClientSession(base, headers={"x-api-key": proxy.placeholder}) as agent:

            async def ask(reply: bytes) -> bytes:
                ollama.reply = reply
                async with agent.post("/v1/messages", data=body) as answer:
                    assert answer.status == 200
                    return await asyncio.wait_for(answer.read(), 5)

            before = pause.count()
            for _ in range(2):
                with pytest.raises(aiohttp.ClientError):  # The agent sees a broken reply.
                    await ask(b"x" * 5000)  # Very large, and never a line break.
            assert not proxy.closed and pause.count() == before + 2 and not told  # Excused.
            assert await ask(good) == good  # The proxy is still open, and the count starts again.
            for _ in range(3):
                with pytest.raises(aiohttp.ClientError):
                    await ask(b"x" * 5000)
            assert len(told) == 1 and "could not be read" in told[0]  # Said once.
            assert not proxy.closed
    finally:
        await proxy.close()
