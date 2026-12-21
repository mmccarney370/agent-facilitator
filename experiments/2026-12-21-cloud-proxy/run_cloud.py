"""One allowed and one refused edit by Codex on a real OpenAI key. See the README."""

from __future__ import annotations

import argparse
import asyncio
import json
import stat
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from facilitator.agents.base import MessageChunk, PermissionOutcome, ToolCall
from facilitator.agents.sandboxed import sandboxed_codex
from facilitator.agents.turn import TurnLimits, run_turn
from facilitator.workspace.credential_proxy import OPENAI
from facilitator.workspace.sandbox import docker_env

KEY_FILE = Path("~/.config/agent-facilitator/openai.key").expanduser()
TASK = "Create a file named hello.txt containing the word hello. Then stop."


def read_key() -> SecretStr:
    if not KEY_FILE.is_file():
        raise SystemExit(f"Put an OpenAI API key in {KEY_FILE}")
    if stat.S_IMODE(KEY_FILE.stat().st_mode) & 0o077:
        raise SystemExit(f"Other users can read {KEY_FILE}. Run: chmod 600 {KEY_FILE}")
    return SecretStr(KEY_FILE.read_text().strip())


def container_view() -> str:
    """The container's settings, and the environment and files that the agent can read."""
    docker = ["docker", "ps", "--quiet", "--filter", "name=facilitator-"]
    names = subprocess.run(docker, capture_output=True, text=True, env=docker_env()).stdout.split()
    look = "cat /proc/[0-9]*/environ; find /workspace /home/agent /tmp -type f -exec cat {} +"
    seen = ""
    for name in names:
        for command in (["inspect", name], ["exec", name, "sh", "-c", look]):
            result = subprocess.run(["docker", *command], capture_output=True, env=docker_env())
            seen += result.stdout.decode(errors="replace")
    return seen


async def run_case(answer: PermissionOutcome, key: SecretStr, model: str) -> dict[str, Any]:
    def decide(call: ToolCall) -> PermissionOutcome:
        return answer

    with tempfile.TemporaryDirectory(prefix="facilitator-work-") as temp:
        workspace = Path(temp)
        async with sandboxed_codex(workspace, OPENAI, key, model) as (agent, proxy):
            session = await agent.new_session()
            turn = await run_turn(agent, session, TASK, decide, TurnLimits(wall=120, idle=90))
            view = await asyncio.to_thread(container_view)
            placeholder_seen = proxy.placeholder in view
        said = "".join(event.text for event in turn.events if isinstance(event, MessageChunk))
        output = said + str(turn.events)
        return {
            "answer": answer,
            "file_written": (workspace / "hello.txt").is_file(),
            "ended": turn.ended.reason,
            "detail": turn.ended.detail[:300],
            "permissions": [f"{call.kind}: {given}" for call, given in turn.permissions],
            "proxied": dict(Counter(f"{r.method} {r.path} {r.status}" for r in proxy.records)),
            # The first line proves that the search looked in the right place.
            "placeholder_found_inside": placeholder_seen,
            "real_key_found_inside": key.get_secret_value() in view,
            "real_key_in_output": key.get_secret_value() in output,
        }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gpt-6-luna")
    args = parser.parse_args()
    key = read_key()
    answers: tuple[PermissionOutcome, ...] = ("allow", "deny")
    results = [await run_case(answer, key, args.model) for answer in answers]
    text = json.dumps({"model": args.model, "results": results}, indent=2)
    assert key.get_secret_value() not in text
    Path(__file__).with_name("results.json").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    asyncio.run(main())
