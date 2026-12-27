"""Is it Gemma, or are our questions the problem? See "Is it the model?" in README.md.

    python compare.py ask FOLDER          # one fresh Claude session does the four ideas
    python compare.py shuffle FOLDER...   # gives the pages of both random names, for the counting
    python compare.py count FOLDER        # another fresh session counts them, without the names

Uses the owner's plan, as they allowed for this. The session has no tools, sees no file, and works
in an empty folder. It ends at once if anything would be paid for."""

from __future__ import annotations

import asyncio
import json
import os
import random
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import real2

from facilitator.planner import answers
from facilitator.planner.questions import ask_first, ask_more
from facilitator.verify.reviewer import NoAnswer

MODEL = "claude-opus-5-6"
ALONE = "Each message stands by itself. Answer it only from what it says."
FORM = "\n\nReply with one JSON object that fits this JSON schema, and with nothing else:\n{schema}"
Row = dict[str, Any]


class Session:
    """One session of Claude Code. Asks one thing after the other."""

    def __init__(self, kept: Path) -> None:
        self.kept, self.one, self.calls = kept, asyncio.Lock(), list[Row]()
        self.process: asyncio.subprocess.Process | None = None

    async def __aenter__(self) -> Session:
        # Nothing of the session that starts it, and no key, is passed on.
        names = ("PATH", "HOME", "USER", "LANG", "TERM", "XDG_RUNTIME_DIR")
        self.process = await asyncio.create_subprocess_exec(
            "claude", "-p", "--safe-mode", "--strict-mcp-config", "--model", MODEL, "--tools", "",
            "--system-prompt", ALONE, "--input-format", "stream-json", "--output-format",
            "stream-json", "--verbose", "--no-session-persistence",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            env={name: os.environ[name] for name in names if name in os.environ},
            cwd=tempfile.mkdtemp(prefix="one-session-", dir="/var/tmp"), limit=2**26,
        )  # fmt: skip
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self.process and self.process.stdin
        self.process.stdin.close()
        await self.process.wait()

    async def say(self, text: str) -> str:
        assert self.process and self.process.stdin and self.process.stdout
        message = {"role": "user", "content": [{"type": "text", "text": text}]}
        self.process.stdin.write(json.dumps({"type": "user", "message": message}).encode() + b"\n")
        await self.process.stdin.drain()
        async for line in self.process.stdout:
            with self.kept.with_suffix(".log").open("ab") as file:
                file.write(line)
            event = json.loads(line)
            if event.get("type") == "rate_limit_event":
                info = event["rate_limit_info"]
                if info.get("isUsingOverage") or info.get("status") == "rejected":
                    raise SystemExit(f"STOP: {info}")
            if event.get("type") == "result":
                if event.get("is_error"):
                    raise SystemExit(f"STOP: {event}")
                return str(event.get("result", ""))
        raise SystemExit("STOP: the session has ended")

    async def __call__(self, prompt: str, schema: Row, seed: int) -> Row:
        async with self.one:
            for _ in range(3):
                began = time.monotonic()
                said = await self.say(prompt + FORM.format(schema=json.dumps(schema)))
                try:
                    found = json.loads(said[said.index("{") : said.rindex("}") + 1])
                except ValueError:
                    found = None
                row = {"asked for": schema["title"], "seed": seed, "reply": found,
                       "seconds": round(time.monotonic() - began, 1)}  # fmt: skip
                self.calls.append(row)
                with self.kept.open("a") as file:
                    file.write(json.dumps(row, ensure_ascii=False) + "\n")
                if isinstance(found, dict):
                    return found
        raise NoAnswer("no usable reply in 3 attempts")


async def ask(folder: Path) -> None:
    folder.mkdir(parents=True)
    async with Session(folder / "calls.jsonl") as session:
        for name in real2.IDEAS:
            before = len(session.calls)
            text = real2.idea(name)
            first = await ask_first(text, session, "", 1)
            many = len(session.calls)
            whole = await ask_more(text, first, session, 1, 1) if first.more else first
            (folder / f"{name}.json").write_text(whole.model_dump_json(indent=1) + "\n")
            (folder / f"{name}.txt").write_text(answers.page(whole))
            calls = [one["seconds"] for one in session.calls]
            print(json.dumps({
                "idea": name, "calls": len(calls) - before, "questions": len(whole.questions),
                "seconds to the first": round(sum(calls[before:many])),
                "seconds in all": round(sum(calls[before:])),
            }), flush=True)  # fmt: skip


def shuffle(out: Path, folders: list[Path]) -> None:
    """Each page gets a name of its own, so that no two are known to come from one model."""
    out.mkdir(parents=True)
    pages = [(folder, name) for folder in folders for name in real2.IDEAS]
    random.SystemRandom().shuffle(pages)
    key = {}
    for number, (folder, name) in enumerate(pages, 1):
        (out / f"{number}-{name}.txt").write_text((folder / f"{name}.txt").read_text())
        key[f"{number}-{name}"] = folder.name
    (out / "key.json").write_text(json.dumps(key))


SHEET: Row = {
    "title": "count", "type": "object", "required": ["points", "questions"],
    "properties": {
        "points": {"type": "array", "items": {
            "type": "object", "required": ["point", "noticed", "words"], "properties": {
                "point": {"type": "integer"},
                "noticed": {"enum": ["yes", "in part", "no"]},
                "words": {"type": "string"},
            }}},
        "questions": {"type": "array", "items": {
            "type": "object",
            "required": ["question", "gives_up", "how", "asked_already", "easier"],
            "properties": {
                "question": {"type": "integer"},
                "gives_up": {"type": "array", "items": {"type": "integer"}},
                "how": {"type": "string"},
                "asked_already": {"type": "boolean"},
                "easier": {"type": "boolean"},
            }}},
    },
}  # fmt: skip


async def count(folder: Path) -> None:
    told = (Path(__file__).parent / "brief-for-the-counting.md").read_text()
    points = json.loads((Path(__file__).parent / "points.json").read_text())
    async with Session(folder / "counts.jsonl") as session:
        for path in sorted(folder.glob("*.txt"), key=lambda one: int(one.name.split("-")[0])):
            name = path.stem.partition("-")[2]
            listed = "\n".join(f"{n}. {text}" for n, text in enumerate(points[name], 1))
            found = await session(told.format(points=listed, page=path.read_text()), SHEET, 1)
            (folder / f"{path.stem}.count.json").write_text(json.dumps(found, indent=1) + "\n")
            print(path.stem, flush=True)


if __name__ == "__main__":
    what, *rest = sys.argv[1:]
    if what == "ask":
        asyncio.run(ask(Path(rest[0])))
    elif what == "shuffle":
        shuffle(Path(rest[0]), [Path(one) for one in rest[1:]])
    else:
        asyncio.run(count(Path(rest[0])))
