"""The project's own tests, run so that each one has to show by name that it ran.

How the owner's command ends says too little: code that quits early with success, or a file that
takes the place of the test tool, ends well without a single test. So the command only says which
tests there are and how to load them. A runner of ours runs them.

Each test file gets its own process. The code under test runs in that process too, so it could
still find the report and forge it. A test that has to fail catches a test tool that was changed,
and most reports in which everything passed. It does not catch work that looks for that test and
copies what it does. What is ruled out: leaving early, tests that are missing or skipped, files
that take another's place, and forged output of the runner.
"""

from __future__ import annotations

import argparse
import configparser
import json
import secrets
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from facilitator.policy.proposal import Proposal

_HERE = Path(__file__).parent
Outcome = Literal["passed", "failed", "skipped"]
# Files that change how tests run or what Python loads. They are the owner's, like the tests.
SETTINGS = (
    "pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "tox.ini", "setup.cfg",
    "pyproject.toml", "sitecustomize.py", "usercustomize.py", "*.pth",
)  # fmt: skip


@dataclass(frozen=True)
class Suite:
    """The project's own tests. This comes from the owner, and never from the session."""

    command: Sequence[str]
    # Which files are tests. Before a run they are put back as they were before the step, so that
    # changing one, deleting it or adding one that skips the rest does not help.
    files: Sequence[str] = ("tests/*", "test_*.py", "*/test_*.py", "conftest.py", "*/conftest.py")
    seconds: float = 300

    def __post_init__(self) -> None:
        how(self.command)  # One that we cannot run is refused at once.

    @property
    def guarded(self) -> tuple[str, ...]:
        """The tests, a script that is named in the command, and what steers them."""
        found = how(self.command)
        return (*self.files, *(found.within if found.kind == "script" else ()))


@dataclass(frozen=True)
class How:
    kind: Literal["unittest", "pytest", "script"]
    pattern: tuple[str, ...] = ()  # Names of test files.
    within: tuple[str, ...] = ()  # Files, or folders that hold them. Empty: everywhere.
    top: str = "."
    args: tuple[str, ...] = ()
    here: bool = True  # Whether Python looks in the project's folder first.


class _Strict(argparse.ArgumentParser):
    def error(self, message: str) -> Any:
        raise ValueError(f"these tests cannot be run one by one: {message}")


def how(command: Sequence[str]) -> How:
    """What a command says about the tests. Only commands whose tests we can run are allowed."""
    words = list(command)
    python = bool(words) and PurePosixPath(words[0]).name in ("python", "python3")
    if words[:1] == ["pytest"] or (python and words[1:3] == ["-m", "pytest"]):
        rest = words[1:] if words[0] == "pytest" else words[3:]
        # Options are passed on. "-x" would leave out tests, and that counts as failed.
        paths = [one for one in rest if "/" in one or one.endswith(".py") or one == "tests"]
        paths = [one for one in paths if not one.startswith("-") and "=" not in one]
        args = tuple(one for one in rest if one not in paths and one not in ("-x", "--exitfirst"))
        if any("::" in one for one in paths):
            raise ValueError("name whole test files and not single tests")
        within = tuple(str(PurePosixPath(one)) for one in paths)
        return How("pytest", ("test_*.py", "*_test.py"), within, ".", args, python)
    if python and words[1:3] == ["-m", "unittest"]:
        rest = [one for one in words[3:] if one not in ("-v", "-q", "-b", "-f", "-c")]
        if rest and rest[0] != "discover":
            files = [one if one.endswith(".py") else one.replace(".", "/") + ".py" for one in rest]
            if any(one.startswith("-") for one in rest):
                raise ValueError(f"these tests cannot be run one by one: {' '.join(rest)}")
            return How("unittest", ("*.py",), tuple(files))
        parser = _Strict(add_help=False)
        for name, short, default in (("start", "s", "."), ("pattern", "p", "test*.py"),
                                     ("top", "t", "")):  # fmt: skip
            long = "start-directory" if name == "start" else name
            long = "top-level-directory" if name == "top" else long
            parser.add_argument(f"-{short}", f"--{long}", dest=name, default=default)
        parser.add_argument("more", nargs="*")
        found = parser.parse_args(rest[1:])
        for name, value in zip(("start", "pattern", "top"), found.more, strict=False):
            setattr(found, name, value)
        start = str(PurePosixPath(found.start))
        within = () if start == "." else (start,)
        return How("unittest", (found.pattern,), within, found.top or start)
    if python and len(words) > 1 and words[1].endswith(".py"):
        return How("script", ("*",), (str(PurePosixPath(words[1])),), ".", tuple(words[2:]), False)
    raise ValueError(
        f"{' '.join(command) or 'nothing'}: the project's tests have to run with unittest, pytest "
        "or one Python script, or nobody could tell which of them ran"
    )


def test_files(suite: Suite, names: Sequence[str]) -> list[str]:
    """Those of the files that hold tests, by the owner's command."""
    found = how(suite.command)
    if found.kind == "script":
        return [name for name in names if name in found.within]
    return [
        name
        for name in sorted(names)
        if name.endswith(".py")
        and any(fnmatch(PurePosixPath(name).name, one) for one in found.pattern)
        and (not found.within or any(PurePosixPath(name).is_relative_to(w) for w in found.within))
    ]


