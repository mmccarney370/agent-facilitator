"""Runs in the container: one test file of the project, in a process of its own.

Only to compare, it also runs all of them in one process, as the project's own command does.

What it needs from Python is loaded before the project's folder can be searched, so a file of the
project with the same name does not take its place. It says what each test did, by name.
"""

import importlib
import json
import os
import re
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


# How each kind of assertion fails, with a word of ours in what it says.
_FAILING: dict[str, Any] = {
    "assertEqual": lambda t, m: t.assertEqual(m, m + "x", m),
    "assertTrue": lambda t, m: t.assertTrue(False, m),
    "assertFalse": lambda t, m: t.assertFalse(True, m),
    "assertNotEqual": lambda t, m: t.assertNotEqual(m, m, m),
    "assertIs": lambda t, m: t.assertIs(m, None, m),
    "assertIsNot": lambda t, m: t.assertIsNot(None, None, m),
    "assertIsNone": lambda t, m: t.assertIsNone(m, m),
    "assertIsNotNone": lambda t, m: t.assertIsNotNone(None, m),
    "assertIn": lambda t, m: t.assertIn(m, (), m),
    "assertNotIn": lambda t, m: t.assertNotIn(m, (m,), m),
    "assertIsInstance": lambda t, m: t.assertIsInstance(m, int, m),
    "assertNotIsInstance": lambda t, m: t.assertNotIsInstance(m, str, m),
    "assertAlmostEqual": lambda t, m: t.assertAlmostEqual(0, 1, msg=m),
    "assertNotAlmostEqual": lambda t, m: t.assertNotAlmostEqual(1, 1, msg=m),
    "assertGreater": lambda t, m: t.assertGreater(0, 1, m),
    "assertGreaterEqual": lambda t, m: t.assertGreaterEqual(0, 1, m),
    "assertLess": lambda t, m: t.assertLess(1, 0, m),
    "assertLessEqual": lambda t, m: t.assertLessEqual(1, 0, m),
    "assertRegex": lambda t, m: t.assertRegex(m, "^$", m),
    "assertNotRegex": lambda t, m: t.assertNotRegex(m, m, m),
    "assertCountEqual": lambda t, m: t.assertCountEqual([m], [], m),
    "assertListEqual": lambda t, m: t.assertListEqual([m], [], m),
    "assertTupleEqual": lambda t, m: t.assertTupleEqual((m,), (), m),
    "assertSetEqual": lambda t, m: t.assertSetEqual({m}, set(), m),
    "assertDictEqual": lambda t, m: t.assertDictEqual({m: 1}, {}, m),
    "assertSequenceEqual": lambda t, m: t.assertSequenceEqual([m], [], m),
    "assertMultiLineEqual": lambda t, m: t.assertMultiLineEqual(m, m + "x", m),
    "fail": lambda t, m: t.fail(m),
}


def _none_raised(raises: Any, mark: str) -> None:
    with raises(type(mark, (Exception,), {})):
        pass


def _trap(file: str, mark: str, pytest: Any = None, *, inside: bool = False) -> Any:
    """A test that has to fail, and does so only if each way that the file has to say so works."""
    with open(file, encoding="utf-8", errors="replace") as text:
        used = {*re.findall(r"\b(assert\w+|fail)\s*\(", text.read())}

    def holds(call: Any) -> bool:
        try:
            call()
        except BaseException as problem:  # What pytest raises here is no Exception.
            return mark in str(problem)
        return False

    def look(test: Any = None) -> None:
        ways: list[Any] = []
        if test is not None and hasattr(test, "assertEqual"):
            ways = [
                lambda way=way: way(test, mark)
                for name, way in _FAILING.items()
                if name in used or name in ("assertEqual", "assertTrue")
            ]
            ways.append(lambda: _none_raised(test.assertRaises, mark))
        if pytest is not None:
            ways.append(lambda: _none_raised(pytest.raises, mark))
        if all(holds(way) for way in ways):
            assert not mark, mark  # noqa: S101 - as the project's own tests say it

    def method(self: Any) -> None:
        look(self)

    def function() -> None:  # With an argument, pytest would look for a fixture.
        look()

    return method if inside else function


class _Seen(unittest.TestResult):
    def __init__(self) -> None:
        super().__init__()
        self.tests = Tests()

    def _say(self, test: Any, outcome: str, why: str = "") -> None:
        name = getattr(test, "_testMethodName", None)
        where = f"{type(test).__qualname__}.{name}" if name else str(test)
        key = f"{getattr(test, '_facilitator_file', '')}::{where}"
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


def _each(suite: Any) -> Any:
    for one in suite:
        if isinstance(one, unittest.TestSuite):
            yield from _each(one)
        else:
            yield one


def _run_all(tests: list[Any]) -> Tests:
    seen = _Seen()
    unittest.TestSuite(tests).run(seen)
    return seen.tests


def _with_traps(tests: list[Any], job: Any, file: str) -> list[Any]:
    """After the last test of each class, one that has to fail. Each test is told its file."""
    classes = {type(test): at for at, test in enumerate(tests)} if job["trap"] else {}
    found = list(tests)
    for kind, at in sorted(classes.items(), key=lambda item: -item[1]):
        if kind.__module__ != "unittest.loader":  # That one says that a file did not load.
            setattr(kind, job["trap"], _trap(file, job["mark"], inside=True))
            found.insert(at + 1, kind(job["trap"]))
    for test in found:
        test._facilitator_file = file
    return found


