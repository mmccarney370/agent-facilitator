import asyncio
import json
import subprocess
import sys
from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from aiohttp import web
from pydantic import SecretStr

from facilitator.workspace.credential_proxy import ANTHROPIC, OPENAI, CredentialProxy
from facilitator.workspace.exact import Refused
from facilitator.workspace.spending import PRICES, Spending, most

USAGE = {"input_tokens": 1000, "cache_read_input_tokens": 100_000, "output_tokens": 1}
COST = 0.004 + 0.02 + 0.02  # With 1,000 tokens written in the end.
MODEL = "claude-opus-5-6"


def ask(**more: Any) -> dict[str, Any]:
    return {"model": MODEL, "max_tokens": 1000, "messages": [], "stream": True, **more}


def raw(**more: Any) -> bytes:
    return json.dumps(ask(**more)).encode()


def stream(*events: dict[str, Any]) -> bytes:
    return b"".join(f"event: x\ndata: {json.dumps(one)}\n\n".encode() for one in events)


def cost_of(**more: Any) -> float:
    return most(ask(**more), len(raw(**more)))


START = {"type": "message_start", "message": {"usage": USAGE}}
DELTA = {"type": "message_delta", "usage": {"output_tokens": 1000}}
STOP = {"type": "message_stop"}


@dataclass
class Provider:
    url: str = ""
    status: int = 200
    reply: bytes = stream(START, DELTA, STOP)
    breaks: bool = False
    hold: asyncio.Event | None = None
    asked: list[web.Request] = field(default_factory=list)
    counts: Any = None  # What it answers when asked to count tokens.
    counted: list[dict[str, Any]] = field(default_factory=list)

    async def handle(self, request: web.Request) -> web.StreamResponse:
        if request.path == "/v1/messages/count_tokens":
            self.counted.append(await request.json())
            return web.json_response(self.counts, status=200 if self.counts else 500)
        self.asked.append(request)
        response = web.StreamResponse(status=self.status)
        await response.prepare(request)
        await response.write(self.reply[:200])
        if self.hold:
            await self.hold.wait()
        if self.breaks and request.transport is not None:
            request.transport.abort()
            return response
        await response.write(self.reply[200:])
        return response


@pytest.fixture
async def provider() -> AsyncIterator[Provider]:
    state = Provider()
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", state.handle)
    runner = web.AppRunner(app, shutdown_timeout=1)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    state.url = f"http://127.0.0.1:{runner.addresses[0][1]}"
    yield state
    await runner.cleanup()


@dataclass
class Client:
    http: aiohttp.ClientSession
    spending: Spending

    async def post(self, path: str = "/v1/messages", **more: Any) -> tuple[int, str]:
        try:
            async with self.http.post(path, data=raw(**more)) as reply:
                return reply.status, (await reply.read()).decode(errors="replace")
        except aiohttp.ClientError:
            return 0, ""


@pytest.fixture
async def client(provider: Provider, tmp_path: Path) -> AsyncIterator[Client]:
    spending = Spending.create(tmp_path / "month.json", 1)
    made = CredentialProxy(
        replace(ANTHROPIC, base_url=provider.url), SecretStr("k"), spending=spending
    )
    headers = {"x-api-key": made.placeholder}
    async with aiohttp.ClientSession(await made.listen_tcp(), headers=headers) as http:
        yield Client(http, spending)
    await made.close()


async def test_the_real_cost_is_counted(client: Client, provider: Provider) -> None:
    status, text = await client.post()
    assert (status, text.encode()) == (200, provider.reply)
    assert client.spending.spent == pytest.approx(COST)
    provider.reply = json.dumps({"usage": {**USAGE, "output_tokens": 1000}}).encode()
    await client.post(stream=False)
    assert client.spending.spent == pytest.approx(2 * COST)
    assert provider.asked[0].headers["Accept-Encoding"] == "identity"


LONG: dict[str, Any] = {"messages": [{"role": "user", "content": "x" * 150_000}]}


