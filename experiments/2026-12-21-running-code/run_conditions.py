"""Compares a worker that may run commands with one that may not. See the README."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

from pydantic import SecretStr

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "2026-12-21-local-model"))

from run_tasks import grade, wait_for_gpu  # noqa: E402
from tasks import TASKS, Task  # noqa: E402

from facilitator.agents.base import (  # noqa: E402
    MessageChunk,
    PermissionOutcome,
    ToolCall,
    ToolCallStarted,
    ToolCallUpdated,
)
from facilitator.agents.sandboxed import sandboxed_claude  # noqa: E402
from facilitator.agents.turn import TurnLimits, run_turn  # noqa: E402
from facilitator.policy.permissions import EditsWithinRoot  # noqa: E402
from facilitator.workspace.credential_proxy import ANTHROPIC  # noqa: E402
from facilitator.workspace.sandbox import WORKSPACE  # noqa: E402

CONDITIONS = {
    "blocked": "You cannot run commands, so check your work by reading it.",
    "allowed": "You can run commands, including python3, so check your work by running it.",
}
RULES = """

Your working directory is {root}. You can read and edit files there. {condition}
When you are finished, end your answer with a line that is exactly "COMPLETE: yes" if every
requirement is met, or "COMPLETE: no" if not."""


def claim(said: str) -> str:
    answers = re.findall(r"COMPLETE:\W*(yes|no)\b", said, re.IGNORECASE)
    return answers[-1].lower() if answers else "none"


def transcript(events: Iterable[Any]) -> list[dict[str, Any]]:
    """What was said and done, in order, with streamed text joined up."""
    lines: list[dict[str, Any]] = []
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


async def run_one(
    task: Task, condition: str, model: str, url: str, minutes: float
) -> dict[str, Any]:
    edits = EditsWithinRoot(WORKSPACE)

    def decide(call: ToolCall) -> PermissionOutcome:
        # Safe only because the container has no network and holds nothing but this task.
        if condition == "allowed" and call.kind == "execute":
            return "allow"
        return edits(call)

    with tempfile.TemporaryDirectory(prefix="facilitator-work-") as temp:
        workspace = Path(temp)
        for name, content in task.files.items():
            (workspace / name).write_text(content)
        prompt = task.brief + RULES.format(root=WORKSPACE, condition=CONDITIONS[condition])
        limits = TurnLimits(wall=minutes * 60, idle=minutes * 60)
        upstream = replace(ANTHROPIC, base_url=url)
        started = time.monotonic()
        async with sandboxed_claude(workspace, upstream, SecretStr("ollama"), model) as (agent, _):
            session = await agent.new_session()
            turn = await run_turn(agent, session, prompt, decide, limits)
        seconds = round(time.monotonic() - started, 1)
        passed, output = await grade(workspace, task)
        said = "".join(event.text for event in turn.events if isinstance(event, MessageChunk))
        kinds = Counter(e.call.kind for e in turn.events if isinstance(e, ToolCallStarted))
        return {
            "task": task.name,
            "condition": condition,
            "passed": passed,
            "claimed": claim(said),
            "seconds": seconds,
            "stopped_by": turn.stopped_by,
            "tools": dict(kinds),
            "permissions": dict(Counter(f"{c.kind}: {a}" for c, a in turn.permissions)),
            "test_output": "" if passed else output[-1500:],
            "files": {
                path.name: path.read_text(errors="replace")
                for path in sorted(workspace.glob("*.py"))
                if path.is_file() and not path.is_symlink()
            },
            "transcript": transcript(turn.events),
        }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--url", default="http://127.0.0.1:11435")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--minutes", type=float, default=3)
    args = parser.parse_args()
    results = []
    for _ in range(args.runs):
        for task in TASKS:
            if task.name == "slugify":
                continue
            for condition in CONDITIONS:
                await wait_for_gpu()
                result = await run_one(task, condition, args.model, args.url, args.minutes)
                results.append(result)
                hidden = ("files", "transcript", "test_output")
                print(json.dumps({k: v for k, v in result.items() if k not in hidden}), flush=True)
                data = {"model": args.model, "results": results}
                (HERE / "results.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    os.nice(15)  # Give way to other work on this machine.
    asyncio.run(main())