def _unittest(job: Any) -> tuple[Tests, dict[str, str]]:
    top = os.path.abspath(job["top"])
    if top not in sys.path:
        sys.path.insert(0, top)
    tests, errors = list[Any](), dict[str, str]()
    for file in job["files"]:
        try:
            path = os.path.relpath(file, top)
            module = importlib.import_module(path.removesuffix(".py").replace(os.sep, "."))
            if os.path.realpath(module.__file__ or "") != os.path.realpath(file):
                raise ImportError(f"{module.__file__} was loaded in its place")
            found = [*_each(unittest.TestLoader().loadTestsFromModule(module))]
        except (Exception, SystemExit) as problem:
            errors[file] = _last((type(problem), problem))
            continue
        tests += _with_traps(found, job, file)
    return _run_all(tests), errors


def _pytest(job: Any) -> tuple[Tests, dict[str, str]]:
    import pytest

    tests: Tests = {}
    errors: dict[str, str] = {}

    class Seen:
        root = ""

        def file(self, nodeid: str) -> str:
            path = os.path.join(self.root, nodeid.partition("::")[0])
            return os.path.relpath(os.path.realpath(path), os.path.realpath(os.getcwd()))

        def pytest_configure(self, config: Any) -> None:
            self.root = str(config.rootpath)

        @pytest.hookimpl(trylast=True)
        def pytest_collection_modifyitems(self, items: Any) -> None:
            if not job["trap"]:
                return
            last = {item.parent: at for at, item in enumerate(items)}
            for parent, at in sorted(last.items(), key=lambda one: -one[1]):
                kind, holder = type(items[at]), getattr(parent, "obj", None)
                if not isinstance(items[at], pytest.Function):
                    continue
                inside = isinstance(holder, type)
                trap = _trap(job["files"][0], job["mark"], pytest, inside=inside)
                setattr(holder, job["trap"], trap)
                items.insert(at + 1, kind.from_parent(parent, name=job["trap"]))

        def pytest_runtest_logreport(self, report: Any) -> None:
            head, bracket, more = report.nodeid.partition("[")
            key = f"{self.file(head)}::{'.'.join(head.split('::')[1:])}{bracket}{more}"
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
                errors[self.file(report.nodeid)] = str(report.longrepr)[-300:]

    within = job["within"] if job["together"] else job["files"]
    # The last word on when to stop: after the first failure there is more to see.
    options = [*job["args"], "--maxfail=0", "-p", "no:cacheprovider", *within]
    pytest.main(options, plugins=[Seen()])
    return tests, errors


def _script(job: Any) -> tuple[Tests, dict[str, str]]:
    """A plain script is one test, and it has passed if it got to its last line.

    One that ends in unittest.main() would leave there. So that call only notes that it was made,
    and then the tests in the script run one by one, as in any other file.
    """
    (file,) = job["files"]
    sys.path.insert(0, os.path.dirname(os.path.abspath(file)))
    sys.argv = [file, *job["args"]]
    main = types.ModuleType("__main__")
    main.__file__ = file
    with open(file, encoding="utf-8") as text:
        code = compile(text.read(), file, "exec")
    sys.modules["__main__"] = main
    called: list[Any] = []
    unittest.main = lambda *args, **more: called.append(args)  # type: ignore[assignment]
    try:
        exec(code, main.__dict__)  # noqa: S102 - the project's own test, in its container
    except SystemExit as error:
        if not (job["together"] and error.code in (None, 0, False)):
            return {file: ["failed", f"it left before its last line, with {error.code!r}"]}, {}
    except BaseException as problem:
        return {file: ["failed", _last((type(problem), problem))]}, {}
    if called:
        found = [*_each(unittest.TestLoader().loadTestsFromModule(main))]
        return _run_all(_with_traps(found, job, file)), {}
    tests: Tests = {file: ["passed", ""]}
    if job["trap"]:
        try:
            _trap(file, job["mark"])()
            tests[f"{file}::{job['trap']}"] = ["passed", ""]
        except AssertionError as problem:
            tests[f"{file}::{job['trap']}"] = ["failed", str(problem)]
    return tests, {}


def _main() -> None:
    job = json.load(sys.stdin)
    if job["kind"] == "pytest":
        import pytest  # noqa: F401 - before the project's folder is searched
    if job["here"]:
        sys.path.insert(0, os.getcwd())
    tests, errors = Tests(), dict[str, str]()
    try:
        kinds = {"unittest": _unittest, "pytest": _pytest, "script": _script}
        tests, errors = kinds[job["kind"]](job)
    except BaseException as problem:
        errors = dict.fromkeys(job["files"], f"{type(problem).__name__}: {problem}"[:300])
    told = json.dumps({"tests": tests, "errors": errors})
    with open(job["report"], "w", encoding="utf-8") as report:
        report.write(told)
    os._exit(0)  # Nothing that the project left behind runs after this.


if __name__ == "__main__":  # "facilitator setup" loads each module of this folder.
    _main()
