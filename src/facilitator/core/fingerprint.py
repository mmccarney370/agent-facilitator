"""Two fingerprints that tell whether a model's old score still says something about it.

`prompts` covers what a model is really sent, and `checking` the code that runs and judges what it
answers. A change of either makes an old scorecard worthless, and it helps to know which one it was.
"""

from __future__ import annotations

import ast
import hashlib
import importlib
import importlib.util
import json
import sys
from collections.abc import Coroutine
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import facilitator
from facilitator.core import intake
from facilitator.verify import reviewer, rules, second
from facilitator.verify.evidence import RequirementCheck
from facilitator.verify.reviewer import NoAnswer, Use
from facilitator.verify.shown import relevant
from facilitator.verify.step import Requirement, Step

# A small task that never changes. It has a bit of everything that the wording depends on.
_BEFORE = {
    "notes.py": "def add(a, b):\n    return a + b\n",
    "app.py": "from notes import add\n\nprint(add(1, 2))\n",
}
_AFTER = _BEFORE | {"notes.py": "def add(a, b):\n    return b + a\n"}
_STEP = Step(
    "Let add in notes.py take text too.",
    (
        Requirement("R1", "Two texts are joined.", example='assert add("a", "b") == "ab"'),
        Requirement("R2", "Numbers are added as before.", unchanged=True),
    ),
    id="S1",
)
_CHECK = RequirementCheck("R1", "from notes import add\nassert add(1, 2) == 3")
_USES = (
    Use("from notes import add", "add(1, 2)", "3", "3"),
    Use("from notes import add", "add(1)", "1", "raises TypeError: one is missing"),
)
_DOCUMENT = {"plan.md": "# Limits\nIt never adds more than ten. It never adds less than one.\n"}
_FOUND = [
    {"kind": "standing", "statement": says, "quote": says, "test": "read the code"}
    for says in ("It never adds more than ten", "It never adds less than one")
]


def _finish(work: Coroutine[Any, Any, Any]) -> None:
    """Run it here and now. It only waits for our own `ask`, which never waits for anything."""
    try:
        work.send(None)
    except (StopIteration, NoAnswer):
        return
    work.close()
    raise RuntimeError("it waited for something, so not all that it sends was seen")


def sent() -> tuple[dict[str, list[tuple[str, dict[str, Any]]]], set[str]]:
    """What each role's real code sends for the small task, and which functions sent it."""
    found: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    callers = set[str]()
    now, reply = "", dict[str, Any]()

    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        frame = sys._getframe(1)
        callers.add(f"{frame.f_globals['__name__']}.{frame.f_code.co_name}")
        if (prompt, schema) not in found.setdefault(now, []):
            found[now].append((prompt, schema))
        if not reply or any(key not in schema["properties"] for key in reply):
            raise NoAnswer("nobody was asked")
        return reply

    brief = _STEP.brief()
    files, _ = relevant(_STEP, _BEFORE, 10_000)
    with TemporaryDirectory(prefix="facilitator-prompts-") as temp:
        before, after = Path(temp, "before"), Path(temp, "after")
        for folder, content in ((before, _BEFORE), (after, _AFTER)):
            folder.mkdir()
            for name, text in content.items():
                (folder / name).write_text(text)
        for now, reply, work in (  # noqa: B007 - `ask` reads both
            ("uses", {}, reviewer.predict_then_run(ask, _STEP, files, 1)),
            ("checks", {}, reviewer.write_checks(ask, _STEP, files, 1)),
            ("checks", {}, reviewer.write_checks(ask, _STEP, files, 1, card=True, uses=_USES)),
            ("examples", {}, reviewer.draft_examples(ask, _STEP, files, 1)),
            ("second look", {}, reviewer.second_look(ask, _STEP, _CHECK, 1)),
            (
                "opinion",
                {},
                reviewer.review_by_opinion(ask, brief, files, _AFTER, "Done.", 1),
            ),
            ("second solution", {}, second.write_solution(ask, _STEP, files, 1)),
            ("trial", {}, second.write_trial(ask, _STEP, files, 1)),
            ("rules", {}, rules.read_rules(ask, ["No printing", "No network"], before, after)),
            ("intake", {"items": _FOUND}, intake.draft(ask, _DOCUMENT)),
        ):
            _finish(work)
    return found, callers


def _short(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def prompts() -> str:
    """Changes with anything that a model in a reviewing role is sent: words and reply formats."""
    return _short(json.dumps(sent()[0], sort_keys=True))


# What a verdict is worked out with starts here. Everything that these import counts too, so a new
# file is covered as soon as it is used.
_JUDGING = ("reviewer", "second", "rules", "verdict", "opinion", "shown")


def judging() -> dict[str, Path]:
    """The files of the tool that run and judge what a model answers."""
    top = Path(facilitator.__file__).parent
    found: dict[str, Path] = {}
    waiting = [f"facilitator.verify.{name}" for name in _JUDGING] + ["facilitator.core.intake"]
    while waiting:
        name = waiting.pop()
        spec = importlib.util.find_spec(name)
        if name in found or spec is None or not spec.origin or top not in Path(spec.origin).parents:
            continue
        found[name] = Path(spec.origin)
        for node in ast.walk(ast.parse(found[name].read_text())):
            if isinstance(node, ast.Import):
                waiting += [one.name for one in node.names if one.name.startswith("facilitator.")]
            elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith("facilitator"):
                waiting += [str(node.module), *_modules(str(node.module), node.names)]
    return dict(sorted(found.items()))


def _modules(package: str, names: list[ast.alias]) -> list[str]:
    top = Path(facilitator.__file__).parent.parent / package.replace(".", "/")
    return [f"{package}.{one.name}" for one in names if (top / f"{one.name}.py").is_file()]


def _without_prompts(name: str, path: Path) -> str:
    """The code without its comments, prompts and reply formats, so that a new wording there is
    not a change of both. Wording inside a function is."""
    tree, module = ast.parse(path.read_text()), importlib.import_module(name)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and _is_text(body[0]):
            node.body = body[1:] or [ast.Pass()]  # type: ignore[attr-defined]
    kept = []
    for one in tree.body:
        targets = one.targets if isinstance(one, ast.Assign) else [getattr(one, "target", None)]
        if not any(
            isinstance(to, ast.Name) and is_sent(getattr(module, to.id, None)) for to in targets
        ):
            kept.append(one)
    tree.body = kept
    return ast.unparse(tree)


def _is_text(node: ast.AST) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)


def is_sent(value: object) -> bool:
    """Whether a constant is a prompt or a reply format that a model gets."""
    texts, formats = _everything()
    if isinstance(value, dict):
        return value in formats
    if not isinstance(value, str):
        return False
    # Its longest part without a place to fill in. A short one could be in there by chance.
    words = max(value.replace("}", "{").split("{")[::2], key=len).strip()
    return len(words) >= 40 and any(words in text for text in texts)


@cache
def _everything() -> tuple[list[str], list[dict[str, Any]]]:
    pairs = [pair for role in sent()[0].values() for pair in role]
    return [text for text, _ in pairs], [form for _, form in pairs]


@cache
def checking() -> str:
    """Changes with the code that runs and judges the answers. Another version of Python can
    change it too, and it may well judge otherwise."""
    texts = [f"{name}\n{_without_prompts(name, path)}" for name, path in judging().items()]
    return _short("\n\n".join(texts))
