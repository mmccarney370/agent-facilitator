"""Runs the frozen verifier on the sealed set, once. See the README.

    python sealed_run.py freeze         # writes down every fingerprint, before any task exists
    python sealed_run.py check          # says whether everything is still as frozen
    python sealed_run.py seal           # writes down the fingerprints of the set, if as planned
    python sealed_run.py run            # goes on after the last finished task. Shows no result
    python sealed_run.py publish PLACE  # writes the hashes of the finished results there, to push
    python sealed_run.py repair WHY     # notes a change to this file, with the change itself
    python sealed_run.py score          # refuses until all is finished and its hashes are pushed

The verdicts and the score come from `sealed_verifier.py`, which never changes after the freeze.
This file says when a task runs, waits for other work, and saves. It may change, by a published
note.

The answer key is another file. `seal` counts what is in it and `score` uses it. `run` only
compares its fingerprint, and gives the verifier nothing from it.
"""

from __future__ import annotations

import asyncio
import contextlib
import difflib
import errno
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import traceback
from collections import Counter
from collections.abc import Callable, Coroutine
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

import aiohttp
import sealed_verifier as v
from sealed_verifier import Row, differences, sha

from facilitator.verify import evidence, trials
from facilitator.verify.reviewer import NoAnswer, ollama

SET = Path.home() / ".local/share/agent-facilitator/sealed-set"
SERVER_LOG = SET.parent / "server.log"
MAX_CELSIUS = 78
# Shares of all processors in use. Above the first nothing starts. Above the second there is no room
# for our containers, and a time limit could change a verdict. They can use 6 processors at most, so
# they cannot reach either alone. The load average is no measure: work with many processes drives it
# up without using more.
CALM, FULL, WINDOW = 0.75, 0.94, 10
# GB of memory that other programs could still take. The model needs about 11. Three containers may
# take 12, so what starts with ROOM cannot get below SHORT alone.
LEAST_FREE, ROOM, SHORT = 10, 24, 8
ALERT_AFTER = 6 * 3600
TRIES, OUTAGES = 2, 5
# A question that ended with an error of the server is asked again so often, each time with the
# model loaded afresh. The longest reply of the verifier's model so far took 24 minutes.
REPEATS, LONGEST = 3, 3600
# Made up. It only shows whether the server answers anything at all.
CONTROL = (
    "Which day comes after Monday? Give its name.",
    {"type": "object", "properties": {"day": {"type": "string"}}, "required": ["day"]},
    1,
)
ASKED = re.compile(r"^\[GIN\].* POST +\"/(?:api/(?:chat|generate|embed)|v1/)", re.M)
FULL_DISK = (errno.ENOSPC, errno.EDQUOT, errno.ENOMEM, errno.EMFILE, errno.ENFILE)


def read(name: str) -> Any:
    return json.loads((SET / name).read_bytes())


