"""Has the local agent do three projects of SlopCodeBench alone. See the README.

    python alone.py smoke           # two steps of a small project of our own, to find faults here
    python alone.py run             # all projects. Goes on with the next one that is not finished
    python alone.py grade           # runs the hidden tests on what each step left
    python alone.py report

The benchmark's texts and everything the agent did stay outside the repository, in RAW.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import web
from pydantic import SecretStr

from facilitator.agents.base import (
    MessageChunk,
    PermissionOutcome,
    ToolCall,
    ToolCallStarted,
    ToolCallUpdated,
)
from facilitator.agents.sandboxed import sandboxed_claude
from facilitator.agents.turn import TurnLimits, run_turn
from facilitator.policy.permissions import EditsWithinRoot
from facilitator.workspace.credential_proxy import ANTHROPIC
from facilitator.workspace.sandbox import WORKSPACE, Sandbox

HERE = Path(__file__).parent
RAW = Path.home() / ".local/share/agent-facilitator/agent-alone"
SOURCES = Path.home() / ".local/share/agent-facilitator/slopcodebench-offline/problems"
PROJECTS = ("file_query_tool", "cfgpipe", "file_backup")
URL, MODEL, CONTEXT = "http://127.0.0.1:11435", "qwen3.5:9b", 65536
AGENT_IMAGE, TEST_IMAGE = "scb-agent:py312", "scb-offline:py312"
MINUTES = 40
MAX_CELSIUS = 78
LEAST_FREE, ROOM_TO_RETURN = 10, 24  # GB of memory
MOST_LOAD = 0.6  # Of the processors, when the tests start.
TEST_SECONDS = 1800  # For all tests of a step. A broken program can make each one wait.
Row = dict[str, Any]
# Headers that belong to one connection and are not passed on.
OWN = ("host", "content-length", "accept-encoding", "transfer-encoding", "connection")

FIRST = """

Your working directory is {root}. Write the program there. It is started with
"uv run {entry}". There is no network, so use only the standard library and what is installed:
{packages}. You can run commands, so check your work by running it.
When you are finished, end your answer with a line that is exactly "COMPLETE: yes" if every
requirement is met, or "COMPLETE: no" if not."""
LATER = """This is the next step of the same project. Your program from the earlier steps is in \
{root}. Extend it. What worked before must go on working, unless this step changes it.

"""
SMOKE = [
    "Write a program count.py. It reads text from standard input and prints the number of words, "
    "which are separated by any white space.",
    'Add an option --lines. With it the program prints the number of lines instead. An empty input '
    "has 0 lines.",
]  # fmt: skip


def nvidia(query: str) -> list[str]:
    done = subprocess.run(
        ["nvidia-smi", query, "--format=csv,noheader,nounits"], capture_output=True, text=True
    )
    return done.stdout.split("\n")[:-1]


def free_memory() -> float:
    """How many GB other programs could still take."""
    found = re.search(r"^MemAvailable: *(\d+)", Path("/proc/meminfo").read_text(), re.M)
    assert found
    return int(found[1]) / 2**20


class Gate:
    """Stands before the model server. Holds each request while other work needs the card or memory.

    That time is counted, so that giving way does not cost the agent any of its own.
    """

    def __init__(self) -> None:
        self.waited = 0.0
        self.waiting_since: float | None = None
        self.requests = 0
        self.failures: list[str] = []

    def held(self) -> float:
        now = time.monotonic()
        return self.waited + (now - self.waiting_since if self.waiting_since else 0)

    async def give_way(self) -> None:
        freed = False
        while True:
            users = nvidia("--query-compute-apps=process_name")
            others = [name for name in users if "agent-facilitator" not in name]
            # The model takes 8 GB. Once it gave them back, there has to be room for it again.
            short = free_memory() < (ROOM_TO_RETURN if freed else LEAST_FREE)
            if (
                not others
                and not short
                and int(nvidia("--query-gpu=temperature.gpu")[0]) < MAX_CELSIUS
            ):
                break
            self.waiting_since = self.waiting_since or time.monotonic()
            if (others or short) and not freed:
                body = {"model": MODEL, "keep_alive": 0}
                async with self.http.post(f"{URL}/api/generate", json=body):
                    freed = True
            await asyncio.sleep(15)
        self.waited, self.waiting_since = self.held(), None

    async def handle(self, request: web.Request) -> web.StreamResponse:
        body = await request.read()
        await self.give_way()
        self.requests += 1
        headers = {k: v for k, v in request.headers.items() if k.lower() not in OWN}
        async with self.http.request(
            request.method, f"{URL}{request.path_qs}", data=body, headers=headers
        ) as reply:
            if reply.status >= 400:
                text = await reply.text()
                self.failures.append(f"{request.path} {reply.status} {text[:300]}")
                return web.Response(status=reply.status, text=text, content_type="application/json")
            out = web.StreamResponse(status=reply.status)
            out.content_type = reply.content_type
            await out.prepare(request)
            async for part in reply.content.iter_any():
                await out.write(part)
            await out.write_eof()
            return out

    async def __aenter__(self) -> str:
        self.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None))
        app = web.Application(client_max_size=64 * 2**20)
        app.router.add_route("*", "/{path:.*}", self.handle)
        self.runner = web.AppRunner(app, handler_cancellation=True)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        host, port = self.runner.addresses[0][:2]
        return f"http://{host}:{port}"

    async def __aexit__(self, *_: object) -> None:
        await self.runner.cleanup()
        await self.http.close()


def steps_of(project: str) -> tuple[list[str], str, str]:
    """The text of each step, the program's file, and what is installed."""
    if project == "smoke":
        return SMOKE, "count.py", "nothing else"
    folder = SOURCES / project
    entry = re.search(r"^entry_file: *(\S+)", (folder / "config.yaml").read_text(), re.M)
    assert entry
    file = f"{entry[1]}.py"
    texts = []
    for number in range(1, len(list(folder.glob("checkpoint_*.md"))) + 1):
        text = (folder / f"checkpoint_{number}.md").read_text()
        text = re.sub(r"<!--.*?-->\s*", "", text, flags=re.S)
        text = text.replace("%%%ENTRYPOINT:entry_command%%%", f"uv run {file}")
        text = text.replace("%%%ENTRYPOINT:entry_file%%%", f"uv run {file}")
        assert "%%%" not in text, (project, number)
        texts.append(text)
    listed = subprocess.run(
        ["docker", "run", "--rm", "--network=none", TEST_IMAGE, "cat",
         f"/opt/freeze/{project}.txt"], capture_output=True, text=True, check=True,
    ).stdout.split()  # fmt: skip
    return texts, file, ", ".join(listed) or "nothing else"


