#!/bin/sh
# Every check a commit must pass. Fails if any of them fails, so use it as:
#   scripts/check.sh && git commit
# Low priority and few workers, because the machine may be shared.
set -eu
cd "$(dirname "$0")/.."
PATH="$PWD/.venv/bin:$PATH"
ruff format --check .
ruff check .
nice -n 15 mypy &
types=$!
nice -n 15 pytest -q || { wait "$types"; exit 1; }
wait "$types"