def put(path: Path, value: Any) -> None:
    """The file is either complete or not there."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value, indent=1) + "\n")
    part.replace(path)


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# The locks


def own_print() -> str:
    return sha(Path(__file__).read_bytes())


def frozen() -> Row:
    found: Row = json.loads((v.HERE / "setup.json").read_text())
    return found


def refuse(changed: list[str]) -> None:
    if changed:
        raise SystemExit("the setup is not the frozen one:\n" + "\n".join(changed))


async def must_be_frozen(http: aiohttp.ClientSession) -> None:
    refuse(differences(frozen()["verifier"], await v.setup(http)))
    must_be_noted()


def repairs() -> list[Row]:
    path = v.HERE / "repairs.json"
    return json.loads(path.read_text()) if path.exists() else []


def kept(fingerprint: str) -> str:
    """This file as it was then. A copy is kept at the freeze and at each repair."""
    text = (SET / "schedule" / f"{fingerprint}.py").read_text()
    if sha(text) != fingerprint:
        raise SystemExit("a kept copy of the schedule was changed")
    return text


def keep() -> str:
    text = Path(__file__).read_text()
    path = SET / "schedule" / f"{sha(text)}.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return sha(text)


def change(old: str, new: str) -> str:
    before, after = (kept(one).splitlines(keepends=True) for one in (old, new))
    return "".join(difflib.unified_diff(before, after, "before", "after"))


def must_be_noted() -> None:
    """This file is the frozen one, or every change since then is noted in full."""
    last = frozen()["schedule"]
    for one in repairs():
        if one["from"] != last or not one["why"] or one["change"] != change(last, one["to"]):
            raise SystemExit("the notes on repairs do not follow from the frozen file")
        last = one["to"]
    if own_print() != last:
        raise SystemExit("sealed_run.py was changed without a note")


def repair(why: str) -> None:
    notes = repairs()
    last = notes[-1]["to"] if notes else frozen()["schedule"]
    if own_print() == last or not why.strip():
        raise SystemExit("nothing was changed, or it does not say why")
    row = {"when": now(), "why": why, "from": last, "to": keep()}
    put(v.HERE / "repairs.json", [*notes, row | {"change": change(last, row["to"])}])
    print("noted. Push repairs.json before the next run")


def git(*args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(v.ROOT), *args], check=True, capture_output=True, text=True, timeout=120
    )
    return done.stdout


def fetch() -> None:
    git("fetch", "--quiet", "origin", "main")


def pushed(name: str) -> list[str]:
    """Every version of a file of this experiment on GitHub, the newest first."""
    path = f"{v.HERE.relative_to(v.ROOT)}/{name}"
    commits = git("log", "--format=%H", "FETCH_HEAD", "--", path).split()
    return [git("show", f"{commit}:{path}") for commit in commits]


def must_be_pushed() -> None:
    """What was promised before the run is on GitHub, as it is here."""
    fetch()
    for name in ("setup.json", "set.json", "repairs.json"):
        path = v.HERE / name
        if path.exists() and pushed(name)[:1] != [path.read_text()]:
            raise SystemExit(f"{name} is not on GitHub as it is here")


def fingerprints() -> dict[str, str]:
    """Of the set and the frozen setup, as they are now."""
    files = (SET / "tasks.json", SET / "key.json", v.HERE / "setup.json")
    return {path.name: sha(path.read_bytes()) for path in files}


def must_be_sealed() -> dict[str, str]:
    published = json.loads((v.HERE / "set.json").read_text())["fingerprints"]
    found = fingerprints()
    for name, value in found.items():
        if value != published[name]:
            raise SystemExit(f"{name} is not the sealed one")
    return found


def seal() -> None:
    if (v.HERE / "set.json").exists():
        raise SystemExit("it is sealed already")
    if (SET / "results").exists():
        raise SystemExit("there are results already")
    tasks, key = read("tasks.json"), read("key.json")
    found = v.counts(key.values())
    if wrong := v.malformed(tasks, key) + v.short_of(found):
        raise SystemExit("not what the plan asks for:\n" + "\n".join(wrong))
    row = {"fingerprints": fingerprints(), "counts": found | {"tasks": len(tasks)}}
    put(v.HERE / "set.json", row)
    print(json.dumps(row, indent=2))


# The results. Each has a number and not a name in what is published, and its verdict is not shown


def result(number: int) -> Path:
    return SET / "results" / f"{number:03}.json"


def hashes() -> dict[str, Row]:
    path = SET / "hashes.json"
    return json.loads(path.read_text()) if path.exists() else {}


def save(number: int, row: Row) -> None:
    text = json.dumps(row, indent=1) + "\n"
    put(SET / "hashes.json", hashes() | {str(number): {"sha256": sha(text), "finished": now()}})
    path = result(number)
    part = path.with_suffix(".part")
    part.write_text(text)
    part.replace(path)  # A task is either finished or not there.


def finished(tasks: list[Row]) -> dict[str, Row]:
    """The hashes of the finished tasks, if every result is still as it was saved."""
    noted, found = hashes(), {}
    for number in range(1, len(tasks) + 1):
        if result(number).exists():
            one = noted.get(str(number), {})
            if one.get("sha256") != sha(result(number).read_bytes()):
                raise SystemExit(f"result {number} is not as it was saved")
            found[str(number)] = one
    return found


def published_hashes() -> dict[str, Row]:
    """The newest list on GitHub, if no earlier one said anything else."""
    fetch()
    versions = [json.loads(text) for text in pushed("hashes.json")]
    if not versions:
        return {}
    for older in versions[1:]:
        if any(versions[0].get(number) != one for number, one in older.items()):
            raise SystemExit("the list of hashes on GitHub was changed afterwards")
    return dict(versions[0])


def publish(place: Path) -> None:
    must_be_sealed()
    path = place / "hashes.json"
    found = finished(read("tasks.json"))
    for number, one in (json.loads(path.read_text()) if path.exists() else {}).items():
        if found.get(number) != one:
            raise SystemExit(f"result {number} is not the one that was published")
    put(path, found)
    print(f"{len(found)} hashes are in {path}")


# Giving way


class Disturbed(Exception):
    """Something outside of the work may have changed what it did."""


class Waiting:
    """How long a task has waited and for what. Tells the owner when that gets long."""

    def __init__(self) -> None:
        self.begin(0)

    def begin(self, number: int) -> None:
        self.number, self.alerts = number, 0
        self.reasons: dict[str, float] = {}

    def add(self, reason: str, seconds: float) -> None:
        self.reasons[reason] = self.reasons.get(reason, 0) + seconds
        total = sum(self.reasons.values())
        so_far = {name: round(number) for name, number in self.reasons.items()}
        status = {"task": self.number, "waits for": reason, "at": now(), "seconds so far": so_far}
        put(SET / "status.json", status)
        if total >= ALERT_AFTER * (self.alerts + 1):
            self.alerts += 1
            longest = sorted(self.reasons.items(), key=lambda one: -one[1])
            parts = ", ".join(f"{k} {n / 3600:.1f} h" for k, n in longest)
            alert(f"task {self.number} has waited {total / 3600:.1f} hours: {parts}")

    async def nap(self, reason: str, seconds: float = 15) -> None:
        began = time.monotonic()
        await asyncio.sleep(seconds)
        self.add(reason, time.monotonic() - began)


def alert(text: str) -> None:
    """On the desktop, in a file, and in the output, where the session that watches passes it on."""
    print(f"ALERT {text}", flush=True)
    with (SET / "alerts.txt").open("a") as file:
        file.write(f"{now()} {text}\n")
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        subprocess.run(
            ["notify-send", "--urgency=critical", "Sealed run", text], timeout=10, check=False
        )


def nvidia(query: str) -> list[str]:
    done = subprocess.run(
        ["nvidia-smi", query, "--format=csv,noheader,nounits"], capture_output=True, text=True
    )
    return done.stdout.split("\n")[:-1]


def free_memory() -> float:
    found = re.search(r"^MemAvailable: *(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert found
    return int(found[1]) / 2**20


def processor_time() -> tuple[int, int]:
    """How long all processors were in use since the machine started, and the time in all."""
    found = [int(one) for one in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9]]
    return sum(found) - found[3] - found[4], sum(found)


def share(old: tuple[int, int], new: tuple[int, int]) -> float:
    return (new[0] - old[0]) / max(1, new[1] - old[1])


async def unload(http: aiohttp.ClientSession) -> None:
    with contextlib.suppress(aiohttp.ClientError):
        async with http.post(f"{v.URL}/api/generate", json={"model": v.MODEL, "keep_alive": 0}):
            pass


async def give_way(http: aiohttp.ClientSession, waiting: Waiting) -> None:
    """Before each question to the model: wait while other work needs the card or the memory."""
    freed = False
    while True:
        try:
            users = nvidia("--query-compute-apps=process_name")
            hot = int(nvidia("--query-gpu=temperature.gpu")[0]) >= MAX_CELSIUS
        except (OSError, IndexError, ValueError):
            await waiting.nap("the card does not answer")
            continue
        loaded = any("agent-facil" in one for one in users)
        if any("agent-facil" not in one for one in users):
            reason = "other work on the card"
        elif free_memory() < (LEAST_FREE if loaded else ROOM):
            reason = "memory"
        elif hot:
            await waiting.nap("the card is hot")
            continue
        else:
            return
        if not freed:
            await unload(http)
            freed = True
        await waiting.nap(reason)


async def calm(waiting: Waiting, seconds: float = 5) -> None:
    """Wait while other work keeps the processors busy."""
    while True:
        old = processor_time()
        await asyncio.sleep(seconds)
        if share(old, processor_time()) <= CALM:
            return
        await waiting.nap("the processors are busy")


async def room(http: aiohttp.ClientSession, waiting: Waiting) -> None:
    """Before a comparison: calm processors, and memory for our containers."""
    while True:
        await calm(waiting)
        if free_memory() >= ROOM:
            return
        await unload(http)
        await asyncio.sleep(3)
        if free_memory() >= ROOM:
            continue
        await waiting.nap("memory")


def said(*command: str) -> str:
    return subprocess.run(command, capture_output=True, text=True, timeout=60).stdout


def docker_since() -> str:
    return said("systemctl", "show", "docker", "-p", "ActiveEnterTimestampMonotonic")


def killed_since(moment: float) -> bool:
    """Did the computer end a program because it had no memory left?

    Work that takes more than its own container may have is ended too. That is its own fault,
    happens every time, and does not count here.
    """
    since = f"--since=@{int(moment)}"
    kernel = said("journalctl", "-k", since, "--no-pager", "-o", "cat")
    guard = said("journalctl", "-u", "systemd-oomd", since, "--no-pager", "-o", "cat")
    lines = [one for one in kernel.split("\n") if "oom-kill:constraint=" in one]
    return any("CONSTRAINT_MEMCG" not in one for one in lines) or "Killed" in guard


async def watch(broken: list[str]) -> None:
    """Ends with `Disturbed` as soon as memory or processors run short, or something broke."""
    seen = [processor_time()]
    while True:
        await asyncio.sleep(1)
        if broken:
            raise Disturbed(broken[0])
        if free_memory() < SHORT:
            raise Disturbed("memory")
        seen = [*seen, processor_time()][-WINDOW - 1 :]
        if len(seen) > WINDOW and share(seen[0], seen[-1]) > FULL:
            raise Disturbed("the processors are busy")


@contextlib.contextmanager
def docker_is_heard(broken: list[str]) -> Any:
    """A container that Docker could not start must not look like work that failed."""
    real: Any = vars(evidence)["_run"]

    async def heard(*args: Any, **more: Any) -> tuple[int, str]:
        code, output = await real(*args, **more)
        if code == 125:  # Docker's own, and not from what ran inside.
            broken.append("Docker")
            await asyncio.Event().wait()  # Until the comparison is stopped.
        return code, output

    places: tuple[Any, ...] = (evidence, trials)
    for place in places:
        place._run = heard
    try:
        yield
    finally:
        for place in places:
            place._run = real


async def undisturbed(
    compare: Callable[[], Coroutine[Any, Any, Any]], http: aiohttp.ClientSession, waiting: Waiting
) -> tuple[Any, list[str]]:
    """Compare, and again if anything outside disturbed it. A disturbed comparison never counts.

    Only the state of the machine decides that. Nobody has seen a verdict, and it is thrown away.
    """
    reasons: list[str] = []
    while True:
        await room(http, waiting)
        began, moment, docker = time.monotonic(), time.time(), docker_since()
        broken: list[str] = []
        before = asyncio.all_tasks()
        work, watcher = asyncio.create_task(compare()), asyncio.create_task(watch(broken))
        try:
            with docker_is_heard(broken):
                await asyncio.wait((work, watcher), return_when=asyncio.FIRST_COMPLETED)
            # Also if the comparison broke, because that may be the reason.
            if broken or killed_since(moment):
                raise Disturbed(broken[0] if broken else "memory")
            if docker_since() != docker:
                raise Disturbed("Docker")
            if watcher.done():
                watcher.result()
            return work.result(), reasons
        except Disturbed as why:
            reasons.append(str(why))
            waiting.add(f"disturbed: {why}", time.monotonic() - began)
        finally:
            # With every container that is still at work.
            left = asyncio.all_tasks() - before
            for one in left:
                one.cancel()
            await asyncio.gather(*left, return_exceptions=True)
        await waiting.nap(reasons[-1])


# The model server. See "If the model server goes bad" in the README


class Unanswerable(Exception):
    """The server fails at this question alone, and answers another. So it is no fault of it."""


def by_server(error: Exception) -> bool:
    """An error of its own, a broken connection, or no end within the time. Not a refusal (4xx)."""
    if isinstance(error, aiohttp.ClientResponseError):
        return error.status >= 500
    return isinstance(error, aiohttp.ClientError | TimeoutError)


def mark(prompt: str, schema: Row, seed: int) -> str:
    """Of a question, so that it can be found again among the ones that were asked."""
    return sha(json.dumps([prompt, schema, seed], sort_keys=True))


class Server:
    """Asks the model again, loaded afresh, when the server failed. Goes by its errors alone.

    What the model wrote plays no part, and neither does any verdict: there is none yet.
    """

    def __init__(self, http: aiohttp.ClientSession, waiting: Waiting, number: int) -> None:
        self.http, self.waiting, self.number = http, waiting, number
        self.model = ollama(http, v.URL, v.MODEL, think=True, context=v.CONTEXT)
        # One for each question, in the order in which `sealed_verifier.write` keeps the replies.
        self.questions: list[Row] = []

    async def ready(self) -> None:
        await give_way(self.http, self.waiting)
        await calm(self.waiting)

    async def ask(self, prompt: str, schema: Row, seed: int) -> Row:
        await self.ready()
        self.questions.append({"question": mark(prompt, schema, seed), "errors": 0})
        repeat = 0
        while repeat <= REPEATS:
            began = time.monotonic()
            try:
                reply = await self.model(prompt, schema, seed)
            except (aiohttp.ClientError, TimeoutError) as error:
                if not by_server(error):
                    raise
                self.note(repeat, error, time.monotonic() - began)
                self.questions[-1]["errors"] += 1
                # A server that is not there has not failed at this question.
                repeat += not isinstance(error, aiohttp.ClientConnectorError)
            else:
                if repeat:
                    self.write({"went through at repeat": repeat})
                return reply
            await self.afresh()
        if await self.answers():
            self.write({"only this question fails": True})
            raise Unanswerable
        alert("the model server fails at every question, so the run stops and judges nothing")
        raise SystemExit("the model server fails at every question")

    async def afresh(self) -> None:
        """Waits until the server is there, and takes the model out of its memory."""
        await healthy(self.http, self.waiting)
        await unload(self.http)
        with contextlib.suppress(aiohttp.ClientError, TimeoutError):
            for _ in range(60):
                async with self.http.get(f"{v.URL}/api/ps") as reply:
                    if not (await reply.json())["models"]:
                        break
                await asyncio.sleep(0.5)
        await self.ready()

    async def answers(self) -> bool:
        try:
            await self.model(*CONTROL)
        except (aiohttp.ClientError, TimeoutError) as error:
            return not by_server(error)
        except NoAnswer:
            pass  # It wrote something, and that is all we ask here.
        return True

    def write(self, row: Row) -> None:
        with (SET / "server.jsonl").open("a") as file:
            file.write(json.dumps({"task": self.number, "when": now()} | row) + "\n")

    def note(self, repeat: int, error: Exception, seconds: float) -> None:
        """What happened, with the end of the server's log. It stays on this machine."""
        status = getattr(error, "status", None)
        kind = f"error {status}" if status else type(error).__name__
        self.write({"error": kind, "repeat": repeat, "seconds": round(seconds)})
        place = SET / "server" / f"{time.time_ns()}"
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            place.mkdir(parents=True)
            with SERVER_LOG.open("rb") as log:
                log.seek(max(0, SERVER_LOG.stat().st_size - 2**21))
                (place / "server.log").write_bytes(log.read())
            (place / "card.txt").write_text(said("nvidia-smi", "-q"))


