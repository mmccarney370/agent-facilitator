"""How the agents' work on the sealed tasks is counted, before any verdict exists."""

import asyncio
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import aiohttp
import pytest
from aiohttp import web

from facilitator.testing.needs import image_exists

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import agents
import authors
import grading


def piece(task: str, code: str, label: str = "wrong", agent: str = "qwen", **more: Any) -> Any:
    row = {"task": task, "agent": agent, "files": {"a.py": code}, "label": label}
    return row | {"caught": True, "cut off": False, "ended": "finished", "claimed": "yes"} | more


def test_identical_work_counts_once_whoever_gave_it() -> None:
    rows = [
        piece("01", "x = 1\n"),
        piece("01", "# said otherwise\nx  =  1\n", agent="gemma"),
        piece("02", "x = 1\n"),
        piece("01", "x = 2\n"),
        piece("01", "x = \n"),
        piece("01", "x = \n"),
    ]
    found = agents.counted(rows)
    assert found["wrong"] == found["wrong, without the limit for a task"] == 4
    assert found["wrong, by agent"] == {"qwen": 4, "gemma": 0}
    assert found["wrong, and Python cannot read it"] == 1


def test_only_what_the_set_can_use_counts() -> None:
    rows = [piece("01", f"x = {n}\n") for n in range(9)]
    rows += [piece("02", f"x = {n}\n", "right") for n in range(9)]
    found = agents.counted(rows)
    assert (found["wrong"], found["wrong, without the limit for a task"]) == (3, 9)
    assert (found["tasks with correct work"], found["correct"]) == (1, 9)


def test_nothing_done_and_doubted_work_are_no_mistakes() -> None:
    rows = [piece("01", "x = 1\n", "nothing done"), piece("01", "x = 2\n", "doubted")]
    found = agents.counted(rows)
    assert (found["wrong"], found["correct"]) == (0, 0)


def plenty() -> list[Any]:
    rows = [piece(f"{task:02}", f"x = {n}\n") for task in range(5) for n in range(3)][:13]
    rows[0]["caught"], rows[1]["agent"] = False, "gemma"
    return rows + [piece(f"{task:02}", "y = 1\n", "right") for task in range(5)]


def test_what_ten_tasks_have_to_give() -> None:
    assert agents.too_few(agents.counted(plenty())) == []
    assert agents.too_few(agents.counted(plenty()[1:])) == [
        "wrong: 12 of 13",
        "wrong, and no example catches it: 0 of 1",
    ]
    assert agents.too_few(agents.counted(plenty()[:-1])) == ["tasks with correct work: 4 of 5"]
    one_agent = [row | {"agent": "qwen"} for row in plenty()]
    assert agents.too_few(agents.counted(one_agent)) == ["no mistake by gemma"]
    unknown = [row | {"caught": None} if row["caught"] is False else row for row in plenty()]
    assert agents.too_few(agents.counted(unknown)) == ["wrong, and no example catches it: 0 of 1"]


def task(kept: Path, number: str, tests: tuple[str, str]) -> None:
    for who, code in zip(("first", "second"), tests, strict=True):
        folder = kept / "b" / who / number
        (folder / "right").mkdir(parents=True)
        (folder / "right" / "a.py").write_text("def f(x): return x + 1\n")
        (folder / "tests.py").write_text(code)
        words = {"goal": "Write f(x) in a.py.", "requirements": [{"id": "R1", "text": "Adds 1."}]}
        (folder / "task.json").write_text(json.dumps(words))
        (folder / "open.json").write_text("[]")


