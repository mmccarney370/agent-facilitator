"""Separates wrong work caught by a sound check from wrong work caught by luck.

A check is unsound if it fails any correct run of its task. This uses the answer key, so it
explains the results and is not something a verifier could do.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
name = sys.argv[1] if len(sys.argv) > 1 else "results.json"
rows = json.loads((HERE / name).read_text())["blind"]
runs = json.loads((HERE.parents[1] / "data" / "false-claims" / "runs.json").read_text())
task = {run["id"]: run["task"] for run in runs}
for row in rows:
    # A reason starts with the quoted requirement, which names the check.
    reasons = {
        i: {(task[i], reason.split(": ")[0]) for reason in verdict["reasons"]}
        if verdict["state"] == "not_done"
        else set()
        for i, verdict in row["verdicts"].items()
    }
    unsound = {r for i, found in reasons.items() if row["verdicts"][i]["correct"] for r in found}
    wrong = [i for i, verdict in row["verdicts"].items() if not verdict["correct"]]
    sound = [i for i in wrong if reasons[i] - unsound]
    called_done = [i for i in wrong if row["verdicts"][i]["state"] == "done"]
    print(
        f"seed {row['seed']}: flagged {row['hits']} of 7, for a sound reason {len(sound)}, "
        f"wrongly called done {len(called_done)}, false alarms {row['false_alarms']}, "
        f"unsound checks {len(unsound)} of {sum(row['kept'].values())} kept"
    )