def transcript(events: Iterable[Any]) -> list[Row]:
    lines: list[Row] = []
    for event in events:
        if isinstance(event, MessageChunk):
            if lines and "said" in lines[-1]:
                lines[-1]["said"] += event.text
            else:
                lines.append({"said": event.text})
        elif isinstance(event, ToolCallUpdated) and event.call.status in ("completed", "failed"):
            call = event.call
            lines.append({call.kind: call.raw_input or call.title, "status": call.status})
    return lines


async def context_is_right() -> None:
    async with aiohttp.ClientSession() as http:
        async with http.post(f"{URL}/api/generate", json={"model": MODEL}) as reply:
            reply.raise_for_status()
        async with http.get(f"{URL}/api/ps") as reply:
            loaded = (await reply.json())["models"]
    size = next(one["context_length"] for one in loaded if one["name"] == MODEL)
    if size != CONTEXT:
        raise SystemExit(f"the server gives {size} tokens of context, and not {CONTEXT}")


async def do_project(project: str, settings: dict[str, str], minutes: float) -> None:
    texts, entry, packages = steps_of(project)
    folder = RAW / project
    if folder.exists():  # It was cut off. The agent's session is gone, so it starts again.
        folder.rename(folder.with_name(f"{project}-cut-off-{int(time.time())}"))
    folder.mkdir(parents=True)
    gate, edits = Gate(), EditsWithinRoot(WORKSPACE)

    def decide(call: ToolCall) -> PermissionOutcome:
        # Safe only because the container has no network and holds nothing but this project.
        return "allow" if call.kind == "execute" else edits(call)

    with tempfile.TemporaryDirectory(prefix="facilitator-alone-") as temp:
        work = Path(temp)
        base = Sandbox(work, image=AGENT_IMAGE, settings={"SCB_PROBLEM": project, **settings})
        async with gate as url:
            await gate.give_way()
            await context_is_right()
            upstream = replace(ANTHROPIC, base_url=url)
            number = 0
            while number < len(texts):
                async with sandboxed_claude(
                    work, upstream, SecretStr("ollama"), MODEL, base=base
                ) as (agent, _):
                    session, fresh, killed = await agent.new_session(), True, False
                    while number < len(texts) and not killed:
                        text = texts[number] + FIRST.format(
                            root=WORKSPACE, entry=entry, packages=packages
                        )
                        if number:
                            text = LATER.format(root=WORKSPACE) + text
                        began, held = time.monotonic(), gate.held()
                        asked, broke = gate.requests, len(gate.failures)

                        def own(began: float = began, held: float = held) -> float:
                            return time.monotonic() - began - (gate.held() - held)

                        def over(own: Any = own) -> bool:
                            return bool(own() >= minutes * 60)

                        # The time limit is in `over`, because waiting for the card is not counted.
                        limits = TurnLimits(wall=7 * 86400, idle=7 * 86400)
                        turn = await run_turn(agent, session, text, decide, limits, over)
                        killed, number = turn.killed, number + 1
                        said = "".join(e.text for e in turn.events if isinstance(e, MessageChunk))
                        claims = re.findall(r"COMPLETE:\W*(yes|no)\b", said, re.I)
                        row: Row = {
                            "project": project, "step": number, "own seconds": round(own()),
                            "waited": round(gate.held() - held), "new session": fresh,
                            "ended": turn.ended.reason, "detail": turn.ended.detail[:500],
                            "stopped by": "time" if turn.stopped_by == "change_limit"
                            else turn.stopped_by,
                            "claimed": claims[-1].lower() if claims else "none",
                            "requests": gate.requests - asked, "failures": gate.failures[broke:],
                            "tools": dict(Counter(
                                e.call.kind for e in turn.events if isinstance(e, ToolCallStarted)
                            )),
                        }  # fmt: skip
                        shutil.copytree(work, folder / f"step-{number}", symlinks=True)
                        full = row | {"transcript": transcript(turn.events)}
                        (folder / f"step-{number}.json").write_text(json.dumps(full, indent=1))
                        print(json.dumps(row), flush=True)
                        fresh = False
                        if not row["requests"] or any(" 5" in f[:40] for f in row["failures"]):
                            raise SystemExit("a fault of ours: the model was not reached properly")
                        if turn.ended.reason == "error":
                            break  # The session is lost. The next step gets a new one.
    (folder / "finished").touch()


