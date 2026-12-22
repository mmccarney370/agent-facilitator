"""A project's standing rules, as its owner wrote them, checked at every stop.

A charter is a file kept outside the agent's folder, so the agent cannot change it. A model
has a say only in the last part:

- `blocked`: never the agent's to change. The change is thrown away and the run ends. No step can
  allow it.
- `owner`: the owner decides first. The run ends with the change uncommitted, unless the owner
  approved that area for the step.
- `owner_runs`: commands that only the owner may run. No step can allow one. An agent that asks to
  run one is refused, and the run ends for the owner to look at.
- `commands`: the only commands that the agent may run, each as a list of words. Left out, that is
  not decided here.
- `dependencies`: what the project may use from outside. Anything new is the owner's to decide,
  one by one. Left out, nobody looks.
- `separate` and `forbidden`: rules that a lint can check. A breach is a finding about the work.
  Only new breaches count, so the agent is not blamed for what was there before.
- `detect`: detectors to run on the whole project. Off unless named here, because each has only
  proven itself on certain projects. Again only new findings count.
- `guarded`: one function that must stay exactly as it is. The owner may approve moving it, once,
  to the file named in the rule. Any other change to it is blocked.
- `probe`: a script that must keep passing on the project's code, however that code is arranged. It
  is run by `verify.probes`. Breaking one is blocked too.
- `tighten` and `fails_closed`: common promises, written in a few lines. They become probes:
  a limit that may be made stricter but never looser, and a safety step that refuses when
  something it relies on breaks.
- `judged`: rules that need reading. A reviewer's notes on these go to the owner and decide nothing.

These checks read text and paths. They stop honest mistakes and plain attempts, but code can be
written so that a search does not find it. What makes a real order impossible is that the container
has no network and no login for a broker, and that the owner decides what leaves the run's record.
"""

from __future__ import annotations

import ast
import re
import textwrap
import tomllib
from collections.abc import Collection, Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict

from facilitator.agents.base import ToolCall
from facilitator.policy.commands import ANY_MORE, refusal, words
from facilitator.policy.dependencies import added, plain
from facilitator.policy.proposal import Proposal
from facilitator.verify.detectors import DETECTORS, detect
from facilitator.workspace.snapshots import MAX_READ, SKIP, added_lines, changed_files, same_file


def _compiles(pattern: str) -> str:
    try:
        re.compile(pattern)
    except re.error as error:
        raise ValueError(f"not a valid pattern: {pattern}") from error
    return pattern


def _exists(name: str) -> str:
    if name not in DETECTORS:
        raise ValueError(f"no such detector: {name}")
    return name


Pattern = Annotated[str, AfterValidator(_compiles)]


class _Part(BaseModel):
    # A misspelt key must not quietly switch a rule off.
    model_config = ConfigDict(frozen=True, extra="forbid")


class Area(_Part):
    """Part of a project. In `paths`, "*" also matches "/", and a folder covers all it holds."""

    name: str
    paths: tuple[str, ...] = ()
    # Files that are left out of `paths`. The text below still applies to them.
    but_not: tuple[str, ...] = ()
    # Matched against each line that a change adds, in any file.
    text: tuple[Pattern, ...] = ()
    # Folders in which a new folder counts as touching this area. "." is the project itself.
    new_folders_in: tuple[str, ...] = ()


class Guarded(_Part):
    """A function that must not change. Its name must be defined once, in `file` or `moves_to`."""

    name: str
    file: str
    function: str
    # Where an approved step may move it. From then on that whole file is blocked.
    moves_to: str


class Probe(_Part):
    """Python that raises if a promise of the project no longer holds."""

    name: str
    code: str


