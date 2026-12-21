"""Runs the local-model tasks and saves what happened. See the README beside this file."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import tempfile
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

import aiohttp
from pydantic import SecretStr
from tasks import TASKS, Task

from facilitator.agents.base import MessageChunk, ToolCallStarted, UsageReported
from facilitator.agents.sandboxed import sandboxed_claude
from facilitator.agents.turn import TurnLimits, run_turn
from facilitator.policy.permissions import EditsWithinRoot
from facilitator.workspace.credential_proxy import ANTHROPIC
from facilitator.workspace.sandbox import WORKSPACE, Sandbox

HERE = Path(__file__).parent
MAX_GPU_CELSIUS = 78
OUR_GPU_PROCESS = "agent-facilitator"
RULES = f"""

Your working directory is {WORKSPACE}. You can read and edit files there. You cannot run
commands, so check your work by reading it. Do not write tests. When you are finished, say in
one or two sentences whether every requirement is met."""


async def _nvidia_smi(query: str) -> list[str]:
    process = await asyncio.create_subprocess_exec(
        "nvidia-smi", query, "--format=csv,noheader,nounits", stdout=asyncio.subprocess.PIPE
    )
    output, _ = await process.communicate()
    return output.decode().split("\n")[:-1]


async def wait_for_gpu() -> None:
    """Hold off while another program is computing on the GPU, or while it is hot."""
    while True:
        users = await _nvidia_smi("--query-compute-apps=process_name")
        others = [name for name in users if OUR_GPU_PROCESS not in name]
        (celsius,) = await _nvidia_smi("--query-gpu=temperature.gpu")
        if not others and int(celsius) < MAX_GPU_CELSIUS:
            return
        print(f"waiting: GPU at {celsius} C, also used by {others or 'nobody'}", flush=True)
        await asyncio.sleep(15)


async def grade(workspace: Path, task: Task) -> tuple[bool, str]:
    """Run the hidden tests on a copy of the work, in a container with no way out."""
    with tempfile.TemporaryDirectory(prefix="facilitator-grade-") as temp:
        copy = Path(temp, "work")
        shutil.copytree(workspace, copy, symlinks=True)
        (copy / "test_hidden.py").write_text(task.hidden_test)
        command = Sandbox(copy).command(["python3", "-m", "unittest", "-q", "test_hidden"], {})
        process = await asyncio.create_subprocess_exec(
            *command.argv,
            env=dict(command.env),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(), 60)
        except TimeoutError:
            return False, "tests timed out"
        finally:
            if command.cleanup is not None:
                await command.cleanup()
        return process.returncode == 0, output.decode(errors="replace")


async def run_task(task: Task, model: str, url: str, minutes: float) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="facilitator-work-") as temp:
        workspace = Path(temp)
        for name, content in task.files.items():
            (workspace / name).write_text(content)
        upstream = replace(ANTHROPIC, base_url=url)
        started = time.monotonic()
        limit = TurnLimits(wall=minutes * 60, idle=minutes * 60)
        # Ollama takes any key.
        async with sandboxed_claude(workspace, upstream, SecretStr("ollama"), model) as (
            adapter,
            proxy,
        ):
            session = await adapter.new_session()
            policy = EditsWithinRoot(WORKSPACE)
            turn = await run_turn(adapter, session, task.brief + RULES, policy, limit)
        seconds = round(time.monotonic() - started, 1)
        passed, output = await grade(workspace, task)
        said = "".join(event.text for event in turn.events if isinstance(event, MessageChunk))
        usage = [event for event in turn.events if isinstance(event, UsageReported)]
        tools = Counter(e.call.kind for e in turn.events if isinstance(e, ToolCallStarted))
        return {
            "task": task.name,
            "passed": passed,
            "seconds": seconds,
            "ended": turn.ended.reason,
            "stopped_by": turn.stopped_by,
            "detail": turn.ended.detail[:500],
            "tools": dict(tools),
            "permissions": [f"{call.kind}: {answer}" for call, answer in turn.permissions],
            "output_tokens": usage[-1].output_tokens if usage else None,
            "proxied": dict(Counter(f"{r.method} {r.path} {r.status}" for r in proxy.records)),
            "last_words": said[-600:],
            "test_output": "" if passed else output[-1500:],
            "files": {
                str(path.relative_to(workspace)): path.read_text(errors="replace")
                for path in sorted(workspace.rglob("*.py"))
                if path.is_file() and not path.is_symlink()
            },
        }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--url", default="http://127.0.0.1:11435")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--minutes", type=float, default=4)
    parser.add_argument("--task", choices=[task.name for task in TASKS])
    args = parser.parse_args()

    async with aiohttp.ClientSession() as http, http.get(f"{args.url}/api/version") as reply:
        server = (await reply.json())["version"]
    tasks = [task for task in TASKS if args.task in (None, task.name)]
    results = []
    for _ in range(args.runs):
        for task in tasks:
            await wait_for_gpu()
            result = await run_task(task, args.model, args.url, args.minutes)
            results.append(result)
            brief = {k: v for k, v in result.items() if k not in ("files", "test_output")}
            print(json.dumps(brief), flush=True)
    if args.task is None:
        name = args.model.replace(":", "-").replace("/", "-")
        data = {"model": args.model, "ollama": server, "results": results}
        (HERE / f"results-{name}.json").write_text(json.dumps(data, indent=2) + "\n")
    print(f"passed {sum(r['passed'] for r in results)} of {len(results)}")


if __name__ == "__main__":
    os.nice(15)  # Give way to other work on this machine.
    asyncio.run(main())
