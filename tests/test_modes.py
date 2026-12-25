"""Free only: no paid model, no code that leaves, no key. Three locks, and each holds alone."""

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

from facilitator import cli
from facilitator.agents.sandboxed import CodeWouldLeave, sandboxed_claude, sandboxed_codex
from facilitator.core import build as b
from facilitator.core import modes, setup
from facilitator.core import paid as p
from facilitator.core.coordinator import Ended
from facilitator.workspace.credential_proxy import ANTHROPIC, NO_KEY, OPENAI, CredentialProxy
from facilitator.workspace.exact import Refused
from facilitator.workspace.spending import PRICES, Spending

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

    async def run(self: b.Build, _: Any, start_agent: Any, *__: Any) -> Any:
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