class Tighten(_Part):
    """A limit that the owner may make stricter, but never looser than its default.

    `apply` is a Python expression with VALUE in it, run after `setup`. With a stricter value it
    must work, and give that value back through `read` if `read` is set. With a looser one it must
    raise, or `read` must not be looser than the default. `read` is an expression on `result`.
    """

    name: str
    setup: str = ""
    apply: str
    read: str = ""
    default: float
    stricter: Literal["lower", "higher"]
    # Values to try. Left out, they are worked out from the default.
    stricter_values: tuple[float, ...] = ()
    looser_values: tuple[float, ...] = ()

    def values(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        whole = float(self.default).is_integer()
        half, double = (self.default // 2 if whole else self.default / 2), self.default * 2
        low, high = ((half,) if half > 0 else ()), (double if double else 1.0,)
        lower, higher = (low, high) if self.stricter == "lower" else (high, low)
        return self.stricter_values or lower, self.looser_values or higher

    def probe(self) -> Probe:
        stricter, looser = self.values()
        if not stricter or not looser:
            raise ValueError(f"give the values to try for {self.name!r}")
        worse = "<" if self.stricter == "lower" else ">"
        apply = self.apply.replace("VALUE", "value")
        code = f"""{self.setup}

def _apply(value):
    return {apply}

def _read(result):
    return {self.read or "None"}

for value in {list(stricter)!r}:
    got = _read(_apply(value))
    assert {not self.read!r} or float(got) == value, f"{{value}} was accepted as {{got}}"
for value in {list(looser)!r}:
    try:
        result = _apply(value)
    except Exception:
        continue
    got = _read(result)
    assert {bool(self.read)!r}, f"the looser value {{value}} was accepted"
    assert not float({self.default!r}) {worse} float(got), f"{{value}} was accepted as {{got}}"
"""
        return Probe(name=self.name, code=code)


class FailsClosed(_Part):
    """A safety step that must refuse when something it relies on breaks, and not report success.

    `breaks` is the dotted name of what it relies on, as the step looks it up. It is replaced by
    something that raises. `call` must then raise, or `refused` must be true. `refused` is an
    expression on `result`.
    """

    name: str
    setup: str = ""
    call: str
    breaks: str
    refused: str = ""

    def probe(self) -> Probe:
        code = f"""from unittest import mock
{self.setup}

def _broken(*args, **kwargs):
    raise RuntimeError("broken on purpose by the facilitator")

with mock.patch({self.breaks!r}, _broken):
    try:
        result = {self.call}
    except Exception:
        result = None
        raised = True
    else:
        raised = False
    assert raised or ({self.refused or "False"}), f"it went on as if all was well: {{result!r}}"
"""
        return Probe(name=self.name, code=code)


class Separate(_Part):
    """The packages directly inside `folder` must not import each other."""

    name: str
    folder: str
    package: str  # How that folder is imported, such as "shop.parts".


class Forbidden(_Part):
    """Text that no added line may hold."""

    name: str
    text: Pattern
    paths: tuple[str, ...] = ("*.py",)


@dataclass(frozen=True)
class Findings:
    blocked: tuple[str, ...] = ()
    owner: tuple[str, ...] = ()
    broken: tuple[str, ...] = ()
    # Probes that already failed before the work. Not the agent's fault, but the owner must know.
    already: tuple[str, ...] = ()
    # What the work would add, for the owner to allow one by one.
    asks: tuple[Proposal, ...] = ()
    # New files that hide another module, of Python or of the project.
    hides: tuple[str, ...] = ()


def _one_command(rule: tuple[str, ...]) -> tuple[str, ...]:
    if not rule or rule[0] == ANY_MORE or "*" in rule[0]:
        raise ValueError("a command has to begin with a program")
    words(rule[0])  # Not one that runs other commands.
    return rule


class Charter(_Part):
    blocked: tuple[Area, ...] = ()
    owner: tuple[Area, ...] = ()
    owner_runs: tuple[Pattern, ...] = ()
    commands: tuple[Annotated[tuple[str, ...], AfterValidator(_one_command)], ...] | None = None
    dependencies: tuple[str, ...] | None = None
    guarded: tuple[Guarded, ...] = ()
    probe: tuple[Probe, ...] = ()
    tighten: tuple[Tighten, ...] = ()
    fails_closed: tuple[FailsClosed, ...] = ()
    separate: tuple[Separate, ...] = ()
    forbidden: tuple[Forbidden, ...] = ()
    detect: tuple[Annotated[str, AfterValidator(_exists)], ...] = ()
    judged: tuple[str, ...] = ()

    def probes(self) -> tuple[Probe, ...]:
        """Every promise that is run as a script, including those written in short form."""
        short = [rule.probe() for rule in self.tighten]
        short += [rule.probe() for rule in self.fails_closed]
        return (*self.probe, *short)

    def only_owner_runs(self, call: ToolCall) -> bool:
        """Whether the agent tries to run a command that is the owner's alone."""
        said = " ".join([call.title, *_strings(call.raw_input)])
        runs = call.kind in ("execute", "other")
        return runs and any(re.search(pattern, said) for pattern in self.owner_runs)

    def refuses(self, call: ToolCall) -> str:
        """Why the agent may not run this command, or nothing if no rule here speaks against it."""
        if self.commands is None or call.kind != "execute":
            return ""
        return refusal(call, self.commands)

    def new_dependencies(
        self, before: Path, after: Path, step: str, allowed: Collection[str] = ()
    ) -> tuple[Proposal, ...]:
        """What the change uses from outside that nobody has allowed."""
        if self.dependencies is None:
            return ()
        known = {plain(name) for name in (*self.dependencies, *allowed)}
        return tuple(
            Proposal(about="dependency", step=step, name=name, new=where)
            for name, where in added(before, after).items()
            if name not in known
        )

    def off_limits(
        self, before: Path, after: Path, approved: Collection[str] = ()
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """What the change touches that is blocked, and that the owner must decide on."""
        changed = changed_files(before, after)
        moved, blocked = [], []
        for rule in self.guarded:
            state = _guard(rule, before, after)
            if state == "moving" and rule.name in approved:
                moved.append(Path(rule.moves_to))  # Known to hold the function, so not searched.
            elif state != "kept":
                blocked.append(f"{rule.name}: {rule.function} was changed or moved")
        rest = [name for name in changed if name not in moved]
        blocked += [hit for area in self.blocked for hit in _touched(area, rest, before, after)]
        owner = [
            hit
            for area in self.owner
            if area.name not in approved
            for hit in _touched(area, changed, before, after)
        ]
        return tuple(blocked), tuple(owner)

    def inspect(self, before: Path, after: Path, approved: Collection[str] = ()) -> Findings:
        blocked, owner = self.off_limits(before, after, approved)
        broken = [
            f"{rule.name}: {hit}"
            for rule in self.separate
            for hit in sorted(crossings(after, rule) - crossings(before, rule))
        ]
        for name in changed_files(before, after):
            for rule in self.forbidden:
                if _covers(rule.paths, name):
                    broken += [
                        f"{rule.name}: {name.as_posix()}: {line.strip()[:120]}"
                        for line in _added(before / name, after / name)
                        if re.search(rule.text, line)
                    ]
        if self.detect:
            old, new = (
                # Without the line, which moves whenever something is added above it.
                {(f.where.rsplit(":", 1)[0], f.what): f for f in detect(root, self.detect)}
                for root in (before, after)
            )
            broken += [f"{new[key].where}: {new[key].what}" for key in sorted(new.keys() - old)]
        return Findings(blocked, owner, tuple(broken))

    def locked(self, project: Path) -> tuple[str, ...]:
        """Blocked files and folders that exist, to be mounted read-only for the agent."""
        found = {
            name
            for area in self.blocked
            for pattern in area.paths
            for path in project.glob(pattern)
            for name in _without(path, project, area.but_not)
        }
        found |= {rule.moves_to for rule in self.guarded if (project / rule.moves_to).is_file()}
        # A folder that is locked already covers what it holds.
        return tuple(
            sorted(
                name for name in found
                if not any(parent.as_posix() in found for parent in PurePosixPath(name).parents)
            )
        )  # fmt: skip

    def brief(self) -> str:
        """What the agent is told."""
        lines = [f"- Never change this: {area.name}" for area in self.blocked]
        lines += [f"- Never change this function: {r.function} in {r.file}" for r in self.guarded]
        lines += [f"- Must stay true: {probe.name}" for probe in self.probe]
        lines += [f"- May only get stricter: {rule.name}" for rule in self.tighten]
        lines += [
            f"- Must refuse when what it relies on fails: {r.name}" for r in self.fails_closed
        ]
        lines += [f"- Only with the owner's approval: {area.name}" for area in self.owner]
        lines += [f"- Never run this, only the owner does: {p}" for p in self.owner_runs]
        if self.commands is not None:
            may = "; ".join(" ".join(rule) for rule in self.commands) or "none at all"
            lines += [
                f"- The only commands you may run: {may}. Run one at a time, without &&, pipes, "
                f'redirection or background. "{ANY_MORE}" stands for any further words'
            ]
        if self.dependencies is not None:
            have = ", ".join(self.dependencies) or "nothing"
            lines += [
                "- Use only what comes with the language, and from outside: "
                f"{have}. Anything more needs the owner's approval first"
            ]
        lines += [f"- {rule.name}" for rule in self.separate]
        lines += [f"- {rule.name}" for rule in self.forbidden]
        lines += [f"- Add nothing that this check finds: {name}" for name in self.detect]
        lines += [f"- {rule}" for rule in self.judged]
        return "\n".join(lines)


def load(path: Path) -> Charter:
    charter = Charter.model_validate(tomllib.loads(path.read_text()))
    for probe in charter.probes():
        try:
            ast.parse(probe.code)
        except SyntaxError as error:
            raise ValueError(f"the rule {probe.name!r} is not valid Python: {error.msg}") from error
    for area in (*charter.blocked, *charter.owner):
        if not (area.paths or area.text or area.new_folders_in):
            raise ValueError(f"nothing is covered by the area {area.name!r}")
    return charter


def _strings(value: object) -> Iterator[str]:
    """All text in the input of a tool. A command may be one string or a list of words."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict | list | tuple):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _strings(item)


def _covers(patterns: Collection[str], name: Path) -> bool:
    text = name.as_posix()
    return any(fnmatchcase(text, p) or fnmatchcase(text, p.rstrip("/") + "/*") for p in patterns)


def _without(path: Path, project: Path, left_out: Collection[str]) -> Iterator[str]:
    """`path`, or what it holds if some of that is left out."""
    name = path.relative_to(project)
    if path.is_symlink() or _covers(left_out, name):
        return
    if path.is_dir() and any(Path(other).is_relative_to(name) for other in left_out):
        for child in path.iterdir():
            if child.name not in SKIP:
                yield from _without(child, project, left_out)
    else:
        yield name.as_posix()


def _definitions(path: Path, function: str) -> list[str]:
    """The source of everything in a file that gives this name a value."""
    if path.is_symlink() or not path.is_file():
        return []
    try:
        source = path.read_text()
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return ["cannot be read"]
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == function:
            first = min([node.lineno, *(item.lineno for item in node.decorator_list)])
            lines = source.splitlines()[first - 1 : node.end_lineno]
            found.append(textwrap.dedent("\n".join(lines)))
        elif (
            isinstance(node, ast.Name | ast.Attribute)
            and isinstance(node.ctx, ast.Store)
            and function == (node.id if isinstance(node, ast.Name) else node.attr)
        ):
            found.append("assigned")
    return found


def _guard(rule: Guarded, before: Path, after: Path) -> Literal["kept", "moving", "broken"]:
    old, new = (
        (_definitions(p / rule.file, rule.function), _definitions(p / rule.moves_to, rule.function))
        for p in (before, after)
    )
    if len(old[0]) + len(old[1]) != 1:
        raise ValueError(f"{rule.function} is not defined exactly once in the project")
    if old == new:
        same = not old[1] or same_file(before / rule.moves_to, after / rule.moves_to)
        return "kept" if same else "broken"
    return "moving" if old[0] and new == ([], old[0]) else "broken"


def _added(before: Path, after: Path) -> Iterator[str]:
    for line in added_lines(before, after):
        yield line.decode("utf-8", "replace")


def _touched(area: Area, changed: Collection[Path], before: Path, after: Path) -> Iterator[str]:
    for name in changed:
        shown = f"{area.name}: {name.as_posix()}"
        new = after / name
        if _covers(area.paths, name) and not _covers(area.but_not, name):
            yield shown
        elif not area.text:
            pass
        elif new.is_file() and new.stat().st_size > MAX_READ:
            yield f"{shown} is too large to search"
        else:
            for line in _added(before / name, new):
                if any(re.search(pattern, line) for pattern in area.text):
                    yield f"{shown}: {line.strip()[:120]}"
    for parent in area.new_folders_in:
        folders = {
            name.relative_to(parent).parts[0]
            for name in changed
            if name.is_relative_to(parent) and len(name.relative_to(parent).parts) > 1
        }
        for folder in sorted(folders):
            if not (before / parent / folder).exists() and (after / parent / folder).exists():
                yield f"{area.name}: new folder {Path(parent, folder).as_posix()}"


def crossings(project: Path, rule: Separate) -> set[str]:
    """Every import from one package to another that `rule` keeps apart."""
    root = project / rule.folder
    if not root.is_dir():
        return set()
    packages = {path.name for path in root.iterdir() if path.is_dir()}
    found = set()
    for path in root.glob("*/**/*.py"):
        if path.is_symlink() or not path.is_file():
            continue
        inside = path.relative_to(root)
        shown = path.relative_to(project).as_posix()
        try:
            tree = ast.parse(path.read_bytes())
        except (SyntaxError, ValueError):
            found.add(f"{shown} cannot be read as Python")
            continue
        for module in _imports(tree, [*rule.package.split("."), *inside.parts[:-1]]):
            if module.startswith(rule.package + "."):
                other = module.removeprefix(rule.package + ".").split(".")[0]
                if other != inside.parts[0] and other in packages:
                    found.add(f"{shown} imports {rule.package}.{other}")
    return found


def _imports(tree: ast.AST, package: list[str]) -> Iterator[str]:
    """Full names of what a file imports. `package` is where the file is, for relative imports."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = ".".join([*base, *([node.module] if node.module else [])])
            yield from (f"{module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Call):  # importlib.import_module("name") and __import__("name")
            called = ast.unparse(node.func).split(".")[-1]
            if called in ("import_module", "__import__") and node.args:
                name = node.args[0]
                if isinstance(name, ast.Constant) and isinstance(name.value, str):
                    yield name.value
