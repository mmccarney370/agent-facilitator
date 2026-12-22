"""Runs in the container: one test file of the project, in a process of its own.

What it needs from Python is loaded before the project's folder can be searched, so a file of the
project with the same name does not take its place. It says what each test did, by name.
"""

import importlib
import json
import os
import sys
import traceback
import types
import unittest
import unittest.case
import unittest.mock
from typing import Any

Tests = dict[str, list[str]]


def _last(error: Any) -> str:
    return "".join(traceback.format_exception_only(error[0], error[1])).strip()[:300]


class _Seen(unittest.TestResult):
    def __init__(self, file: str) -> None:
        super().__init__()
        self.file, self.tests = file, Tests()

    def _say(self, test: Any, outcome: str, why: str = "") -> None:
        name = getattr(test, "_testMethodName", None)
        where = f"{type(test).__qualname__}.{name}" if name else str(test)
        key = f"{self.file}::{where}"
        if self.tests.get(key, ["passed"])[0] == "passed":  # The worst that was said counts.
            self.tests[key] = [outcome, why]

    def addSuccess(self, test: Any) -> None:
        self._say(test, "passed")

    def addFailure(self, test: Any, err: Any) -> None:
        self._say(test, "failed", _last(err))

    def addError(self, test: Any, err: Any) -> None:
        self._say(test, "failed", _last(err))

    def addSkip(self, test: Any, reason: str) -> None:
        self._say(test, "skipped", reason[:300])

    def addExpectedFailure(self, test: Any, err: Any) -> None:
        self._say(test, "skipped", "it is expected to fail")

    def addUnexpectedSuccess(self, test: Any) -> None:
        self._say(test, "failed", "it was expected to fail")

    def addSubTest(self, test: Any, subtest: Any, err: Any) -> None:
        if err is not None:
            self._say(test, "failed", _last(err))


def _unittest(job: Any, root: str) -> tuple[Tests, str]:
    top = os.path.abspath(job["top"])
    if top not in sys.path:
        sys.path.insert(0, top)
    path = os.path.relpath(job["file"], top)
    module = importlib.import_module(path.removesuffix(".py").replace(os.sep, "."))
    if os.path.realpath(module.__file__ or "") != os.path.realpath(job["file"]):
        return {}, f"{module.__file__} was loaded in its place"
    seen = _Seen(job["file"])
    unittest.TestLoader().loadTestsFromModule(module).run(seen)
    return seen.tests, ""


def _pytest(job: Any, root: str) -> tuple[Tests, str]:
    import pytest

    tests: Tests = {}
    errors: list[str] = []

    class Seen:
        def pytest_runtest_logreport(self, report: Any) -> None:
            head, bracket, more = report.nodeid.partition("[")
            key = f"{job['file']}::{'.'.join(head.split('::')[1:])}{bracket}{more}"
            outcome, why = report.outcome, ""
            if hasattr(report, "wasxfail"):
                outcome, why = "skipped", "it is expected to fail"
            elif outcome == "failed":
                crash = getattr(report.longrepr, "reprcrash", None)
                why = str(crash.message if crash else report.longrepr)[:300]
            elif outcome == "skipped":
                told = report.longrepr
                why = str(told[2] if isinstance(told, tuple) else told)[:300]
            if outcome != "passed" or report.when == "call":
                if tests.get(key, ["passed"])[0] == "passed":
                    tests[key] = [outcome, why]

        def pytest_collectreport(self, report: Any) -> None:
            if report.failed:
                errors.append(str(report.longrepr)[-300:])

    options = [*job["args"], "-p", "no:cacheprovider", job["file"]]
    pytest.main(options, plugins=[Seen()])
    return tests, "; ".join(errors)


def _script(job: Any, root: str) -> tuple[Tests, str]:
    """A plain script is one test, and it has passed if it got to its last line."""
    file = job["file"]
    sys.path.insert(0, os.path.dirname(os.path.abspath(file)))
    sys.argv = [file, *job["args"]]
    main = types.ModuleType("__main__")
    main.__file__ = file
    with open(file, encoding="utf-8") as text:
        code = compile(text.read(), file, "exec")
    sys.modules["__main__"] = main
    try:
        exec(code, main.__dict__)  # noqa: S102 - the project's own test, in its container
    except SystemExit as error:
        return {file: ["failed", f"it left before its last line, with {error.code!r}"]}, ""
    return {file: ["passed", ""]}, ""


def _main() -> None:
    job = json.load(sys.stdin)
    if job["kind"] == "pytest":
        import pytest  # noqa: F401 - before the project's folder is searched
    root = os.getcwd()
    if job["here"]:
        sys.path.insert(0, root)
    tests, error = Tests(), ""
    try:
        kinds = {"unittest": _unittest, "pytest": _pytest, "script": _script}
        tests, error = kinds[job["kind"]](job, root)
    except BaseException as problem:
        error = f"{type(problem).__name__}: {problem}"[:300]
        if job["kind"] == "script":
            tests = {job["file"]: ["failed", error]}
    told = json.dumps({"tests": tests, "error": error})
    with open(job["report"], "w", encoding="utf-8") as report:
        report.write(told)
    os._exit(0)  # Nothing that the project left behind runs after this.


if __name__ == "__main__":  # "facilitator setup" loads each module of this folder.
    _main()