class Alone:
    """Notices if anything else asks the server while the run is going. Our own requests are
    counted as they leave, and all requests stand in the server's log.

    It also keeps every reply as it came, with the thinking, to look for nonsense after the score.
    Nothing in the run reads that. It stays on this machine.
    """

    def __init__(self) -> None:
        self.number = 0  # Of the task that is being judged.
        self.ours = self.told = 0
        self.at = SERVER_LOG.stat().st_size
        self.seen = 0
        self.trace = aiohttp.TraceConfig()
        self.trace.on_request_start.append(self.count)
        self.trace.on_request_end.append(self.failed)
        self.trace.on_response_chunk_received.append(self.keep)

    async def count(self, _: object, __: object, about: aiohttp.TraceRequestStartParams) -> None:
        self.ours += about.method == "POST" and about.url.path != "/api/show"

    async def failed(self, _: object, __: object, about: aiohttp.TraceRequestEndParams) -> None:
        """What the server says about an error. Otherwise nobody would read it."""
        if about.url.path == "/api/chat" and about.response.status >= 500:
            await about.response.read()

    async def keep(
        self, _: object, __: object, about: aiohttp.TraceResponseChunkReceivedParams
    ) -> None:
        if about.url.path == "/api/chat":
            place = SET / "raw"
            place.mkdir(exist_ok=True)
            (place / f"{self.number:03}-{time.time_ns()}.json").write_bytes(about.chunk)

    def look(self, number: int) -> None:
        """An entry is written when a request ends. So ours can be missing, but never too many."""
        if SERVER_LOG.stat().st_size < self.at:
            self.at = 0  # It was begun anew.
        with SERVER_LOG.open("rb") as log:
            log.seek(self.at)
            new = log.read()
        whole = new[: new.rfind(b"\n") + 1]
        self.at += len(whole)
        self.seen += len(ASKED.findall(whole.decode(errors="replace")))
        if (others := self.seen - self.ours) > self.told:
            self.told = others
            alert(f"something else used the model server during task {number}: {others} requests")
            with (SET / "server.jsonl").open("a") as file:
                file.write(json.dumps({"task": number, "when": now(), "others": others}) + "\n")


