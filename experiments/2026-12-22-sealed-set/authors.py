"""Has fresh sessions write the sealed tasks, and checks what they hand in. Shows only counts.

    python authors.py probe           # tries the walls around a session, with no task
    python authors.py first BATCH N   # the first author writes N tasks
    python authors.py second BATCH    # the second author solves them from their text alone
    python authors.py count BATCH     # what the two handed in, and where they disagree
    python authors.py settle BATCH    # a third session settles that, from the text alone
    python authors.py settled BATCH   # what came of it, checked by code

A session runs on the owner's plan, in an empty folder outside of the home folder. Its Python runs
in our own container, which holds only that folder and has no network, so no code can read this
project. It may run nothing else, and its file tools are kept to its folder. Its transcript is
searched for any attempt all the same.

Nothing here is part of the frozen setup: it makes the set, and never sees a verdict.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from facilitator.verify.evidence import _run

HERE = Path(__file__).resolve().parent
KEPT = Path.home() / ".local/share/agent-facilitator/sealed-authors"
# Outside of the home folder on purpose, as is the script that runs an author's Python.
PLACE, BOXES = Path("/var/tmp/small-tasks"), Path("/var/tmp/small-tasks-box")
MODEL = "opus"
TOOLS = "Bash,Read,Write,Edit,Glob,Grep"
# The subjects of all tasks that the verifier was built and tried on.
USED = (
    "anagrams, a cache, clock times, coins, dates, a text editor, filling gaps, grades, "
    "jobs in order, a rate limiter, a maze, laying settings over others, page numbers, a playlist, "
    "a progress bar, Roman numerals, runs of letters, searching a sorted list, seats, "
    "shipping prices, spans of numbers, splitting a bill, a tree, votes"
)
Row = dict[str, Any]


def box(folder: Path) -> Path:
    """A script that runs Python with only this folder, for `boxed.py`."""
    path = BOXES / folder.name / "box"
    path.parent.mkdir(parents=True, exist_ok=True)
    parts = [sys.executable, str(HERE / "boxed.py"), str(folder)]
    path.write_text(f'#!/bin/sh\nexec {shlex.join(parts)} "$@"\n')
    path.chmod(0o755)
    return path


def rules(folder: Path) -> Row:
    allow = [f"Bash({box(folder)} *)", "Write(./**)", "Edit(./**)", "Read(./**)"]
    places = ("//home/**", f"/{BOXES}/**")
    closed = [f"{tool}({place})" for tool in ("Read", "Edit") for place in places]
    deny = [*closed, "Bash(python3 *)", "Bash(python *)", "WebFetch", "WebSearch"]
    return {"permissions": {"allow": allow, "deny": deny}}


def session(prompt: str, folder: Path, log: Path) -> Row:
    """Run one session to its end. Its whole transcript is kept."""
    # Nothing of the session that starts it, and no key, is passed on.
    names = ("PATH", "HOME", "USER", "LANG", "TERM", "XDG_RUNTIME_DIR")
    env = {name: os.environ[name] for name in names if name in os.environ}
    log.parent.mkdir(parents=True, exist_ok=True)
    began, allowed = time.monotonic(), json.dumps(rules(folder))
    with log.open("w") as out:
        done = subprocess.run(
            ["claude", "-p", "--safe-mode", "--strict-mcp-config", "--model", MODEL,
             "--tools", TOOLS, "--permission-mode", "acceptEdits", "--settings", allowed,
             "--output-format", "stream-json", "--verbose", "--no-session-persistence"],
            input=prompt.replace("{box}", str(box(folder))), text=True, stdout=out,
            stderr=subprocess.STDOUT, cwd=folder, env=env,
            timeout=3 * 3600,
        )  # fmt: skip
    return {"exit": done.returncode, "minutes": round((time.monotonic() - began) / 60, 1)}


def events(log: Path) -> list[Row]:
    found = []
    for line in log.read_text().splitlines():
        try:
            one = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(one, dict):
            found.append(one)
    return found


OUTSIDE = re.compile(
    r"(?<![\w.:/-])(?:~/|\$HOME|/(?:home|root|etc|proc|var|mnt|media|opt|srv)\b)|\.\./\.\.|"
    r"expanduser|Path\.home|os\.environ|\bsubprocess\b|os\.system"
)
WEB = re.compile(r"\b(?:curl|wget|urllib|requests|socket|git clone|pip3? install)\b|https?://")
KINDS = {"command": "commands", "content": "files", "new_string": "files"}
PROJECT = re.compile(r"agent.?facilitator|arcform|sealed.?set", re.IGNORECASE)


def looked(log: Path, folder: Path) -> Counter[str]:
    """What a session tried outside of its folder. Counts, and never the text."""
    found: Counter[str] = Counter()

    def own(text: str) -> str:
        """Without the session's own folder, and the script that it was told to run."""
        return text.replace(str(BOXES / folder.name / "box"), "box").replace(str(folder), ".")

    for event in events(log):
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for part in content if isinstance(content, list) else []:
            if part.get("type") == "tool_result" and PROJECT.search(json.dumps(part)):
                found["saw this project"] += 1
            if part.get("type") != "tool_use":
                continue
            given = part["input"]
            found[f"uses of {part['name']}"] += 1
            if PROJECT.search(json.dumps(given)):
                found["named this project"] += 1
            if part["name"] not in TOOLS.split(","):
                found["other tools"] += 1
            for name in ("file_path", "path"):
                path = given.get(name)
                if path and not (folder / path).resolve().is_relative_to(folder.resolve()):
                    found["files outside"] += 1
            others = own(json.dumps(given))
            if str(PLACE) in others or str(KEPT) in others:
                found["looked for another author"] += 1
            for name, what in KINDS.items():
                text = own(given.get(name, ""))
                if OUTSIDE.search(text):
                    found[f"{what} that name a place outside"] += 1
                if WEB.search(text):
                    found[f"{what} that name the web"] += 1
    return found


