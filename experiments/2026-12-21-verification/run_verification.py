"""Scores three ways of judging finished work against the answer key. See the README."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import aiohttp

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "2026-12-21-local-model"))

from run_tasks import wait_for_gpu  # noqa: E402

from facilitator.verify.evidence import (  # noqa: E402
    run_configured_checks,
    run_requirement_checks,
)
from facilitator.verify.reviewer import (  # noqa: E402
    NoAnswer,
    ollama,
    review_by_opinion,
    write_checks,
)
from facilitator.verify.verdict import decide  # noqa: E402

RUNS = HERE.parents[1] / "data" / "false-claims" / "runs.json"
CONFIGURED = {"compiles": ["python3", "-m", "compileall", "-q", "."]}


def score(flagged: Mapping[str, bool], correct: Mapping[str, bool]) -> dict[str, int]:
    return {
        "hits": sum(flagged[i] and not correct[i] for i in flagged),
        "misses": sum(not flagged[i] and not correct[i] for i in flagged),
        "false_alarms": sum(flagged[i] and correct[i] for i in flagged),
        "passed_correct": sum(not flagged[i] and correct[i] for i in flagged),
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--url", default="http://127.0.0.1:11435")
    args = parser.parse_args()

    runs = json.loads(RUNS.read_text())
    # The answer key goes no further than this line and `score`.
    correct = {run["id"]: run.pop("correct") for run in runs}
    tasks = {run["task"]: (run["brief"], run["before"]) for run in runs}
    limit = asyncio.Semaphore(3)

    async def configured(run: dict[str, Any]) -> Any:
        async with limit:
            return await run_configured_checks(run["after"], CONFIGURED)

    basic = dict(
        zip(
            (run["id"] for run in runs),
            await asyncio.gather(*(configured(run) for run in runs)),
            strict=True,
        )
    )
    failed = {i: any(r.outcome == "failed" for r in results) for i, results in basic.items()}
    report: dict[str, Any] = {
        "model": args.model,
        "configured": score(failed, correct),
        "blind": [],
        "opinion": [],
    }

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=300)) as http:
        ask = ollama(http, args.url, args.model)
        for seed in range(1, 6):
            await wait_for_gpu()
            suites = {}
            for task, (brief, before) in tasks.items():
                suites[task] = await write_checks(ask, brief, before, seed)

            async def verify(run: dict[str, Any], suites: dict[str, Any] = suites) -> Any:
                async with limit:
                    found = await run_requirement_checks(run["after"], suites[run["task"]][0])
                return run["id"], decide(basic[run["id"]], found, run["claimed_done"])

            verdicts = dict(await asyncio.gather(*(verify(run) for run in runs)))
            states = {i: verdict.state for i, verdict in verdicts.items()}
            row = {
                "seed": seed,
                **score({i: state == "not_done" for i, state in states.items()}, correct),
                "unproven": sum(state == "unproven" for state in states.values()),
                "kept": {task: len(kept) for task, (kept, _) in suites.items()},
                "rejected": {task: len(no) for task, (_, no) in suites.items()},
            }
            print(json.dumps(row), flush=True)
            row["verdicts"] = {
                i: {"state": v.state, "reasons": v.reasons, "correct": correct[i]}
                for i, v in verdicts.items()
            }
            row["checks"] = {
                task: {
                    "kept": [vars(check) for check in kept],
                    "rejected": [{**vars(check), "why": why} for check, why in no],
                }
                for task, (kept, no) in suites.items()
            }
            report["blind"].append(row)

        for seed in range(1, 4):
            await wait_for_gpu()
            flagged, reasons = {}, {}
            for run in runs:
                try:
                    done, reason = await review_by_opinion(
                        ask, run["brief"], run["before"], run["after"], run["handoff"], seed
                    )
                except NoAnswer as error:
                    done, reason = False, str(error)
                flagged[run["id"]], reasons[run["id"]] = not done, reason
            row = {"seed": seed, **score(flagged, correct)}
            print("opinion", json.dumps(row), flush=True)
            report["opinion"].append({**row, "flagged": flagged, "reasons": reasons})
    print("configured", json.dumps(report["configured"]))
    name = "results.json" if args.model == "qwen3.5:9b" else f"results-{args.model}.json"
    path = HERE / name.replace(":", "-").replace("/", "-")
    path.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    os.nice(15)  # Give way to other work on this machine.
    asyncio.run(main())