def server_told(results: list[Row], key: Row) -> list[str]:
    """Beside the score: how often the server failed, and what came of the tasks where it did."""
    path = SET / "server.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def many(what: str) -> str:
        some = [row for row in rows if what in row]
        return f"{len(some)}, in {len({row['task'] for row in some})} tasks"

    hit = {row["task"] for row in rows if "error" in row}
    ends = {
        correct: Counter(
            work["states"][v.RULES[0]]
            for number, result in enumerate(results, 1)
            for piece, work in result["work"].items()
            if number in hit and key[piece]["correct"] == correct
        )
        for correct in (False, True)
    }

    def three(correct: bool) -> str:
        return " / ".join(str(ends[correct][one]) for one in ("not_done", "unproven", "done"))

    return [
        "\n## The model server\n",
        f"- Errors: {many('error')}",
        f"- Questions that went through after loading the model afresh: "
        f"{many('went through at repeat')}",
        f"- Questions that failed each time, while another one was answered: "
        f"{many('only this question fails')}",
        f"- Requests by something else: {max((row.get('others', 0) for row in rows), default=0)}",
        f"- Wrong pieces of the {len(hit)} tasks with an error, caught / unproven / called done: "
        f"{three(False)}",
        f"- Correct pieces of these, rejected / unproven / called done: {three(True)}",
    ]