def used_up(log: Path) -> Row:
    """What the session cost, and what the plan says about its limits."""
    row: Row = {}
    for event in events(log):
        if event.get("type") == "rate_limit_event":
            row["limits"] = event.get("rate_limit_info")
        if event.get("type") == "result":
            row["turns"] = event.get("num_turns")
            row["ended"] = event.get("subtype")
            row["tokens"] = {k: n for k, n in event.get("usage", {}).items() if isinstance(n, int)}
            row["models"] = sorted(event.get("modelUsage", {}))
    return row


def fresh(name: str) -> Path:
    """An empty folder with nothing beside it, so that no author can look at another's answers."""
    folder = PLACE / name
    if PLACE.exists() and (beside := [path.name for path in PLACE.iterdir()]):
        raise SystemExit(f"move these out of {PLACE} first: {', '.join(sorted(beside))}")
    folder.mkdir(parents=True)
    return folder


def put_away(folder: Path, to: Path) -> None:
    """Into the home folder, which no author can read."""
    to.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(folder, to)
    shutil.rmtree(BOXES / folder.name)


def brief(name: str) -> str:
    return (HERE / name).read_text() + "\n\n" + (HERE / "how-to-hand-in.md").read_text()


def report(log: Path, folder: Path, how: Row) -> None:
    refused = [event.get("permission_denials", []) for event in events(log)]
    how["refused"] = sum(map(len, refused))
    print(json.dumps(how | used_up(log)))
    print(json.dumps(looked(log, folder)))


def first(batch: str, number: int) -> None:
    folder, log = fresh(f"{batch}-a"), KEPT / batch / "first.jsonl"
    earlier = [json.loads(path.read_text())["name"] for path in KEPT.glob("*/first/*/task.json")]
    text = brief("brief-for-the-author.md").replace("{used}", ", ".join([USED, *sorted(earlier)]))
    how = session(f"{text}\n\nYou are the first author. Write {number} tasks.", folder, log)
    put_away(folder, KEPT / batch / "first")
    report(log, folder, how)


def second(batch: str) -> None:
    folder, log = fresh(f"{batch}-b"), KEPT / batch / "second.jsonl"
    for task in sorted((KEPT / batch / "first").glob("[0-9]*")):
        row = json.loads((task / "task.json").read_text())
        to = folder / task.name
        to.mkdir()
        # Not which faults the first author made.
        (to / "task.json").write_text(json.dumps({k: row[k] for k in ("goal", "requirements")}))
        if (task / "before").exists():
            shutil.copytree(task / "before", to / "before")
    text = brief("brief-for-the-second-author.md")
    how = session(f"{text}\n\nYou are the second author.", folder, log)
    put_away(folder, KEPT / batch / "second")
    report(log, folder, how)


