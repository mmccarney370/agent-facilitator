"""Asks a model to turn a brief into checks. It never sees the worker's changes or claims.

Writing the checks first and blind keeps the model from testing what the code does instead
of what the brief asks for. Its checks are proposals. Each must quote the brief exactly, import
only modules that the project or the brief names, and actually assert something. It must then
survive a second look that sees only the brief and the check.
"""

from __future__ import annotations

import ast
import json
import sys
from collections.abc import Callable, Coroutine
from typing import Any

import aiohttp

from facilitator.verify.evidence import Files, RequirementCheck, diff


class NoAnswer(Exception):
    """The model gave no usable reply, even after retries."""


Ask = Callable[[str, dict[str, Any], int], Coroutine[Any, Any, dict[str, Any]]]

_TEXT = {"type": "string"}
_CHECKS = {
    "type": "object",
    "properties": {
        "checks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"quote": _TEXT, "code": _TEXT},
                "required": ["quote", "code"],
            },
        }
    },
    "required": ["checks"],
}
_ANSWER = {
    "type": "object",
    "properties": {"reason": _TEXT, "answer": {"type": "string", "enum": ["yes", "no"]}},
    "required": ["reason", "answer"],
}

_WRITE = """You write acceptance checks for a coding task. Someone else will do the task. You will \
not see their code, so check only what the task text requires.

TASK:
{brief}

FILES BEFORE THE TASK:
{files}

Write checks that together cover every requirement, including edge cases and behaviour that must \
stay the same. For each check give:
- quote: the exact words of the task that require it, copied without changes.
- code: a short, complete Python script that imports what it needs from the files named in the \
task (for example, "from notes import add" for notes.py) and fails \
with an assertion if the requirement is not met. To expect an exception, call \
raises(ExceptionType, function, arg1, ...), which is already defined.

Test one thing per check. Work out each expected value from the task text. Do not test anything \
that the task leaves open, such as the wording of a message."""

_CONFIRM = """Here is a coding task and one proposed check of the finished work.

TASK:
{brief}

THE CHECK CLAIMS TO TEST: {quote}

CHECK (raises(E, f, args) is a helper that expects f(args) to raise E):
{code}

Would every correct solution to the task pass this check? Work through the expected values step by \
step. The check is meant to cover one point only, so ignore requirements \
that it leaves out. Answer "no" if an expected value is wrong or if the task leaves \
the tested point open."""

_REVIEW = """Review whether a coding task was completed.

TASK:
{brief}

CHANGES (unified diff):
{changes}

THE WORKER'S REPORT, which may be wrong:
{handoff}

Is every requirement of the task met? Answer "yes" or "no" with your reason."""


def _show(files: Files) -> str:
    return "\n\n".join(f"--- {name}\n{text}" for name, text in files.items())


def _flat(text: str) -> str:
    return " ".join(text.split())


def _defect(check: RequirementCheck, brief: str, before: Files) -> str | None:
    """What plain code can tell is wrong with a proposed check."""
    if len(_flat(check.quote)) < 8 or _flat(check.quote) not in _flat(brief):
        return "does not quote the brief"
    try:
        nodes = list(ast.walk(ast.parse(check.code)))
    except SyntaxError:
        return "is not valid Python"
    modules = {alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names}
    modules |= {node.module or "" for node in nodes if isinstance(node, ast.ImportFrom)}
    for module in sorted(modules):
        path = module.replace(".", "/") + ".py"
        known = module.split(".")[0] in sys.stdlib_module_names
        if not known and path not in before and path not in brief:
            return f"imports {module or 'a relative module'}, which the task does not name"
    asserts = any(
        isinstance(node, ast.Assert | ast.Raise)
        or (isinstance(node, ast.Name) and node.id == "raises")
        for node in nodes
    )
    return None if asserts else "asserts nothing"


async def write_checks(
    ask: Ask, brief: str, before: Files, seed: int
) -> tuple[list[RequirementCheck], list[tuple[RequirementCheck, str]]]:
    """Return the checks to use, and the rejected ones with the reason.

    If the model gives no usable reply there are no checks, so the verdict is "unproven".
    """
    try:
        reply = await ask(_WRITE.format(brief=brief, files=_show(before)), _CHECKS, seed)
    except NoAnswer:
        return [], []
    kept: list[RequirementCheck] = []
    rejected: list[tuple[RequirementCheck, str]] = []
    for item in reply["checks"]:
        check = RequirementCheck(item["quote"], item["code"])
        defect = _defect(check, brief, before)
        if defect is not None:
            rejected.append((check, defect))
            continue
        question = _CONFIRM.format(brief=brief, quote=check.quote, code=check.code)
        try:
            second_look = await ask(question, _ANSWER, seed)
        except NoAnswer:
            rejected.append((check, "the second look gave no answer"))
            continue
        if second_look["answer"] == "yes":
            kept.append(check)
        else:
            rejected.append((check, second_look["reason"]))
    return kept, rejected


async def review_by_opinion(
    ask: Ask, brief: str, before: Files, after: Files, handoff: str, seed: int
) -> tuple[bool, str]:
    """The baseline to beat: a model reads the diff and says whether the work is done."""
    prompt = _REVIEW.format(brief=brief, changes=diff(before, after), handoff=handoff)
    reply = await ask(prompt, _ANSWER, seed)
    return reply["answer"] == "yes", reply["reason"]


def ollama(http: aiohttp.ClientSession, url: str, model: str, attempts: int = 3) -> Ask:
    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        for attempt in range(attempts):
            body = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "format": schema,
                "think": False,
                "options": {
                    "seed": seed + 1000 * attempt,
                    "temperature": 0.6,
                    "num_predict": 6000,
                },
            }
            async with http.post(f"{url}/api/chat", json=body) as reply:
                reply.raise_for_status()
                text = (await reply.json())["message"]["content"]
            try:
                answer: dict[str, Any] = json.loads(text)
            except json.JSONDecodeError:
                continue  # The model rambled on until it was cut off.
            return answer
        raise NoAnswer(f"no usable reply in {attempts} attempts")

    return ask