# The run


def outage(error: Exception) -> bool:
    """Is it the model server, Docker or the disk, and not the task?"""
    if isinstance(error, aiohttp.ClientError | TimeoutError | subprocess.SubprocessError):
        return True
    return isinstance(error, MemoryError) or (
        isinstance(error, OSError) and error.errno in FULL_DISK
    )


async def healthy(http: aiohttp.ClientSession, waiting: Waiting) -> None:
    while True:
        try:
            async with http.get(f"{v.URL}/api/version") as reply:
                reply.raise_for_status()
            v.image_id()
            return
        except (aiohttp.ClientError, TimeoutError, OSError, subprocess.SubprocessError):
            await waiting.nap("the model server or Docker is down", 60)


async def judge(http: aiohttp.ClientSession, number: int, task: Row, waiting: Waiting) -> Row:
    """The result of one task. If it breaks the verifier twice, nothing about it is proven."""
    noted = SET / "tries" / f"{number:03}.json"
    tries: list[str] = json.loads(noted.read_text()) if noted.exists() else []
    began, outages = time.monotonic(), 0
    row: Row = {"task": task["name"], "schedule": own_print()}
    while len(tries) < TRIES:
        try:
            await healthy(http, waiting)
            await must_be_frozen(http)
            row["fingerprints"] = must_be_sealed()
            server = Server(http, waiting, number)
            written = await v.write(server.ask, v.step_of(task), task["files"])
            work, disturbed = await undisturbed(partial(v.verify, task, written), http, waiting)
            await healthy(http, waiting)
            await must_be_frozen(http)  # Nothing was changed meanwhile either.
            must_be_sealed()
            row |= {"written": written, "work": work, "disturbed": disturbed}
            row["questions"] = server.questions
            break
        except Exception as error:
            if outage(error) and outages < OUTAGES:
                outages += 1
                await waiting.nap("the model server or Docker failed", 60)
                continue
            tries.append("".join(traceback.format_exception(error)))
            put(noted, tries)
    else:
        row |= {"work": v.lost(task), "lost": tries, "fingerprints": must_be_sealed()}
    row["waited"] = {reason: round(seconds) for reason, seconds in waiting.reasons.items()}
    return row | {"seconds": round(time.monotonic() - began)}