async def test_nothing_goes_out_once_the_limit_could_be_passed(
    client: Client, provider: Provider, tmp_path: Path
) -> None:
    provider.counts = {"input_tokens": 101_000}
    while (answer := await client.post(**LONG))[0] == 200:
        assert client.spending.spent <= 1
    assert answer[0] == 403 and "limit of $1.00 is reached" in answer[1]
    # Each costs $0.044. By its bytes one could cost $0.78, so 5 would fit. By the count, $0.59.
    assert len(provider.asked) == 10
    assert provider.counted and set(provider.counted[0]) == {"model", "messages"}
    # Also not a smaller one, and not after a new start.
    assert (await client.post(max_tokens=1))[0] == 403
    with pytest.raises(Refused, match="is reached"):
        Spending(tmp_path / "month.json").ask(raw(**LONG), 101_000)
    assert len(provider.asked) == 10


@pytest.mark.parametrize("counts", [None, {}, {"input_tokens": 0}, {"input_tokens": "5"}, [1]])
async def test_without_a_count_the_safe_guess_holds(
    counts: Any, client: Client, provider: Provider
) -> None:
    provider.counts = counts
    while (answer := await client.post(**LONG))[0] == 200:
        pass
    assert "did not count" in answer[1] and len(provider.asked) == 5
    assert "did not count" in client.spending.stopped


async def test_a_request_waits_for_those_under_way(client: Client, provider: Provider) -> None:
    provider.hold, provider.counts = asyncio.Event(), {"input_tokens": 50}
    many = [asyncio.create_task(client.post(max_tokens=20_000)) for _ in range(6)]
    while len(provider.asked) < 2:
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.3)
    # Each could cost $0.41, so only two may go at once. The others do not end the work.
    assert len(provider.asked) == 2 and client.spending.spent < 1
    provider.hold.set()
    assert [status for status, _ in await asyncio.gather(*many)] == [200] * 6
    assert client.spending.spent == pytest.approx(6 * COST)
    assert client.spending._under_way == pytest.approx(0)


def test_two_programs_share_one_limit(tmp_path: Path) -> None:
    one, two = Spending.create(tmp_path / "m.json", 1), Spending(tmp_path / "m.json")
    one.ask(raw(max_tokens=30_000))
    with pytest.raises(Refused, match="is reached"):
        two.ask(raw(max_tokens=30_000), 50)


@pytest.mark.parametrize(
    "reply",
    [
        stream(START, DELTA),  # It never came to its end.
        stream(STOP), b"", b"{}", b"data: {broken\n\n", b"\x1f\x8b not readable",
        stream(START, {**DELTA, "usage": {"output_tokens": None}}, STOP),
        stream(START, {**DELTA, "usage": {"output_tokens": 5, "iterations": [{}]}}, STOP),
    ],
)  # fmt: skip
async def test_an_unknown_cost_counts_in_full(
    reply: bytes, client: Client, provider: Provider
) -> None:
    provider.reply = reply
    await client.post()
    assert client.spending.spent == pytest.approx(cost_of(), abs=1e-6)


async def test_a_broken_reply_counts_in_full(client: Client, provider: Provider) -> None:
    provider.breaks = True
    assert (await client.post())[0] in (0, 200)
    assert client.spending.spent == pytest.approx(cost_of(), abs=1e-6)


@pytest.mark.parametrize(
    ("status", "text", "stops"),
    [
        (400, "Your credit balance is too low to access the Anthropic API.", True),
        (400, "You have reached your specified workspace API usage limits.", True),
        (402, "anything", True),
        (400, "messages: at least one is needed", False),
        (429, "too many requests", False),
    ],
)
async def test_the_work_stops_when_the_credits_are_used_up(
    status: int, text: str, stops: bool, client: Client, provider: Provider
) -> None:
    provider.status, provider.reply = status, json.dumps({"error": {"message": text}}).encode()
    assert (await client.post())[0] == status
    assert client.spending.spent == 0
    provider.status, provider.reply = 200, Provider.reply
    again, said = await client.post()
    assert again == (403 if stops else 200)
    assert not stops or "no money left" in said


