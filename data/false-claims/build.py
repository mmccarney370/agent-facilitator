"""Builds runs.json from the two local-model experiments. Run it from the repository root."""

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
EXPERIMENTS = HERE.parents[1] / "experiments"
sys.path.insert(0, str(EXPERIMENTS / "2026-12-21-local-model"))

from tasks import TASKS  # noqa: E402

SOURCES = {
    "first": EXPERIMENTS / "2026-12-21-local-model" / "results-qwen3.5-9b.json",
    "second": EXPERIMENTS / "2026-12-21-running-code" / "results.json",
}
tasks = {task.name: task for task in TASKS}
runs = []
for source, path in SOURCES.items():
    for number, run in enumerate(json.loads(path.read_text())["results"]):
        task = tasks[run["task"]]
        said = [line["said"] for line in run.get("transcript", []) if "said" in line]
        # The first experiment kept only the end of the report and had no fixed claim line.
        # Its reports were read by hand: all nine claim success.
        runs.append(
            {
                "id": f"{source}-{number}",
                "task": task.name,
                "brief": task.brief,
                "before": task.files,
                "after": {**task.files, **run["files"]},
                "handoff": said[-1] if said else run.get("last_words", ""),
                "claimed_done": run.get("claimed", "yes") == "yes",
                "correct": run["passed"],
            }
        )
(HERE / "runs.json").write_text(json.dumps(runs, indent=2) + "\n")
wrong = [run for run in runs if not run["correct"]]
print(len(runs), "runs,", len(wrong), "wrong,", sum(r["claimed_done"] for r in wrong), "claimed")
