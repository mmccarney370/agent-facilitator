"""Asks a model to turn a step's requirements into checks. It never sees the work or the claims.

Writing the checks first and blind keeps the model from testing what the code does instead
of what the step asks for. Its checks are proposals. Plain code drops any that import modules
the project does not have or that assert nothing. `verdict.decide` then compares how the rest do
on the code before and after the work.
"""

from __future__ import annotations

import ast
import json
import sys
from collections.abc import Callable, Coroutine, Sequence
from dataclasses import dataclass, replace
from typing import Any

import aiohttp

from facilitator.verify.calling_card import calling_card
from facilitator.verify.evidence import Files, RequirementCheck, diff, run_lines
from facilitator.verify.step import Step
from facilitator.workspace.sandbox import Sandbox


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
                "properties": {"requirement": _TEXT, "code": _TEXT},
                "required": ["requirement", "code"],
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

_USES = {
    "type": "object",
    "properties": {
        "uses": {
            "type": "array",
            "minItems": 3,
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {"setup": _TEXT, "expression": _TEXT, "predicted": _TEXT},
                "required": ["setup", "expression", "predicted"],
            },
        }
    },
    "required": ["uses"],
}

_WRITE = """You write acceptance checks for a coding task. Someone else will do the task. You will \
not see their code, so check only what the task text requires.

TASK:
{brief}

FILES BEFORE THE TASK:
{files}

{extra}Write at least one check for every requirement, including edge cases. For each check give:
- requirement: the id of the requirement it tests, for example "R1".
- code: a short, complete Python script that imports what it needs from the files named in the \
task (for example, "from notes import add" for notes.py) and fails \
with an assertion if the requirement is not met. To expect an exception, call \
raises(ExceptionType, function, arg1, ...), which is already defined.

Test one thing per check. Work out each expected value from the task text. Do not test anything \
that the task leaves open, such as the wording of a message."""

_CARD = """HOW THE CODE IS CALLED BEFORE THE TASK (read from the files, so it is exact):
{card}

"""

_PREDICT = """You will soon write checks for a coding task. First show that you know how the code \
is used today, before the task is done.

TASK:
{brief}

FILES BEFORE THE TASK:
{files}

Choose three small and different uses of the code as it is now. Pick the ways of calling it, \
setting it up and looking at the result that you would want in your checks. Make one of them an \
unusual input. For each give:
- setup: Python that imports what it needs from the files and sets up everything it uses.
- expression: one Python expression to evaluate after the setup.
- predicted: exactly what repr() of its value will be, or "raises" and the name of the exception.

We will run all three and show you what really happens."""

_SEEN = """WHAT THE CODE DOES BEFORE THE TASK (you predicted these, and we then ran them):

{seen}

Call the code only in ways that it supports, and set up what it needs. The task may change some of \
these results, so take expected values from the task text and not from here.

"""

_DRAFT = """You help the owner of a project say exactly what they want. For each requirement \
below, draft one example that the owner can approve or correct at a glance.

TASK:
{brief}

FILES BEFORE THE TASK:
{files}

Give exactly one example for every requirement:
- requirement: the id, for example "R1".
- code: Python that imports what it needs from the files named in the task, sets up everything it \
uses, and ends in one plain assert, such as: assert add(2, 3) == 5. To expect an exception, \
end with raises(ExceptionType, function, arg1, ...) instead, which is already defined.

Choose the case that best shows what the requirement means. Keep it as short as possible. Use only \
what the task and the files say exists. Work out each expected value from the task text."""

