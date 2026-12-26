"""Rehearses the sealed run with a stand-in for the model server that goes bad halfway.

    python server_rehearsal.py [OLD_SCHEDULE]

No model, no sealed task and no container. The frozen verifier's own code asks its questions about
made-up tasks, and the stand-in answers in the asked form. The "verdict" is the fingerprint of all
that was written for a task. So two runs agree only if every single reply is the same. With the file
of an older schedule, that one is rehearsed too, to see what would have happened.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import importlib.util
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock

import sealed_run
import sealed_verifier as v
from aiohttp import web

Row = dict[str, Any]
TASKS = 6


def made_up(schema: Row, seed: str) -> Any:
    """Something in the asked form that depends only on the question and its seed."""
    if "enum" in schema:
        return schema["enum"][
            int(hashlib.sha256(seed.encode()).hexdigest(), 16) % len(schema["enum"])
        ]
    kind = schema.get("type")
    if kind == "object":
        return {name: made_up(one, f"{seed}.{name}") for name, one in schema["properties"].items()}
    if kind == "array":
        return [made_up(schema["items"], f"{seed}.{n}") for n in range(2)]
    if kind == "boolean":
        return True
    if kind in ("integer", "number"):
        return 1
    return hashlib.sha256(seed.encode()).hexdigest()[:12]


class StandIn:
    """Answers like the model server. `bad`: when it goes bad. `only`: what it can't answer."""

    def __init__(
        self, log: Path, *, bad: tuple[int, ...] = (), only: str = "", dead: int = 0, guest: int = 0
    ) -> None:
        self.log, self.bad, self.only, self.dead, self.guest = log, bad, only, dead, guest
        self.asked = self.errors = self.loads = 0
        self.broken = self.loaded = False
        log.write_text("")

    def entry(self, status: int, path: str) -> None:
        with self.log.open("a") as file:
            file.write(f'[GIN] 2026/12/26 - 15:00:00 | {status} | 1s | 127.0.0.1 | POST "{path}"\n')

    async def chat(self, request: web.Request) -> web.Response:
        body = await request.json()
        self.asked += 1
        if self.asked == self.guest:  # Somebody else asked something too.
            self.entry(200, "/api/chat")
        self.loads += not self.loaded
        self.loaded = True
        if self.asked in self.bad:
            self.broken = True  # From here on, every question fails until it is loaded afresh.
        words = body["messages"][0]["content"]
        forever = self.dead and self.asked >= self.dead
        if self.broken or forever or (self.only and self.only in words):
            self.errors += 1
            self.entry(500, "/api/chat")
            return web.json_response({"error": "prediction aborted"}, status=500)
        reply = made_up(body["format"], f"{words}{body['options']['seed']}")
        self.entry(200, "/api/chat")
        return web.json_response({"message": {"content": json.dumps(reply)}})

    async def generate(self, request: web.Request) -> web.Response:
        if (await request.json()).get("keep_alive") == 0:
            self.loaded = self.broken = False
        self.entry(200, "/api/generate")
        return web.json_response({"done": True})

    async def ps(self, _: web.Request) -> web.Response:
        return web.json_response({"models": [{"name": v.MODEL}] if self.loaded else []})

    async def version(self, _: web.Request) -> web.Response:
        return web.json_response({"version": "stand-in"})

    async def __aenter__(self) -> str:
        app = web.Application()
        app.router.add_post("/api/chat", self.chat)
        app.router.add_post("/api/generate", self.generate)
        app.router.add_get("/api/ps", self.ps)
        app.router.add_get("/api/version", self.version)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        return f"http://127.0.0.1:{self.runner.addresses[0][1]}"

    async def __aexit__(self, *_: object) -> None:
        await self.runner.cleanup()


def tasks() -> list[Row]:
    needs = [{"id": f"R{n}", "text": f"It does {n}.", "example": "assert True"} for n in (1, 2)]
    return [
        {"name": f"made-up-{n}", "goal": f"Write part {n}.", "files": {"a.py": "X = 1\n"},
         "requirements": needs, "work": {f"{n}-piece": {"a.py": "X = 2\n"}}}
        for n in range(1, TASKS + 1)
    ]  # fmt: skip


async def verify(task: Row, written: Row) -> Row:
    mark = hashlib.sha256(json.dumps(written, sort_keys=True).encode()).hexdigest()[:12]
    return {name: {"states": dict.fromkeys(v.RULES, mark)} for name in task["work"]}


