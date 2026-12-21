"""Runs the M0 spike cases and saves what happened. See the README beside this file."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

from facilitator.testing.claude_scenario import REAL_KEY, Case, run_claude

HERE = Path(__file__).parent
ADAPTER = HERE.parents[1] / "sandbox/node_modules/@agentclientprotocol/claude-agent-acp"
CASES: tuple[Case, ...] = ("allow", "deny", "cancel")
RUNS = 3


async def run_case(case: Case, host_argv: list[str] | None) -> dict[str, Any]:
    started = time.monotonic()
    try:
        out = await run_claude(case, host_argv=host_argv)
    except Exception as exc:
        return {"case": case, "error": f"{type(exc).__name__}: {exc}"[:2000]}
    return {
        "case": case,
        "seconds": round(time.monotonic() - started, 1),
        "agent": f"{out.profile.name} {out.profile.version}",
        "ended": out.turn.ended.reason,
        "detail": out.turn.ended.detail[:500],
        "stopped_by": out.turn.stopped_by,
        "killed": out.turn.killed,
        "permissions": [f"{call.kind}: {answer}" for call, answer in out.turn.permissions],
        "events": sorted({event.type for event in out.turn.events}),
        "file_written": out.written is not None,
        "proxied": sorted({f"{r.method} {r.path} {r.status}" for r in out.proxied}),
        "real_key_reached_model": all(r.headers.get("x-api-key") == REAL_KEY for r in out.model_saw)
        and bool(out.model_saw),
        "real_key_given_to_agent": REAL_KEY in out.agent_config,
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["host", "docker"])
    mode = parser.parse_args().mode
    host_argv = None
    if mode == "host":
        node = os.environ.get("FACILITATOR_NODE") or shutil.which("node")
        if node is None:
            parser.error("node was not found; set FACILITATOR_NODE to a Node 22 binary")
        host_argv = [node, str(ADAPTER / "dist/index.js")]
    # The cases share nothing, so run them side by side.
    jobs = [run_case(case, host_argv) for case in CASES for _ in range(RUNS)]
    results = await asyncio.gather(*jobs)
    text = json.dumps(results, indent=2)
    (HERE / f"results-{mode}.json").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    asyncio.run(main())