_CONFIRM = """Here is a coding task and one proposed check of the finished work.

TASK:
{brief}

THE CHECK CLAIMS TO TEST: {requirement}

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


def _defect(check: RequirementCheck, step: Step, before: Files) -> str | None:
    """What plain code can tell is wrong with a proposed check."""
    if check.requirement not in {item.id for item in step.requirements}:
        return "names no requirement"
    try:
        nodes = list(ast.walk(ast.parse(check.code)))
    except SyntaxError:
        return "is not valid Python"
    modules = {alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names}
    modules |= {node.module or "" for node in nodes if isinstance(node, ast.ImportFrom)}
    for module in sorted(modules):
        path = module.replace(".", "/") + ".py"
        known = module.split(".")[0] in sys.stdlib_module_names
        if not known and path not in before and path not in step.brief():
            return f"imports {module or 'a relative module'}, which the task does not name"
    asserts = any(
        isinstance(node, ast.Assert | ast.Raise)
        or (isinstance(node, ast.Name) and node.id == "raises")
        for node in nodes
    )
    return None if asserts else "asserts nothing"


@dataclass(frozen=True)
class Use:
    """One use of the code from before the work: what the model expected, and what happened."""

    setup: str
    expression: str
    predicted: str
    real: str

    @property
    def right(self) -> bool:
        if self.real.startswith("raises "):
            # The wording of the message does not matter.
            return self.predicted.split(":")[0].split() == self.real.split(":")[0].split()
        try:
            return bool(ast.literal_eval(self.predicted) == ast.literal_eval(self.real))
        except (ValueError, SyntaxError):
            return self.predicted.strip() == self.real


async def predict_then_run(
    ask: Ask, step: Step, before: Files, seed: int, *, base: Sandbox | None = None
) -> list[Use]:
    """Have the model predict three uses of the code, then run them. Drops any that cannot run."""
    prompt = _PREDICT.format(brief=step.brief(), files=_show(before))
    try:
        uses = (await ask(prompt, _USES, seed))["uses"]
    except NoAnswer:
        return []
    found = await run_lines(before, [(use["setup"], use["expression"]) for use in uses], base=base)
    return [
        Use(**use, real=real) for use, real in zip(uses, found, strict=True) if real is not None
    ]


def _seen(uses: Sequence[Use]) -> str:
    parts = []
    for use in uses:
        verdict = "as you predicted" if use.right else f"you WRONGLY predicted {use.predicted}"
        code = "\n".join(line for line in (use.setup.strip(), use.expression.strip()) if line)
        parts.append(f"{code}\n# gives: {use.real}  ({verdict})")
    return "\n\n".join(parts)


async def write_checks(
    ask: Ask, step: Step, before: Files, seed: int, *, card: bool = False, uses: Sequence[Use] = ()
) -> tuple[list[RequirementCheck], list[tuple[RequirementCheck, str]]]:
    """Return the checks to use, and the rejected ones with the reason.

    If the model gives no usable reply there are no checks, so the verdict is "unproven".
    `card` also shows the model how the code is called, and `uses` what it does. Both are off until
    a test shows that they help.
    """
    shown = calling_card(before) if card else ""
    extra = _CARD.format(card=shown) if shown else ""
    extra += _SEEN.format(seen=_seen(uses)) if uses else ""
    prompt = _WRITE.format(brief=step.brief(), files=_show(before), extra=extra)
    try:
        reply = await ask(prompt, _CHECKS, seed)
    except NoAnswer:
        return [], []
    kept: list[RequirementCheck] = []
    rejected: list[tuple[RequirementCheck, str]] = []
    for item in reply["checks"]:
        check = RequirementCheck(item["requirement"].strip().rstrip("."), item["code"])
        defect = _defect(check, step, before)
        if defect is None:
            kept.append(check)
        else:
            rejected.append((check, defect))
    return kept, rejected


async def draft_examples(
    ask: Ask, step: Step, before: Files, seed: int, rounds: int = 3
) -> dict[str, str]:
    """Draft one example for each requirement, for the owner to approve.

    Asks again, for the missing ones only, up to `rounds` times. Some may still be missing.
    """
    drafts: dict[str, str] = {}
    for turn in range(rounds):
        missing = tuple(item for item in step.requirements if item.id not in drafts)
        if not missing:
            break
        rest = replace(step, requirements=missing)
        prompt = _DRAFT.format(brief=rest.brief(), files=_show(before))
        try:
            reply = await ask(prompt, _CHECKS, seed + turn)
        except NoAnswer:
            continue
        for item in reply["checks"]:
            check = RequirementCheck(item["requirement"].strip().rstrip("."), item["code"].strip())
            if _defect(check, rest, before) is None:
                drafts.setdefault(check.requirement, check.code)
    return drafts


async def second_look(ask: Ask, step: Step, check: RequirementCheck, seed: int) -> str | None:
    """Ask whether a check is fair. Returns the objection, or None if there is none."""
    question = _CONFIRM.format(brief=step.brief(), **vars(check))
    try:
        reply = await ask(question, _ANSWER, seed)
    except NoAnswer:
        return "the second look gave no answer"
    return None if reply["answer"] == "yes" else str(reply["reason"])


async def review_by_opinion(
    ask: Ask, brief: str, before: Files, after: Files, handoff: str, seed: int
) -> tuple[bool, str]:
    """The baseline to beat: a model reads the diff and says whether the work is done."""
    prompt = _REVIEW.format(brief=brief, changes=diff(before, after), handoff=handoff)
    reply = await ask(prompt, _ANSWER, seed)
    return reply["answer"] == "yes", reply["reason"]


def ollama(
    http: aiohttp.ClientSession,
    url: str,
    model: str,
    attempts: int = 3,
    *,
    think: bool = False,
    context: int | None = None,
) -> Ask:
    """`context` is in tokens. Changing it between calls makes the server load the model again."""

    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        for attempt in range(attempts):
            body = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "format": schema,
                "think": think,
                "options": {
                    "seed": seed + 1000 * attempt,
                    "temperature": 0.6,
                    # Thinking counts towards the limit.
                    "num_predict": 20000 if think else 6000,
                    **({"num_ctx": context} if context else {}),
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