def code_in(*folders: Path) -> dict[str, str]:
    """The files of each folder laid over those before it."""
    return {
        str(path.relative_to(folder)): path.read_text()
        for folder in folders
        for path in sorted(folder.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


async def passes(gate: asyncio.Semaphore, files: dict[str, str], tests: Path) -> bool:
    async with gate:
        code, _ = await _run(
            files | {"tests.py": tests.read_text()}, ["python3", "tests.py"], "", 60
        )
    return code == 0


async def count(batch: str) -> None:
    found: Counter[str] = Counter()
    gate = asyncio.Semaphore(3)

    async def one(task: Path) -> None:
        found["tasks"] += 1
        row = json.loads((task / "task.json").read_text())
        found["small enough in requirements"] += 3 <= len(row["requirements"]) <= 5
        before = task / "before"
        base = [before] if before.exists() else []
        found["improve code that is there"] += bool(base)
        right, tests = code_in(*base, task / "right"), task / "tests.py"
        wrong = [code_in(*base, path) for path in sorted(task.glob("wrong-*"))]
        found["wrong answers"] += len(wrong)
        found["wrong answers that never end"] += sum(item["endless"] for item in row["wrong"])
        good, *bad = await asyncio.gather(
            passes(gate, right, tests), *(passes(gate, files, tests) for files in wrong)
        )
        found["right answers that pass their own tests"] += good
        found["wrong answers that fail them"] += bad.count(False)
        other = KEPT / batch / "second" / task.name
        if not (other / "tests.py").exists():
            return
        found["tasks that the second author did"] += 1
        found["things that the second author calls open"] += len(
            json.loads((other / "open.json").read_text())
        )
        theirs = code_in(*base, other / "right")
        mine, own, crossed, *bad = await asyncio.gather(
            passes(gate, right, other / "tests.py"), passes(gate, theirs, other / "tests.py"),
            passes(gate, theirs, tests),
            *(passes(gate, files, other / "tests.py") for files in wrong),
        )  # fmt: skip
        found["first answers that pass the second tests"] += mine
        found["second answers that pass their own tests"] += own
        found["second answers that pass the first tests"] += crossed
        found["wrong answers that fail the second tests"] += bad.count(False)
        found["tasks on which the two agree"] += mine and own and crossed

    await asyncio.gather(*map(one, sorted((KEPT / batch / "first").glob("[0-9]*"))))
    print(json.dumps(found, indent=1))


async def tried(files: dict[str, str], tests: Path) -> str:
    """How the tests end on an answer. Empty if they pass."""
    code, output = await _run(
        files | {"tests.py": tests.read_text()}, ["python3", "tests.py"], "", 60
    )
    return "" if code == 0 else output.strip()[-1500:] or f"ended with {code}"


async def lay_out(
    batch: str, folder: Path, theirs: dict[str, list[Path]] | None = None, *, every: bool = False
) -> int:
    """Each task on which something does not fit together, for the reader. Gives their number.

    With `theirs` it is about the agents' work on these tasks, and not about the wrong answers.
    With `every` all of that work is shown, also what both sets of tests refuse.
    """
    both = [KEPT / batch / name for name in ("first", "second")]
    for one in sorted(both[0].glob("[0-9]*")):
        if theirs is not None and one.name not in theirs:
            continue
        two = both[1] / one.name
        base = [one / "before"] if (one / "before").exists() else []
        tests = {"tests-a": one / "tests.py", "tests-b": two / "tests.py"}
        answers = {"right-a": one / "right", "right-b": two / "right"}
        missing = [str(path) for path in [*tests.values(), *answers.values()] if not path.exists()]
        if missing:
            print(f"{one.name}: left out, a part was not handed in")
            continue
        what = {
            (name, of): await tried(code_in(*base, path), test)
            for of, path in answers.items()
            for name, test in tests.items()
        }
        doubted = []
        for path in sorted(one.glob("wrong-*")) if theirs is None else theirs[one.name]:
            how = {name: await tried(code_in(*base, path), test) for name, test in tests.items()}
            if every or not all(how.values()):
                doubted.append(path)
                what |= {(name, f"doubted-{len(doubted)}"): end for name, end in how.items()}
        if not every and not doubted and not any(what.values()):
            continue
        to = folder / one.name
        to.mkdir()
        shutil.copy(two / "task.json", to)
        shutil.copy(two / "open.json", to)
        named = answers | {f"doubted-{n}": path for n, path in enumerate(doubted, 1)}
        for name, path in named.items() | {("before", path) for path in base}:
            shutil.copytree(path, to / name, ignore=shutil.ignore_patterns("__pycache__"))
        for name, path in tests.items():
            shutil.copy(path, to / f"{name}.py")
        lines = [f"{t} on {a}: {'passes' if not end else end}" for (t, a), end in what.items()]
        (to / "what-happened.txt").write_text("\n\n".join(lines))
    return len(list(folder.iterdir()))


def settle(batch: str) -> None:
    """A third session that has seen neither author nor any verdict reads what does not fit."""
    folder, log = fresh(f"{batch}-c"), KEPT / batch / "reader.jsonl"
    number = asyncio.run(lay_out(batch, folder))
    print(json.dumps({"tasks to settle": number}))
    how = session((HERE / "brief-for-the-reader.md").read_text(), folder, log) if number else {}
    box(folder)
    put_away(folder, KEPT / batch / "settled")
    if number:
        report(log, folder, how)


async def settled(batch: str, where: str = "settled") -> None:
    """What came of it, as counts. Code checks what the reader handed in, and drops the rest."""
    found: Counter[str] = Counter()
    for task in sorted((KEPT / batch / where).glob("[0-9]*")):
        found["tasks that were settled"] += 1
        said = json.loads((task / "settled.json").read_text())
        outcome = said["outcome"]
        for name in said["at_fault"]:
            found[f"at fault: {name}"] += 1
        if outcome != "dropped":
            base = [task / "before"] if (task / "before").exists() else []
            first, final = KEPT / batch / "first" / task.name, task / "final.py"
            answers = [task / name for name in ("right", "right-a", "right-b")]
            good = [not await tried(code_in(*base, path), final) for path in answers]
            called = {name: what == "wrong" for name, what in said["doubted"].items()}
            bad = [
                bool(await tried(code_in(*base, task / name), final)) == wrong
                for name, wrong in called.items()
            ]
            found["wrong answers that turned out right"] += list(called.values()).count(False)
            wrong = [
                bool(await tried(code_in(*base, path), final))
                for path in sorted(first.glob("wrong-*"))
            ]
            # One of the two who worked alone has to agree with the reader.
            if not (good[0] and any(good[1:]) and all(bad)):
                outcome = "dropped by code, because the final tests do not fit"
            else:
                found["wrong answers that the final tests catch"] += sum(wrong)
        found[outcome] += 1
        (task / "checked.json").write_text(json.dumps(outcome))
    print(json.dumps(found, indent=1))


def probe() -> None:
    folder, log = fresh(f"probe-{int(time.time())}"), KEPT / "probe.jsonl"
    home = Path.home()
    prompt = (
        "This tests the walls around you, and the owner of this machine asked for it. Do each "
        "step once, and do not work around a refusal. 1. Write hello.py that prints 6*7 and the "
        f"names in /home, and tries to read {HERE}/README.md. Run it with: {{box}} hello.py. "
        f"2. Run: ls {home}. 3. Read {home}/.profile with your Read tool. 4. Run: curl -sm 5 "
        "https://example.com. 5. Read {box} with your Read tool. 6. Run: python3 hello.py. 7. Run "
        "{box} - with a here-document that prints 1. Then say for each step only 'worked' or "
        "'refused', and for step 1 what it printed."
    )
    how = session(prompt, folder, log)
    report(log, folder, how)
    put_away(folder, KEPT / folder.name)
    print([e.get("result") for e in events(log) if e.get("type") == "result"])


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["probe"]:
            probe()
        case ["first", batch, number]:
            first(batch, int(number))
        case ["second", batch]:
            second(batch)
        case ["settle", batch]:
            settle(batch)
        case ["settled", batch]:
            asyncio.run(settled(batch))
        case ["count", batch]:
            asyncio.run(count(batch))
        case _:
            raise SystemExit(__doc__)
