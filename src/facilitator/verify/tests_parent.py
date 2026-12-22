"""Runs in the container, and nothing of the project is ever loaded here.

It starts one process for each test file, waits, and prints what each of them reported, behind a
secret that only this process has. A process that ends without its report has shown nothing.
"""

import ctypes
import json
import os
import signal
import subprocess
import sys
import tempfile
import time

PR_SET_DUMPABLE = 4


def one(job: dict, file: str, seconds: float) -> dict:  # type: ignore[type-arg]
    # A file and not a pipe: something that the tests leave running cannot hold it open.
    with tempfile.TemporaryFile() as report, tempfile.TemporaryFile() as said:
        asked = {k: job[k] for k in ("kind", "args", "top", "here")}
        child = subprocess.Popen(  # noqa: S603 - our own code, given by the caller
            [sys.executable, "-I", "-c", job["child"]], stdin=subprocess.PIPE, stdout=said,
            stderr=said, pass_fds=[report.fileno()], start_new_session=True,
        )  # fmt: skip
        why = "it ended before its tests were finished"
        try:
            child.communicate(
                json.dumps(asked | {"file": file, "report": report.fileno()}).encode(),
                timeout=max(seconds, 0.1),
            )
        except subprocess.TimeoutExpired:
            why = "it took too long"
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
        report.seek(0)
        try:
            found = json.loads(report.read())
            return {"tests": found["tests"], "error": found["error"]}
        except (ValueError, KeyError, TypeError):
            pass
        said.seek(max(0, said.seek(0, os.SEEK_END) - 400))
        tail = said.read().decode(errors="replace").strip()
        return {"tests": {}, "error": f"{why}. {tail}".strip()}


def main() -> None:
    # The tests run as the same user. Without this they could read the secret from our memory.
    ctypes.CDLL(None).prctl(PR_SET_DUMPABLE, 0, 0, 0, 0)
    job = json.load(sys.stdin)
    ends = time.monotonic() + job["seconds"]
    found = {file: one(job, file, ends - time.monotonic()) for file in job["files"]}
    print("\n" + job["secret"] + json.dumps(found))


if __name__ == "__main__":
    main()