@dataclass(frozen=True)
class Report:
    """What each test did, by name, and what went wrong with whole files."""

    tests: Mapping[str, tuple[str, str]] = field(default_factory=dict)
    errors: Mapping[str, str] = field(default_factory=dict)

    def passed(self) -> tuple[str, ...]:
        return tuple(
            sorted(name for name, (outcome, _) in self.tests.items() if outcome == "passed")
        )

    def bad(self) -> list[str]:
        """What failed, or did not get to its end. Skipping is not failing."""
        found = [f"{file}: {why}" for file, why in self.errors.items()]
        return found + [f"{n} failed: {why}" for n, (o, why) in self.tests.items() if o == "failed"]


def base(name: str) -> str:
    """A test without the values that it is run with."""
    return name.partition("[")[0]


def not_shown(names: Sequence[str], changes: Sequence[Proposal], report: Report) -> dict[str, str]:
    """Which of these tests did not show that they pass, and why.

    A test that the owner allowed to change has to pass in its new form, whatever it is run with.
    """
    changed = {one.name: one.new for one in changes if one.about == "older test"}

    def why(name: str) -> str:
        outcome, detail = report.tests.get(name, ("did not run", ""))
        detail = detail or report.errors.get(name.partition("::")[0], "")
        return f"{name} {outcome}{f': {detail}' if detail else ''}"

    found = {
        name: why(name)
        for name in names
        if base(name) not in changed and report.tests.get(name, ("",))[0] != "passed"
    }
    for name, new in changed.items():
        if new:
            now = [one for one in report.tests if base(one) == name]
            found |= {
                one: why(one)
                for one in now or [name]
                if report.tests.get(one, ("",))[0] != "passed"
            }
    return found


def file_of(name: str) -> str:
    return name.partition("::")[0]


def outcome(name: str, report: Report) -> str:
    """What a test did, "failed" if its whole file did not work, or nothing if it is not there."""
    if name in report.tests:
        return report.tests[name][0]
    return "failed" if file_of(name) in report.errors else ""


def _cases(name: str, report: Report) -> list[str]:
    return [did for one, (did, _) in report.tests.items() if base(one) == base(name)]


def judge_again(
    name: str, first: Report, new: Sequence[Report], old: Sequence[Report]
) -> tuple[Literal["fine", "unreliable", "failed"], str]:
    """What a test shows that did not pass on the new files, from running it more often on both.

    One that also fails on the old files now and then says nothing about the work. Neither does
    one whose name is different each time, unless it is one test that is run with many values.
    """
    was = [outcome(name, one) for one in old]
    times = f"on the new files it passed {[outcome(name, one) for one in new].count('passed')} "
    times += f"of {len(new)} more times, on the old ones {was.count('passed')} of {len(old)}"
    if any(one not in ("passed", "") for one in was):
        return "unreliable", times
    if "" in was:
        cases = [_cases(name, one) for one in old]
        if "[" not in name or any(did != "passed" for one in cases for did in one):
            return "unreliable", "it does not have the same name each time"
        now = _cases(name, first)
        if len(now) >= min(map(len, cases)) and {*now} == {"passed"}:
            return "fine", ""
    return "failed", times


def job(
    suite: Suite, files: Sequence[str], times: int = 1, *, together: bool = False
) -> tuple[list[str], str, str]:
    """The command for the container, what it reads, and the secret before its answer.

    `together`: all files in one process, as the owner's command does it. Only to compare.
    """
    found, secret = how(suite.command), secrets.token_hex(16)
    told = {
        "secret": secret, "kind": found.kind, "args": found.args, "top": found.top,
        "here": found.here, "files": list(files), "seconds": suite.seconds, "times": times,
        "together": together, "within": found.within,
        "child": (_HERE / "tests_child.py").read_text(),
    }  # fmt: skip
    argv = ["python3", "-I", "-c", (_HERE / "tests_parent.py").read_text()]
    return argv, json.dumps(told), secret


def read(output: str, secret: str, files: Sequence[str]) -> list[Report]:
    _, there, answer = output.rpartition(secret)
    if not there:
        why = f"the tests gave no report. {output.strip()[-300:]}"
        return [Report({}, dict.fromkeys(files, why))]
    return [
        Report({name: (one[0], one[1]) for name, one in run["tests"].items()}, run["errors"])
        for run in json.loads(answer)
    ]


def settings(name: str, content: bytes | None) -> str:
    """The part of a file that steers tests, to compare. Empty if there is none."""
    if content is None:
        return ""
    text, file = content.decode(errors="replace"), PurePosixPath(name).name
    try:
        if file == "pyproject.toml":
            tool = tomllib.loads(text).get("tool", {})
            found = {key: value for key, value in tool.items() if key == "pytest"}
            return json.dumps(found, sort_keys=True, default=str) if found else ""
        if file in ("setup.cfg", "tox.ini"):
            parser = configparser.RawConfigParser(strict=False)
            parser.read_string(text)
            parts = {one: dict(parser[one]) for one in ("pytest", "tool:pytest") if one in parser}
            return json.dumps(parts, sort_keys=True) if parts else ""
    except (tomllib.TOMLDecodeError, configparser.Error):
        pass  # It cannot be read, so all of it counts.
    return text or "(empty)"


def is_setting(name: str) -> bool:
    return any(fnmatch(PurePosixPath(name).name, one) for one in SETTINGS)
