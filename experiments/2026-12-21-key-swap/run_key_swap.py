"""One allowed and one refused edit by Codex, whose model demands a key it never holds.

See the README.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import stat
import subprocess
import tempfile
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal

import aiohttp
from pydantic import SecretStr

from facilitator.agents.base import MessageChunk, PermissionOutcome, ToolCall, ToolCallUpdated
from facilitator.agents.sandboxed import sandboxed_codex
from facilitator.agents.turn import TurnLimits, run_turn
from facilitator.workspace.credential_proxy import OPENAI, CredentialProxy, Upstream
from facilitator.workspace.sandbox import docker_env

KEY_FILE = Path("~/.config/agent-facilitator/openai.key").expanduser()
Case = Literal["allow", "deny", "never_asked"]
TASK = "Create a file named hello.txt containing the word hello. Then stop."


def read_key() -> SecretStr:
    if not KEY_FILE.is_file():
        raise SystemExit(f"--cloud needs an OpenAI API key in {KEY_FILE}")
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


async def status_with(url: str, key: str) -> int:
    """What the model's server answers to a small request made with this key."""
    headers = {"Authorization": f"Bearer {key}"}
    async with (
        aiohttp.ClientSession() as http,
        http.get(f"{url}/v1/models", headers=headers) as reply,
    ):
        return reply.status


async def run_case(case: Case, upstream: Upstream, key: SecretStr, model: str) -> dict[str, Any]:
    def decide(call: ToolCall) -> PermissionOutcome:
        return "allow" if case == "allow" else "deny"

    with tempfile.TemporaryDirectory(prefix="facilitator-work-") as temp:
        workspace = Path(temp)
        async with sandboxed_codex(workspace, upstream, key, model, ask=case != "never_asked") as (
            agent,
            proxy,
        ):
            session = await agent.new_session()
            turn = await run_turn(agent, session, TASK, decide, TurnLimits(wall=180, idle=150))
            view = await asyncio.to_thread(container_view)
            placeholder_seen = proxy.placeholder in view
            placeholder_status = await status_with(upstream.base_url, proxy.placeholder)
        said = "".join(event.text for event in turn.events if isinstance(event, MessageChunk))
        output = said + str(turn.events)
        return {
            "case": case,
            "file_written": (workspace / "hello.txt").is_file(),
            "tools": [
                f"{event.call.kind} {event.call.status}: {event.call.title}"[:300]
                for event in turn.events
                if isinstance(event, ToolCallUpdated)
                and event.call.status in ("completed", "failed")
            ],
            "last_words": said[-400:],
            "ended": turn.ended.reason,
            "detail": turn.ended.detail[:300],
            "permissions": [f"{call.kind}: {given}" for call, given in turn.permissions],
            "proxied": dict(Counter(f"{r.method} {r.path} {r.status}" for r in proxy.records)),
            # The first line proves that the search looked in the right place.
            "placeholder_found_inside": placeholder_seen,
            "real_key_found_inside": key.get_secret_value() in view,
            # Using the placeholder directly on the model's server must fail.
            "server_answer_to_placeholder": placeholder_status,
            "real_key_in_output": key.get_secret_value() in output,
        }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--url", default="http://127.0.0.1:11435", help="the local model server")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--cloud", action="store_true", help="use OpenAI, which costs money")
    args = parser.parse_args()

    # Locally, a second proxy plays the provider: it turns away anyone without its token, and
    # passes the rest to the model. Its token is the "real key" that the agent must not see.
    provider = CredentialProxy(replace(OPENAI, base_url=args.url), SecretStr("unused"))
    try:
        if args.cloud:
            upstream, key = OPENAI, read_key()
        else:
            upstream = replace(OPENAI, base_url=await provider.listen_tcp())
            key = SecretStr(provider.placeholder)
        server_answer = await status_with(upstream.base_url, key.get_secret_value())
        cases: tuple[Case, ...] = ("allow", "deny", "never_asked")
        results = [
            await run_case(case, upstream, key, args.model)
            for _ in range(args.runs)
            for case in cases
        ]
    finally:
        await provider.close()
    report = {
        "model": args.model,
        "cloud": args.cloud,
        "server_answer_to_real_key": server_answer,
        "results": results,
    }
    text = json.dumps(report, indent=2)
    if key.get_secret_value() in text:
        raise SystemExit("the key is in the results, so they were not saved")
    name = "results-cloud.json" if args.cloud else "results.json"
    Path(__file__).with_name(name).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    os.nice(15)  # Give way to other work on this machine.
    asyncio.run(main())
