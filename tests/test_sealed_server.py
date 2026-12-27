"""What the sealed run does when the model server goes bad. With a stand-in, and no model."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import aiohttp
import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import hours
import sealed_run as s
import sealed_verifier as v
import server_rehearsal as r

from facilitator.verify.reviewer import NoAnswer

Row = dict[str, Any]


def test_a_server_that_goes_bad_changes_no_result() -> None:
    good = asyncio.run(r.rehearse(s))
    assert len(set(good["marks"])) == r.TASKS and good["errors"] == 0 and good["loads"] == 1
    for bad in ((1,), (30,), (89,), (5, 30, 47), (30, 31, 32)):
        found = asyncio.run(r.rehearse(s, bad=bad))
        assert found["marks"] == good["marks"] and not found["lost"] and not found["stopped"]
        # Each question that failed was asked again, and nothing else was.
        assert found["errors"] == len(bad) and found["asked"] == good["asked"] + len(bad)
        assert found["loads"] <= 1 + len(bad)


def test_a_question_that_alone_fails_counts_against_the_verifier() -> None:
    good = asyncio.run(r.rehearse(s))
    found = asyncio.run(r.rehearse(s, only="Write part 3."))
    assert found["lost"] == 1 and found["marks"][2] == "unproven"
    assert found["marks"][:2] + found["marks"][3:] == good["marks"][:2] + good["marks"][3:]
    # Two tries, as for anything else that breaks the verifier, with four questions each.
    assert found["errors"] == s.TRIES * (s.REPEATS + 1)


def test_a_server_that_fails_at_everything_stops_the_run_and_nothing_is_judged() -> None:
    good = asyncio.run(r.rehearse(s))
    found = asyncio.run(r.rehearse(s, dead=30))
    assert "every question" in found["stopped"] and found["lost"] == 0
    assert found["marks"] == good["marks"][: len(found["marks"])] and len(found["marks"]) < 6


def test_a_run_notices_a_guest_on_the_server_and_no_result_changes() -> None:
    good = asyncio.run(r.rehearse(s, bad=(20,)))
    found = asyncio.run(r.rehearse(s, bad=(20,), guest=33))
    # 15 questions a task and one asked again, so the 33rd is about the third task.
    assert good["others"] == [] and found["others"] == [3] and found["marks"] == good["marks"]


# One question at a time


class Model:
    """Ends as told, one after the other, and then well."""

    def __init__(self, *ends: BaseException) -> None:
        self.ends, self.asked = list(ends), list[tuple[Any, ...]]()

    async def __call__(self, *question: Any) -> Row:
        self.asked.append(question)
        if self.ends:
            raise self.ends.pop(0)
        return {"a": 1}


def status(number: int) -> aiohttp.ClientResponseError:
    return aiohttp.ClientResponseError(None, (), status=number)  # type: ignore[arg-type]


REFUSED = aiohttp.ClientConnectorError(None, OSError())  # type: ignore[arg-type]


@pytest.fixture
def one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Asks one question, and gives the reply, the model and how often it was loaded afresh."""
    monkeypatch.setattr(s, "SET", tmp_path)
    monkeypatch.setattr(s, "SERVER_LOG", tmp_path / "server.log")
    monkeypatch.setattr(s, "said", lambda *_: "")
    monkeypatch.setattr(s, "alert", lambda text: None)
    (tmp_path / "server.log").write_text("the end of the log")
    monkeypatch.setattr(s, "ollama", lambda *_, **__: None)

    def ask(*ends: BaseException) -> tuple[Any, Model, int]:
        loads, model = [0], Model(*ends)

        async def afresh() -> None:
            loads[0] += 1

        async def ready() -> None:
            pass

        async def run() -> Row:
            server = s.Server(None, s.Waiting(), 7)  # type: ignore[arg-type]
            server.model, server.afresh, server.ready = model, afresh, ready  # type: ignore
            return await server.ask("a sealed text", {}, 2)

        try:
            return asyncio.run(run()), model, loads[0]
        except (Exception, SystemExit) as error:
            return error, model, loads[0]

    return ask


@pytest.mark.parametrize(
    "error",
    [status(500), status(503), TimeoutError(), aiohttp.ServerDisconnectedError(),
     aiohttp.ClientPayloadError()],
)  # fmt: skip
def test_the_same_question_is_asked_again_after_loading_afresh(one: Any, error: Any) -> None:
    reply, model, loads = one(error, error, error)
    assert reply == {"a": 1} and loads == 3
    assert model.asked == [("a sealed text", {}, 2)] * 4


@pytest.mark.parametrize("error", [status(400), status(404), ValueError("a reply"), KeyError("x")])
def test_what_is_no_fault_of_the_server_is_not_asked_again(one: Any, error: Any) -> None:
    found, model, loads = one(error)
    assert found is error and len(model.asked) == 1 and loads == 0


def test_a_server_that_is_not_there_has_not_failed_at_the_question(one: Any) -> None:
    reply, model, _ = one(*[REFUSED] * 9, status(500))
    assert reply == {"a": 1} and len(model.asked) == 11


def test_after_four_errors_another_question_decides_whose_fault_it_is(one: Any) -> None:
    found, model, _ = one(*[status(500)] * 4)
    assert isinstance(found, s.Unanswerable) and model.asked[-1] == s.CONTROL
    # A control without a usable reply shows a server that works all the same.
    found, _, _ = one(*[status(500)] * 4, NoAnswer())
    assert isinstance(found, s.Unanswerable)
    found, _, _ = one(*[status(500)] * 5)
    assert isinstance(found, SystemExit)


