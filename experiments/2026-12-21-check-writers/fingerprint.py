"""Prints a fingerprint of saved checks: what was asked, the code and the second look.

It leaves out how the checks did on the work, which changes when they are run on new work.
"""

import hashlib
import json
import sys
from pathlib import Path

rows = json.loads(Path(sys.argv[1]).read_text())
parts = [[row[key] for key in ("seed", "task", "checks", "rejected", "before")] for row in rows]
print(len(rows), "sets", hashlib.sha256(json.dumps(parts).encode()).hexdigest())
