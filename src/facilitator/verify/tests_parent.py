"""Runs in the container, and nothing of the project is ever loaded here.

It starts one process for each test file, waits, and prints what each of them reported, behind a
secret that only this process has. A process that ends without its report has shown nothing.

Each of them also gets a trap: a test with a random name that has to fail. If it does not come
back as failed, with the word that only this process checks for, nothing in the report counts.
"""

import ctypes
import json
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import time

PR_SET_DUMPABLE = 4
LATE = "it took too long"


def beside(name: str, trap: str) -> str:
    """The name of the trap that sits next to this test, in its class if it has one."""
    file, there, test = name.partition("[")[0].partition("::")
    group = test.rpartition(".")[0]
    return f"{file}::{group}.{trap}" if there and group else f"{file}::{trap}"


def trusted(tests: dict, trap: str, mark: str) -> bool:  # type: ignore[type-arg]
    """Whether the trap failed next to every test that is said to have passed."""
    needed = {beside(name, trap) for name, (outcome, _) in tests.items() if outcome == "passed"}
    found = [tests.get(name, ["missing", ""]) for name in needed]
    return all(outcome == "failed" and mark in why for outcome, why in found)


def one(job: dict, files: list, seconds: float) -> dict:  # type: ignore[type-arg]
    trap, mark = f"test_{secrets.token_hex(8)}", f"has to fail {secrets.token_hex(8)}"
    asked = {k: job[k] for k in ("kind", "args", "top", "here", "together", "within")}
    asked |= {"trap": "" if job["together"] else trap, "mark": mark, "files": files}
    # A file and not a pipe: something that the tests leave running cannot hold it open.
    with tempfile.TemporaryFile() as report, tempfile.TemporaryFile() as said:
        child = subprocess.Popen(  # noqa: S603 - our own code, given by the caller
            [sys.executable, "-I", "-c", job["child"]], stdin=subprocess.PIPE, stdout=said,
            stderr=said, pass_fds=[report.fileno()], start_new_session=True,
        )  # fmt: skip
        why = "it ended before its tests were finished"
        try:
            child.communicate(
                json.dumps(asked | {"report": report.fileno()}).encode(), timeout=max(seconds, 0.1)
            )
        except subprocess.TimeoutExpired:
            why = LATE
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
        report.seek(0)
        try:
            found = json.loads(report.read())
            tests, errors = found["tests"], found["errors"]
            if not job["together"] and not trusted(tests, trap, mark):
                why = "its report is not trusted: a test that has to fail did not come back failed"
                return {"tests": {}, "errors": {file: why for file in files}}
            kept = {name: one for name, one in tests.items() if trap not in name}
            return {"tests": kept, "errors": errors}
        except (ValueError, KeyError, TypeError):
            pass
        said.seek(max(0, said.seek(0, os.SEEK_END) - 400))
        tail = said.read().decode(errors="replace").strip()
        return {"tests": {}, "errors": {file: f"{why}. {tail}".strip() for file in files}}


def run(job: dict) -> dict:  # type: ignore[type-arg]
    """All the files once. A name that two files have counts for both, because it has the file."""
    ends = time.monotonic() + job["seconds"]
    found = {"tests": {}, "errors": {}}  # type: ignore[var-annotated]
    for files in [job["files"]] if job["together"] else [[file] for file in job["files"]]:
        for part, more in one(job, files, ends - time.monotonic()).items():
            found[part].update(more)
    return found


def main() -> None:
    # The tests run as the same user. Without this they could read the secret from our memory.
    ctypes.CDLL(None).prctl(PR_SET_DUMPABLE, 0, 0, 0, 0)
    job, runs = json.load(sys.stdin), []
    for _ in range(job["times"]):
        runs.append(run(job))
        if any(why.startswith(LATE) for why in runs[-1]["errors"].values()):
            break  # It would only take too long again.
    print("\n" + job["secret"] + json.dumps(runs))


if __name__ == "__main__":
    main()