def test_unanswerable_is_no_outage() -> None:
    assert not s.outage(s.Unanswerable())


def test_what_is_kept_has_no_word_of_the_task(one: Any, tmp_path: Path) -> None:
    one(status(500), TimeoutError())
    rows = [json.loads(line) for line in (tmp_path / "server.jsonl").read_text().splitlines()]
    assert [row.get("error") for row in rows] == ["error 500", "TimeoutError", None]
    assert rows[-1]["went through at repeat"] == 2 and all(row["task"] == 7 for row in rows)
    assert "sealed text" not in (tmp_path / "server.jsonl").read_text()
    logs = list((tmp_path / "server").glob("*/server.log"))
    assert len(logs) == 2 and logs[0].read_text() == "the end of the log"


# Nothing else on the server


def test_it_notices_when_something_else_asks_the_server(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alerts: list[str] = []
    monkeypatch.setattr(s, "SET", tmp_path)
    monkeypatch.setattr(s, "SERVER_LOG", tmp_path / "log")
    monkeypatch.setattr(s, "alert", alerts.append)
    server = r.StandIn(tmp_path / "log")
    server.entry(200, "/api/chat")  # From before.

    async def ask(http: aiohttp.ClientSession, url: str) -> None:
        body = {
            "messages": [{"content": "q"}],
            "format": {"type": "string"},
            "options": {"seed": 1},
        }
        async with http.post(f"{url}/api/chat", json=body):
            pass

    async def run() -> None:
        alone = s.Alone()
        async with server as url:
            async with aiohttp.ClientSession(trace_configs=[alone.trace]) as http:
                await ask(http, url)
                monkeypatch.setattr(v, "URL", url)
                await s.unload(http)
                async with http.get(f"{url}/api/ps"):
                    pass
                alone.look(1)
                assert not alerts and alone.seen == alone.ours == 2
                async with aiohttp.ClientSession() as somebody:
                    await ask(somebody, url)
                alone.look(2)
                alone.look(3)  # Told once.
                await ask(http, url)
                alone.look(4)
        assert alone.seen == 4 and alone.ours == 3

    asyncio.run(run())
    assert len(alerts) == 1 and "task 2: 1 requests" in alerts[0]


def test_an_entry_that_is_only_half_written_is_counted_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(s, "SET", tmp_path)
    monkeypatch.setattr(s, "SERVER_LOG", tmp_path / "log")
    monkeypatch.setattr(s, "alert", lambda text: None)
    (tmp_path / "log").write_text("")
    alone = s.Alone()
    line = (
        '[GIN] 2026/12/26 - 15:00:00 | 200 | 1s | 127.0.0.1 | POST     "/v1/messages?beta=true"\n'
    )
    (tmp_path / "log").write_text(line + line[:40])
    alone.look(1)
    assert alone.seen == 1
    (tmp_path / "log").write_text(line + line + '[GIN] 2026/12/26 | 200 | 1s | x | GET "/api/ps"\n')
    alone.look(1)
    assert alone.seen == 2
    (tmp_path / "log").write_text(line)  # The server began a new log.
    alone.look(1)
    assert alone.seen == 3


def test_nothing_else_starts_while_the_sealed_run_is_going(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(s, "SET", tmp_path)
    monkeypatch.setattr(hours, "SEALED", tmp_path / "running")
    assert not hours.sealed_run_is_going()  # It has never run.
    with s.the_only_one():
        assert hours.sealed_run_is_going()
        with pytest.raises(SystemExit, match="going on already"):
            with s.the_only_one():
                pass
    assert not hours.sealed_run_is_going()

    # A command waits for it, and one with --whole does not.
    waited: list[float] = []
    monkeypatch.setattr(hours, "follows", lambda: True)
    monkeypatch.setattr(hours.Load, "calm", lambda *_: True)
    # The other tests keep the processors busy, and for that a command is stopped and starts again.
    monkeypatch.setattr(hours.Load, "over", lambda *_: 0.0)
    for name, value in (("plugged_in", True), ("others_on_the_card", False)):
        monkeypatch.setattr(hours, name, lambda value=value: value)
    monkeypatch.setattr(hours.Awake, "hold", lambda *_: None)
    monkeypatch.setattr(hours, "ENDED", tmp_path / "ended")
    monkeypatch.setattr(hours, "unload", lambda: None)
    going = [True, True, False]
    monkeypatch.setattr(hours, "sealed_run_is_going", lambda: going.pop(0))
    assert hours.run(["true"], sleep=waited.append) == 0 and not going
    assert len(waited) >= 2
    monkeypatch.setattr(hours, "sealed_run_is_going", lambda: True)
    assert hours.run(["true"], whole=True, sleep=lambda _: None) == 0


def test_the_score_says_what_the_server_did(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(s, "SET", tmp_path)
    key = {"a": {"correct": False}, "b": {"correct": True}, "c": {"correct": False}}
    rows = [
        {
            "work": {
                "a": {"states": {v.RULES[0]: "not_done"}},
                "b": {"states": {v.RULES[0]: "done"}},
            }
        },
        {"work": {"c": {"states": {v.RULES[0]: "unproven"}}}},
    ]
    assert "- Errors: 0, in 0 tasks" in s.server_told(rows, key)
    (tmp_path / "server.jsonl").write_text(
        '{"task": 1, "error": "error 500", "repeat": 0}\n{"task": 1, "went through at repeat": 1}\n'
    )
    said = "\n".join(s.server_told(rows, key))
    assert "- Errors: 1, in 1 tasks" in said and "the 1 tasks with an error" in said
    assert "called done: 1 / 0 / 0" in said and "called done: 0 / 0 / 1" in said