async def test_a_fault_of_the_provider_counts_in_full(client: Client, provider: Provider) -> None:
    provider.status, provider.reply = 529, b"overloaded, billing"
    await client.post()
    assert client.spending.spent > 0 and not client.spending.stopped


async def test_counting_tokens_is_free(client: Client, provider: Provider) -> None:
    client.spending.stopped, provider.counts = "no", {"input_tokens": 1}
    assert (await client.post("/v1/messages/count_tokens"))[0] == 200
    assert client.spending.spent == 0


async def test_another_provider_cannot_be_priced(provider: Provider, tmp_path: Path) -> None:
    spending = Spending.create(tmp_path / "m.json", 1)
    made = CredentialProxy(
        replace(OPENAI, base_url=provider.url), SecretStr("k"), spending=spending
    )
    headers = {"Authorization": f"Bearer {made.placeholder}"}
    async with aiohttp.ClientSession(await made.listen_tcp(), headers=headers) as http:
        for path in ("/v1/responses", "/v1/chat/completions"):
            async with http.post(path, json={"model": "gpt", "max_tokens": 5}) as reply:
                assert reply.status == 403
    await made.close()
    assert not provider.asked


IMAGE = {"type": "image", "source": {"type": "base64", "data": "x"}}


@pytest.mark.parametrize(
    "more",
    [
        {"model": "claude-new"}, {"max_tokens": None}, {"max_tokens": -5}, {"max_tokens": True},
        {"speed": "fast"}, {"thread": {"id": "t"}}, {"inference_geo": "us"}, {"mcp_servers": []},
        {"tools": [{"name": "a"}, {"type": "web_search_20250305", "name": "web_search"}]},
        {"context_management": {"edits": [{"type": "compact_20260112"}]}},
        {"messages": [{"role": "user", "content": [{"type": "document", "source": {}}]}]},
        {"messages": [{"content": [{**IMAGE, "source": {"type": "url", "url": "u"}}]}]},
        {"messages": [{"content": [{"type": "tool_result", "content": [{"type": "document"}]}]}]},
    ],
)  # fmt: skip
def test_what_cannot_be_priced_is_refused(more: dict[str, Any], tmp_path: Path) -> None:
    spending = Spending.create(tmp_path / "m.json", 100)
    with pytest.raises(Refused):
        spending.ask(raw(**more))
    assert spending.spent == 0
    spending.ask(raw())  # A request like that is refused, but it does not stop the work.


HOUR = {"type": "ephemeral", "ttl": "1h"}


def test_the_most_is_never_less_than_the_cost() -> None:
    long = [{"role": "user", "content": "x" * 5000}]
    for model, (new, _, out) in PRICES.items():
        assert cost_of(model=model, messages=long) > (5000 * new * 1.25 + 1000 * out) / 1e6
    assert cost_of(messages=[IMAGE]) - cost_of() > 0.05
    # Keeping it for an hour costs more, wherever that is said.
    kept = {"cache_control": HOUR}
    for more in (
        {"messages": [{"content": [{"type": "text", "text": "a", **kept}]}]},
        {"system": [{"type": "text", "text": "a", **kept}]},
        {"tools": [{"name": "a", **kept}]},
    ):
        assert most(ask(**more), 5000) == pytest.approx((7000 * 8 + 20_000) / 1e6)
    asked = ask(messages=long)
    assert most(asked, 5000, 100) < most(asked, 5000, 1000) < most(asked, 5000)
    assert most(asked, 5000, 90_000) == most(asked, 5000)
    assert most(asked, 5000, 1000) == pytest.approx(((1100 + 2000) * 5 + 20_000) / 1e6)