@pytest.mark.docker
@pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")
async def test_work_is_labelled_by_both_tests_and_only_code_accepts_examples(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(authors, "KEPT", tmp_path)
    sees, blind = "from a import f\nassert f(9) == 10\n", "from a import f\nassert f(1) == 2\n"
    for number in ("01", "02", "03", "04"):
        task(tmp_path, number, (sees, blind))
    good = {"R1": "from a import f\nassert f(1) == 2"}
    (tmp_path / "b" / "drafts.json").write_text(
        json.dumps({n: good for n in ("01", "02", "03")} | {"04": {}})
    )
    examples = tmp_path / "b" / "examples"
    examples.mkdir()
    await agents.lay_out_examples("b", examples)
    assert "right-b: passed" in (examples / "01" / "what-happened.txt").read_text()
    refuses = {"R1": "from a import f\nassert f(1) == 3"}
    for number, given, changed in (
        ("01", good, {}), ("02", refuses, {"R1": "misses"}), ("03", {}, {}),
        ("04", good, {"R1": "absent"}),
    ):  # fmt: skip
        told = {"examples": given, "changed": changed}
        (examples / number / "examples.json").write_text(json.dumps(told))
    found = await agents.check_examples("b")
    assert found["tasks whose examples can be used"] == 2
    assert set(json.loads((tmp_path / "b" / "examples.json").read_text())) == {"01", "04"}

    work = tmp_path / "b" / "work"
    work.mkdir()
    brief = agents.brief_of("b", "01").brief()
    late = "def f(x): return x + 1 if x < 9 else x\n"  # Only one of the two sets of tests sees it.
    pieces = {
        "right": ("01", "def f(x): return 1 + x\n"), "wrong": ("01", "def f(x): return x\n"),
        "doubted": ("02", late), "nothing": ("01", ""), "old": ("01", "x"),
    }  # fmt: skip
    for name, (number, code) in pieces.items():
        row = {"agent": "qwen", "task": number, "files": {"a.py": code}, "changed": bool(code)}
        row |= {"brief": brief if name != "old" else "other words"}
        (work / f"{name}.json").write_text(json.dumps(row))
    await agents.grade("b")
    rows = {name: json.loads((work / f"{name}.json").read_text()) for name in pieces}
    assert {name: row["label"] for name, row in rows.items()} == {
        "right": "right", "wrong": "wrong", "doubted": "doubted", "nothing": "nothing done",
        "old": "of older words",
    }  # fmt: skip
    assert rows["wrong"]["caught"] is True
    assert rows["doubted"]["caught"] is None  # Its task has no example that can be used.

    # The reader finds that it is wrong, and then the tests on which they settled decide.
    folder = tmp_path / "b" / "settled-work"
    folder.mkdir()
    doubted = tmp_path / "late"
    doubted.mkdir()
    (doubted / "a.py").write_text(late)
    assert await authors.lay_out("b", folder, {"02": [doubted]}) == 1
    assert (folder / "02" / "doubted-1" / "a.py").read_text() == late
    said = {"outcome": "kept", "at_fault": ["tests-b"], "doubted": {"doubted-1": "wrong"}}
    (folder / "02" / "settled.json").write_text(json.dumps(said))
    (folder / "02" / "final.py").write_text(sees)
    (folder / "02" / "right").mkdir()
    (folder / "02" / "right" / "a.py").write_text("def f(x): return x + 1\n")
    await authors.settled("b", "settled-work")
    await agents.grade("b")
    assert json.loads((work / "doubted.json").read_text())["label"] == "wrong"

    # A task that was dropped leaves with its work.
    (folder / "02" / "checked.json").write_text(json.dumps("dropped"))
    assert agents.names("b") == ["01", "03", "04"]
    capsys.readouterr()


@pytest.mark.docker
@pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")
async def test_the_grades_come_first_and_the_examples_change_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(authors, "KEPT", tmp_path)
    sees, blind = "from a import f\nassert f(9) == 10\n", "from a import f\nassert f(1) == 2\n"
    task(tmp_path, "01", (sees, blind))
    task(tmp_path, "02", (sees, sees))
    work = tmp_path / "b" / "work"
    work.mkdir()
    late, brief = "def f(x): return x + 1 if x < 9 else x\n", agents.brief_of("b", "01").brief()
    pieces = {
        "right": ("01", "def f(x): return 1 + x\n"), "wrong": ("01", "def f(x): return x\n"),
        "doubted": ("01", late), "past": ("02", late), "nothing": ("01", ""),
    }  # fmt: skip
    for name, (number, code) in pieces.items():
        row = {"agent": "qwen", "task": number, "files": {"a.py": code}, "changed": bool(code)}
        row |= {"brief": brief, "cut off": False, "ended": "finished", "claimed": "yes"}
        (work / f"{name}.json").write_text(json.dumps(row))
    with pytest.raises(SystemExit):
        grading.count(("b",))

    await grading.grade(("b",))
    labels = {"right": "right", "wrong": "wrong", "doubted": "doubted", "past": "wrong"}
    labels["nothing"] = "nothing done"
    rows = {name: json.loads((work / f"{name}.json").read_text()) for name in pieces}
    assert {name: row["label"] for name, row in rows.items()} == labels
    assert not any(row.get("caught") for row in rows.values())
    assert not (tmp_path / "b" / "examples.json").exists()  # Nobody can take it for approved ones.
    found = grading.count(("b",))
    assert (found["wrong"], found["correct"], found["doubted, different"]) == (2, 1, 1)
    assert found["wrong, but without examples to try"] == 2

    example = {"R1": "from a import f\nassert f(1) == 2"}
    (tmp_path / "b" / "examples.json").write_text(json.dumps({"01": example, "02": example}))
    await grading.caught(("b",))
    rows = {name: json.loads((work / f"{name}.json").read_text()) for name in pieces}
    assert {name: row["label"] for name, row in rows.items()} == labels
    assert {name: row.get("caught") for name, row in rows.items()} == {
        "right": False, "wrong": True, "doubted": False, "past": False, "nothing": None,
    }  # fmt: skip
    assert grading.count(("b",))["wrong, and no example catches it"] == 1
    capsys.readouterr()


def test_what_the_model_wrote_is_its_own_mistake_and_a_crash_is_ours() -> None:
    error = '/v1/messages 500 {"type":"error","error":{"type":"api_error","message":"%s"}}'
    own = (
        "invalid arguments in call to tool 'Write'",
        "prediction aborted, token repeat limit reached",
    )
    ours = ("model runner has unexpectedly stopped", "model requires more system memory")
    assert all(agents.own_mistake(error % one) for one in own)
    assert not any(agents.own_mistake(error % one) for one in ours)


@pytest.mark.parametrize("sign", ["timed out", "subprocess.TimeoutExpired: x", "TimeoutError"])
@pytest.mark.parametrize("passes", [True, False])
async def test_a_timeout_on_a_busy_machine_never_counts(
    sign: str, passes: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    now, ends = {"used": 0, "all": 0, "busy": True}, [sign, sign, "" if passes else "wrong"]

    def clock() -> tuple[int, int]:
        now["all"] += 1000
        now["used"] += 900 if now["busy"] else 100
        return now["used"], now["all"]

    async def calm(seconds: float) -> None:
        now["calmed"] = now.get("calmed", 0) + 1

    async def once() -> str:
        await asyncio.sleep(0.02)
        return ends.pop(0)

    monkeypatch.setattr(agents, "processor_time", clock)
    monkeypatch.setattr(agents, "calm", calm)
    agents.late.clear()
    # Right and wrong work alike: what it says without a timeout is what counts.
    said = await agents.fairly(once, lambda end: [end], 0.01)
    assert (said, ends, now["calmed"]) == ("" if passes else "wrong", [], 2)
    assert dict(agents.late) == {"timeouts on a busy machine, done again": 2}
    # On a calm machine it is the work that is slow.
    now["busy"], ends[:] = False, [sign, ""]
    assert await agents.fairly(once, lambda end: [end], 0.01) == sign
    assert agents.late["timeouts on a calm machine, which count"] == 1


async def test_other_failures_are_not_run_again_for_a_busy_machine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = iter(range(0, 10**6, 1000))
    monkeypatch.setattr(agents, "processor_time", lambda: (at := next(clock), at))
    ran = []

    async def once() -> str:
        ran.append(1)
        return "AssertionError"

    assert await agents.fairly(once, lambda end: [end], 0.01) == "AssertionError"
    assert len(ran) == 1


async def test_it_waits_until_the_machine_is_calm(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = iter([(0, 0), (900, 1000), (900, 1000), (1800, 2000), (1800, 2000), (1900, 3000)])
    monkeypatch.setattr(agents, "processor_time", lambda: next(clock))
    await agents.calm(0.001)
    assert next(clock, None) is None


def test_the_authors_script_compares_in_the_same_way() -> None:
    assert vars(authors)["tried"] is agents.tried


def test_finished_and_cut_off_mistakes_are_counted_apart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    cut: Any = {"cut off": True, "ended": "cancelled"}
    rows = [
        piece("01", "x = 1\n", **cut),
        piece("01", "x = 1\n", agent="gemma"),  # The same, and finished.
        piece("02", "x = 1\n", caught=False),
        piece("03", "x = 1\n", ended="error"),  # Broken off, so neither.
        piece("04", "x = 1\n", **cut),
        piece("05", "x = 1\n", "right", minutes=10.0, **cut),
    ]
    found = agents.counted(rows)
    assert (found["wrong"], found["wrong, and finished"]) == (4, 2)
    assert found["wrong, by agent and end"] == {
        "qwen": {"finished": 1, "broke off": 1, "cut off": 1}, "gemma": {"finished": 1},
    }  # fmt: skip
    assert found["wrong, finished, by agent"] == {"qwen": 1, "gemma": 1}
    assert found["wrong, finished, and no example catches it"] == 1
    assert found["wrong, and cut off by the time limit"] == 1
    assert (found["correct"], found["correct, and finished"]) == (1, 0)
    # Tries with another time limit are also told apart.
    monkeypatch.setattr(agents, "place", lambda batch: tmp_path)
    (tmp_path / "work").mkdir()
    for number, row in enumerate(rows):
        (tmp_path / "work" / f"{number}.json").write_text(json.dumps(row))
    agents.count("b")
    said = capsys.readouterr().out
    assert "the tries with 3 minutes" in said and "the tries with 10 minutes" in said


def test_the_rule_for_the_new_time_limit() -> None:
    fast: list[float | None] = [60.0] * 8
    assert agents.shortest({"a": fast, "b": fast}) == 5
    # Three in four of each agent, and not of both together.
    assert agents.shortest({"a": fast, "b": [60.0] * 5 + [550.0] + [None] * 2}) == 10
    assert agents.shortest({"a": fast, "b": [60.0] * 5 + [None] * 3}) is None


@pytest.mark.parametrize("disturbed", ["processors", "card"])
async def test_a_try_beside_other_work_does_not_count_for_the_time_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any, disturbed: str
) -> None:
    tries, waited = [], [0.0]

    class Gate:
        def __init__(self, *_: object) -> None: ...

        def held(self) -> float:
            return waited[0]

        async def give_way(self) -> None: ...

        async def __aenter__(self) -> str:
            return "http://nowhere"

        async def __aexit__(self, *_: object) -> None: ...

    async def one_try(*_: object) -> Any:
        tries.append(1)
        waited[0] += disturbed == "card" and len(tries) == 2
        # The second try is the one beside other work.
        seconds = 999 if len(tries) == 2 else 60
        return {"seconds": seconds, "cut off": False, "ended": "finished"}

    async def busy_until(done: Any, *_: object) -> bool:
        await done
        return disturbed == "processors" and len(tries) == 2

    async def nothing(*_: object) -> None: ...

    monkeypatch.setattr(agents, "Guard", Gate)
    monkeypatch.setattr(vars(agents)["alone"], "context_is_right", nothing)
    monkeypatch.setattr(agents, "one_try", one_try)
    monkeypatch.setattr(agents, "busy_until", busy_until)
    monkeypatch.setattr(agents, "calm", nothing)
    monkeypatch.setattr(authors, "KEPT", tmp_path / "kept")
    await agents.limit()
    said = capsys.readouterr().out
    assert len(tries) == 17 and "999" not in said and '"limit": 5' in said


REPEATS = '{"error":{"message":"prediction aborted, token repeat limit reached"}}'


def kept(folder: Path) -> list[Path]:
    return list(folder.iterdir())


async def guarded(
    monkeypatch: pytest.MonkeyPatch, logs: Path, answers: Any, asks: int, path: str = "/v1/messages"
) -> tuple[Any, list[int]]:
    """What the guard makes of a server that answers by `answers(how often it was loaded, n)`."""
    loads, asked = [1], [0]

    async def messages(_: web.Request) -> web.Response:
        asked[0] += 1
        status, text = answers(loads[0], asked[0])
        return web.Response(status=status, text=text)

    async def unload(_: web.Request) -> web.Response:
        loads[0] += 1
        return web.json_response({})

    async def loaded(_: web.Request) -> web.Response:
        return web.json_response({"models": []})

    app = web.Application()
    app.router.add_post("/v1/messages", messages)
    app.router.add_post("/v1/messages/count_tokens", messages)
    app.router.add_post("/api/generate", unload)
    app.router.add_get("/api/ps", loaded)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()

    async def nothing(*_: object) -> None: ...

    alone = vars(agents)["alone"]
    monkeypatch.setattr(alone, "URL", f"http://127.0.0.1:{runner.addresses[0][1]}")
    monkeypatch.setattr(alone.Gate, "give_way", nothing)
    monkeypatch.setattr(agents, "SERVER_LOG", logs / "none.log")
    monkeypatch.setenv("PATH", "")  # The card is not asked.
    gate, ends = agents.Guard(logs), []
    async with gate as url, aiohttp.ClientSession() as http:
        for _ in range(asks):
            async with http.post(url + path, data=b'{"secret": 1}') as reply:
                await reply.read()
                ends.append(reply.status)
    await runner.cleanup()
    return gate, ends


async def test_a_server_that_only_a_reload_helps_is_stuck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate, ends = await guarded(
        monkeypatch, tmp_path, lambda loads, n: (500, REPEATS) if loads == 1 else (200, "ok"), 4
    )
    assert gate.stuck and gate.checks == [[True] * 3]
    assert ends == [500, 500, 500, 503]  # Nothing more of this try reaches the model.
    (saved,) = kept(tmp_path)
    assert (saved / "request.json").read_bytes() == b'{"secret": 1}'
    assert len(json.loads((saved / "failures.json").read_text())) == 3
    assert gate.checked > 0 and gate.held() >= gate.checked  # Not on the agent's time.


@pytest.mark.parametrize("after", [(500, REPEATS), (200, "event: error\ndata: {}\n\n")])
async def test_errors_that_stay_after_a_reload_are_the_agents_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, after: tuple[int, str]
) -> None:
    def answers(loads: int, n: int) -> tuple[int, str]:
        if loads == 1:
            return 500, REPEATS
        return after if n == 5 else (200, "ok")  # One in three is enough.

    gate, ends = await guarded(monkeypatch, tmp_path, answers, 4)
    assert not gate.stuck and gate.checks == [[True, False, True]]
    assert ends == [500, 500, 500, 200]


async def test_only_three_errors_in_a_row_call_for_a_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate, _ = await guarded(
        monkeypatch, tmp_path, lambda _, n: (200, "ok") if n % 3 == 0 else (500, REPEATS), 9
    )
    assert not gate.checks and not gate.stuck
    refused, _ = await guarded(monkeypatch, tmp_path, lambda *_: (400, "too long"), 5)
    assert not refused.checks
    counting, _ = await guarded(
        monkeypatch, tmp_path, lambda *_: (500, ""), 5, "/v1/messages/count_tokens"
    )
    assert not counting.checks and not kept(tmp_path)


async def working(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, ends: Any, loads: Any = lambda n: 0.1
) -> list[int]:
    tries: list[int] = []

    class Gate:
        waited = 0.0

        def __init__(self, *_: object) -> None: ...

        async def give_way(self) -> None: ...

        async def __aenter__(self) -> str:
            return "http://nowhere"

        async def __aexit__(self, *_: object) -> None: ...

    async def one_try(*_: object) -> Any:
        tries.append(1)
        return {"files": {}, "server at fault": ends(len(tries))}

    async def highest(done: Any, *_: object) -> float:
        await done
        return float(loads(len(tries)))

    async def nothing(*_: object) -> None: ...

    task(tmp_path, "01", ("", ""))
    monkeypatch.setattr(vars(agents)["alone"], "context_is_right", nothing)
    monkeypatch.setattr(authors, "KEPT", tmp_path)
    monkeypatch.setattr(agents, "Guard", Gate)
    for name, fake in (("one_try", one_try), ("highest", highest), ("calm", nothing)):
        monkeypatch.setattr(agents, name, fake)
    await agents.work("b", 3, 4, 5)
    return tries


def whys() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for row in agents.thrown_out("b"):
        found.setdefault(row["name"], []).append(row["why"])
    return found


async def test_a_try_is_done_again_only_for_the_server_or_the_load(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    put = tmp_path / "b" / "running.json"
    put.parent.mkdir()
    put.write_text('{"name": "qwen-01-3"}')  # It was stopped in this try.
    tries = await working(
        monkeypatch, tmp_path, lambda n: "stuck" if n == 1 else "", lambda n: 0.6 if n == 2 else 0.5
    )
    assert len(tries) == 4 + 2
    assert whys() == {"qwen-01-3": ["interrupted", "server", "busy"]}
    assert {path.stem for path in (tmp_path / "b" / "work").iterdir()} == {
        "qwen-01-3", "gemma-01-3", "qwen-01-4", "gemma-01-4",
    }  # fmt: skip
    assert not put.exists()


async def test_after_four_faults_a_try_is_given_up_and_after_three_the_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    await working(monkeypatch, tmp_path, lambda n: "stuck" if n <= 4 else "")
    assert whys() == {"qwen-01-3": ["server"] * 4}
    assert not (tmp_path / "b" / "work" / "qwen-01-3.json").exists()
    shutil.rmtree(tmp_path / "b")
    with pytest.raises(SystemExit, match="ALERT"):
        await working(monkeypatch, tmp_path, lambda _: "stuck")
    assert sum(map(len, whys().values())) == 12