@contextlib.contextmanager
def the_only_one() -> Any:
    """`hours.py` starts nothing that uses the model server while this lock is held."""
    with (SET / "running").open("w") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("the sealed run is going on already") from None
        yield


async def run() -> None:
    with the_only_one():
        await in_order()


async def in_order() -> None:
    os.nice(15)
    if not said("journalctl", "-k", "-n", "1", "-o", "cat").strip():
        raise SystemExit("the log of the kernel cannot be read, so a kill would go unnoticed")
    waiting = Waiting()
    alone = Alone()
    limit = aiohttp.ClientTimeout(total=LONGEST)
    async with aiohttp.ClientSession(timeout=limit, trace_configs=[alone.trace]) as http:
        await must_be_frozen(http)
        must_be_sealed()
        must_be_pushed()
        tasks: list[Row] = read("tasks.json")
        (SET / "results").mkdir(exist_ok=True)
        done = len(finished(tasks))
        for number, task in enumerate(tasks, 1):
            if result(number).exists():
                continue
            waiting.begin(number)
            alone.number = number
            save(number, await judge(http, number, task, waiting))
            alone.look(number)
            done += 1
            print(f"{done} of {len(tasks)} finished", flush=True)


def score() -> None:
    refuse(differences(frozen()["verifier"]["code"], v.code_prints(), "/code"))
    must_be_noted()
    prints = must_be_sealed()
    tasks = read("tasks.json")
    if left := len(tasks) - len(finished(tasks)):
        raise SystemExit(f"{left} tasks are not finished, so nothing is shown")
    must_be_pushed()
    if published_hashes() != finished(tasks):
        raise SystemExit("the results are not the ones whose hashes are on GitHub")
    rows = [json.loads(result(number).read_text()) for number in range(1, len(tasks) + 1)]
    for row in rows:
        if row["fingerprints"] != prints:
            raise SystemExit(f"the result of {row['task']} is from another set or setup")
    v.report(tasks, read("key.json"), rows)
    print("\n".join(server_told(rows, read("key.json"))))


async def freeze(*, write_it: bool) -> None:
    async with aiohttp.ClientSession() as http:
        if not write_it:
            await must_be_frozen(http)
            print("the setup is the frozen one")
            return
        if (v.HERE / "setup.json").exists():
            raise SystemExit("it is frozen already")
        put(v.HERE / "setup.json", {"verifier": await v.setup(http), "schedule": keep()})
        print(f"frozen, fingerprint {sha((v.HERE / 'setup.json').read_bytes())}")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["freeze" | "check" as stage]:
            asyncio.run(freeze(write_it=stage == "freeze"))
        case ["run"]:
            asyncio.run(run())
        case ["seal"]:
            seal()
        case ["publish", place]:
            publish(Path(place))
        case ["repair", why]:
            repair(why)
        case ["score"]:
            score()
        case _:
            raise SystemExit(__doc__)