@pytest.mark.parametrize(
    "text",
    [
        "", " ", "{", "[]", '{"spent": 0}', '{"limit": 5}', '{"limit": 5, "spent": "a"}',
        '{"limit": 5, "spent": -1}', '{"limit": 5, "spent": NaN}', '{"limit": 0, "spent": 0}',
    ],
)  # fmt: skip
def test_a_file_that_says_nothing_does_not_mean_nothing_spent(text: str, tmp_path: Path) -> None:
    (tmp_path / "m.json").write_text(text)
    with pytest.raises(ValueError, match="does not say what has been spent"):
        Spending(tmp_path / "m.json")


def test_a_sum_is_made_once_on_purpose(tmp_path: Path) -> None:
    file = tmp_path / "new" / "m.json"
    for missing in (file, tmp_path / "m.json"):
        with pytest.raises(ValueError, match="does not say what has been spent"):
            Spending(missing)
        assert not missing.exists()
    Spending.create(file, 5).ask(raw())
    assert Spending(file).spent > 0 and Spending(file).dollars == 5
    with pytest.raises(FileExistsError):
        Spending.create(file, 5)


@pytest.mark.parametrize("empty", [True, False])
@pytest.mark.parametrize("during", [True, False])
async def test_a_file_that_goes_missing_stops_the_work(
    empty: bool, during: bool, client: Client, provider: Provider
) -> None:
    provider.hold = asyncio.Event() if during else None
    first = asyncio.create_task(client.post())
    while not provider.asked:
        await asyncio.sleep(0.01)
    if not during:
        await first
    if empty:
        client.spending.file.write_text("")
    else:
        client.spending.file.unlink()
    if provider.hold:
        provider.hold.set()
    await first
    status, said = await client.post()
    assert status == 403 and "does not say any more what has been spent" in said
    assert len(provider.asked) == 1 and client.spending.stopped


@pytest.mark.parametrize("dollars", [0, -1, float("nan"), float("inf")])
def test_a_limit_has_to_be_a_sum(dollars: float, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="sum of money"):
        Spending.create(tmp_path / "m.json", dollars)


@pytest.mark.parametrize(
    "body",
    [
        raw().replace(b'"model"', b'"model": "claude-haiku-5-5", "model"'),
        raw().replace(b'"max_tokens"', b'"max_tokens": 90000, "max_tokens"'),
        raw().replace(b'"max_tokens"', b'"Max_Tokens": 90000, "max_tokens"'),
        raw(tools=[{"name": "a"}]).replace(b'"name"', b'"type": "web_search", "type": "custom"'),
        raw().decode().encode("utf-16"), b"[]", b"", b'{"model": NaN}', b"[" * 100_000,
    ],
)  # fmt: skip
async def test_what_can_be_read_in_two_ways_is_refused(
    body: bytes, client: Client, provider: Provider
) -> None:
    async with client.http.post("/v1/messages", data=body) as reply:
        assert reply.status == 403 and "was not sent" in await reply.text()
    assert not provider.asked and client.spending.spent == 0


async def test_writing_to_the_cache_is_counted_at_its_dearest_price(
    client: Client, provider: Provider
) -> None:
    used = {**USAGE, "cache_creation_input_tokens": 10_000}
    provider.reply = stream({"type": "message_start", "message": {"usage": used}}, DELTA, STOP)
    await client.post()
    assert client.spending.spent == pytest.approx(COST + 0.05)


ADD = """
import sys
from pathlib import Path
from facilitator.workspace.spending import Spending
spending = Spending(Path(sys.argv[1]))
for _ in range(200):
    spending._instead(0, 0.01)
"""


def test_no_money_is_lost_between_two_programs(tmp_path: Path) -> None:
    file = tmp_path / "m.json"
    Spending.create(file, 1000)
    programs = [subprocess.Popen([sys.executable, "-c", ADD, str(file)]) for _ in range(4)]
    assert [one.wait(timeout=60) for one in programs] == [0] * 4
    assert Spending(file).spent == pytest.approx(8)