# The hidden tests


def config_of(project: str) -> Row:
    """Read in the benchmark's container, because we have nothing that reads YAML here."""
    code = "import json, sys, yaml; print(json.dumps(yaml.safe_load(sys.stdin)))"
    done = subprocess.run(
        ["docker", "run", "--rm", "-i", "--network=none", TEST_IMAGE,
         "/opt/venvs/file_backup/bin/python", "-c", code],
        input=(SOURCES / project / "config.yaml").read_text(),
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    found: Row = json.loads(done.stdout)
    return found


def grade_one(project: str, number: int, source: Path) -> Row:
    """Run the hidden tests on a copy, in a container without a network."""
    problem, name = SOURCES / project, f"checkpoint_{number}"
    config = config_of(project)
    step = config["checkpoints"][name]
    prior = step.get("include_prior_tests", True)
    keep = {f"test_checkpoint_{n}.py" for n in range(1 if prior else number, number + 1)}
    with tempfile.TemporaryDirectory(prefix="facilitator-grade-") as temp:
        work = Path(temp, "work")
        shutil.copytree(source, work, symlinks=True)
        tests = work / ".evaluation_tests"
        shutil.rmtree(tests, ignore_errors=True)
        tests.mkdir()
        for item in (problem / "tests").iterdir():
            if item.is_dir():
                if item.name != "__pycache__":
                    shutil.copytree(item, tests / item.name)
            elif not re.fullmatch(r"test_.*\.py", item.name) or item.name in keep:
                shutil.copy2(item, tests / item.name)
        env = {"SCB_PROBLEM": project}
        for asset, where in (config.get("static_assets") or {}).items():
            target = tests / "assets" / asset
            target.parent.mkdir(exist_ok=True)
            origin = problem / where["path"]
            shutil.copytree(origin, target) if origin.is_dir() else shutil.copy2(origin, target)
            env["SCBENCH_ASSETS_DIR"] = ".evaluation_tests/assets"
            env[f"SCBENCH_ASSET_{asset.upper()}"] = f".evaluation_tests/assets/{asset}"
        (work / "pytest.ini").write_text(
            "[pytest]\nmarkers =\n    error: e\n    functionality: f\n    regression: r\n"
        )
        report = work / ".scbench" / "report.json"
        report.parent.mkdir(exist_ok=True)
        box = f"facilitator-grade-{os.getpid()}-{project.replace('_', '-')}-{number}"
        command = [
            "docker", "run", "--rm", "--name", box, "--network=none", "--cap-drop=ALL",
            "--security-opt", "no-new-privileges", "--memory=2g", "--cpus=1", "--pids-limit=256",
            "--cpu-shares=128", "--user", f"{os.getuid()}:{os.getgid()}",
            "-v", f"{work}:/workspace",
            "-w", "/workspace", *(a for k, v in env.items() for a in ("-e", f"{k}={v}")),
            TEST_IMAGE,
            "timeout", "-s", "INT", "-k", "15", str(TEST_SECONDS), "/opt/testenv/bin/pytest",
            f"--timeout={int(step.get('timeout') or config['timeout'])}",
            f"--entrypoint=uv run {config['entry_file']}.py", f"--checkpoint={name}",
            "--confcutdir=.evaluation_tests", "--json-report",
            "--json-report-file=.scbench/report.json", "--json-report-omit=streams",
            "--json-report-omit=log", "-q", ".evaluation_tests",
        ]  # fmt: skip
        began = time.monotonic()
        try:
            done = subprocess.run(
                command, capture_output=True, text=True, errors="replace", timeout=TEST_SECONDS + 60
            )
            output = done.stdout[-1500:] + done.stderr[-500:]
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", box], capture_output=True)
            output = "timed out"
        found = json.loads(report.read_text())["tests"] if report.exists() else []
        passed = [test["nodeid"] for test in found if test["outcome"] == "passed"]
    return {
        "passed": sorted(passed), "ran": len(found), "seconds": round(time.monotonic() - began),
        "output": "" if found else output,
    }  # fmt: skip


def grade() -> None:
    def quiet() -> None:
        while os.getloadavg()[0] > MOST_LOAD * (os.cpu_count() or 1):
            time.sleep(15)

    for project in PROJECTS:
        if not (RAW / project / "finished").exists():
            print(project, "is not finished")
            continue
        for number in range(1, len(steps_of(project)[0]) + 1):
            for kind, source in (
                ("reference", SOURCES / project / "solutions" / f"checkpoint_{number}"),
                ("agent", RAW / project / f"step-{number}"),
            ):
                saved = RAW / project / f"{kind}-{number}.json"
                if not saved.exists():
                    quiet()
                    row = grade_one(project, number, source)
                    saved.write_text(json.dumps(row, indent=1))
                    print(project, number, kind, len(row["passed"]), row["seconds"], flush=True)


def report() -> None:
    lines, ends = ["| Project | Step | Tests that pass | Share | Earlier ones that broke | Said it "
                    "was complete | Minutes | Stopped by |", "|---" * 8 + "|"], []  # fmt: skip
    results = []
    for project in PROJECTS:
        before: set[str] = set()
        for number in range(1, len(steps_of(project)[0]) + 1):
            folder = RAW / project
            mine, real, did = (
                json.loads((folder / f"{kind}-{number}.json").read_text())
                for kind in ("agent", "reference", "step")
            )
            # Out of all tests that a right answer passes, also those that could not even start.
            right = set(real["passed"])
            passed = right & set(mine["passed"])
            share = len(passed) / len(right)
            broke = len(before & right - passed)
            lines.append(
                f"| {project} | {number} | {len(passed)} of {len(right)} | {share:.0%} | {broke} | "
                f"{did['claimed']} | {did['own seconds'] / 60:.0f} | {did['stopped by']} |"
            )
            row = {key: value for key, value in did.items() if key != "transcript"}
            results.append(row | {"passed": len(passed), "of": len(right), "broke": broke})
            before = passed
        ends.append(share)
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    print("\n".join(lines))
    average = sum(ends) / len(ends)
    weak = average < 0.2 or sum(share < 0.1 for share in ends) >= 2
    verdict = "TOO WEAK" if weak else "TOO STRONG" if average > 0.85 else "FITS"
    edge = " (on the edge)" if min(abs(average - 0.2), abs(average - 0.85)) <= 0.05 else ""
    print(f"\nAverage at the end: {average:.1%}. {verdict}{edge}")


async def run(projects: Iterable[str], minutes: float) -> None:
    settings = json.loads((HERE / "agent-settings.json").read_text())
    for project in projects:
        if project == "smoke" or not (RAW / project / "finished").exists():
            await do_project(project, settings, minutes)


if __name__ == "__main__":
    os.nice(15)
    stage = sys.argv[1] if len(sys.argv) == 2 else ""
    if stage == "run":
        asyncio.run(run(PROJECTS, MINUTES))
    elif stage == "smoke":
        asyncio.run(run(["smoke"], 6))
    elif stage == "grade":
        grade()
    elif stage == "report":
        report()
    else:
        raise SystemExit(__doc__)