@contextlib.contextmanager
def no_locks(schedule: Any, place: Path, log: Path, url: str) -> Iterator[None]:
    """Everything that belongs to the real set, GitHub or the state of this computer is left out."""

    async def at_once(*_: object, **__: object) -> None:
        pass

    async def undisturbed(compare: Any, *_: object) -> tuple[Any, list[str]]:
        return await compare(), []

    async def nap(self: Any, reason: str, seconds: float = 15) -> None:
        self.add(reason, seconds)

    left_out = {
        "SET": place, "SERVER_LOG": log, "must_be_frozen": at_once, "must_be_sealed": dict,
        "must_be_pushed": lambda: None, "give_way": at_once, "calm": at_once,
        "undisturbed": undisturbed, "said": lambda *_: "a line", "own_print": lambda: "rehearsal",
    }  # fmt: skip
    with contextlib.ExitStack() as stack:
        for name, value in left_out.items():
            if hasattr(schedule, name):
                stack.enter_context(mock.patch.object(schedule, name, value))
        stack.enter_context(mock.patch.object(schedule.Waiting, "nap", nap))
        stack.enter_context(mock.patch.object(schedule.v, "URL", url))
        stack.enter_context(mock.patch.object(schedule.v, "verify", verify))
        stack.enter_context(mock.patch.object(schedule.v, "image_id", lambda: "none"))
        stack.enter_context(mock.patch.object(schedule.os, "nice", lambda _: 0))
        stack.enter_context(mock.patch.object(schedule, "alert", lambda text: None))
        yield


async def rehearse(schedule: Any, **faults: Any) -> Row:
    """One run through all made-up tasks. Says what came out of each."""
    with TemporaryDirectory(prefix="facilitator-rehearsal-") as temp:
        place, log = Path(temp), Path(temp, "server.log")
        (place / "tasks.json").write_text(json.dumps(tasks()))
        server, stopped = StandIn(log, **faults), ""
        async with server as url:
            with no_locks(schedule, place, log, url), contextlib.redirect_stdout(None):
                try:
                    await schedule.run()
                except SystemExit as why:
                    stopped = str(why)
        told = place / "server.jsonl"
        lines = told.read_text().splitlines() if told.exists() else []
        rows = [json.loads(p.read_text()) for p in sorted((place / "results").glob("*.json"))]
        return {
            "marks": [one["states"][v.RULES[0]] for row in rows for one in row["work"].values()],
            "lost": sum("lost" in row for row in rows), "stopped": stopped,
            "rows": rows, "raw": sorted(path.name for path in (place / "raw").glob("*.json")),
            "asked": server.asked, "errors": server.errors, "loads": server.loads,
            "others": [json.loads(one)["task"] for one in lines if "others" in one],
        }  # fmt: skip


def older(path: Path) -> Any:
    sys.dont_write_bytecode = True  # Nothing of ours is left beside the kept schedules.
    spec = importlib.util.spec_from_file_location("older_schedule", path)
    assert spec and spec.loader
    found = importlib.util.module_from_spec(spec)
    sys.modules["older_schedule"] = found
    spec.loader.exec_module(found)
    return found


CASES: dict[str, Row] = {
    "goes bad once, halfway": {"bad": (30,)},
    "goes bad three times": {"bad": (5, 30, 47)},
    "can't answer about one task, and answers all others": {"only": "Write part 3."},
    "fails at everything from halfway on": {"dead": 30},
}


async def main(schedules: dict[str, Any]) -> None:
    for title, schedule in schedules.items():
        good = await rehearse(schedule)
        print(f"\n## {title}\n\nA healthy server: {len(good['marks'])} of {TASKS} tasks judged, "
              f"{good['asked']} questions, {good['errors']} errors.\n")  # fmt: skip
        print("| The server | Same as with a healthy one | Lost | Not judged | Errors | Ends |")
        print("|---|---|---|---|---|---|")
        for what, faults in CASES.items():
            found = await rehearse(schedule, **faults)
            same = sum(a == b for a, b in zip(good["marks"], found["marks"], strict=False))
            print(
                f"| {what} | {same} of {TASKS} | {found['lost']} | {TASKS - len(found['marks'])} "
                f"| {found['errors']} | {found['stopped'] or 'finished'} |"
            )


if __name__ == "__main__":
    found = {"The schedule with the rule": sealed_run}
    if sys.argv[1:]:
        found["The schedule as it was frozen"] = older(Path(sys.argv[1]))
    asyncio.run(main(found))
