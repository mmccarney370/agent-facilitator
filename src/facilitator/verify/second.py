"""A second solution: looks for the inputs that no check tried.

Models that never see the work write their own small versions from the task, and scripts that make
up cases. Plain code runs the cases on all versions. If two second solutions agree with each other
and the work differs, the work is no longer "done" but "unproven", and the owner is asked about the
shortest such case. A difference never rejects work, because the second solutions may be wrong.

Not used until a test shows that it helps.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from facilitator.verify.evidence import Files, RequirementCheck, run_requirement_checks
from facilitator.verify.reviewer import Ask, NoAnswer, _show
from facilitator.verify.step import Step
from facilitator.verify.trials import Case, Opinion
from facilitator.verify.verdict import Verdict
from facilitator.workspace.sandbox import Sandbox

# Added to the seed when a reply cannot be used and the model is asked once more. `ollama` adds
# thousands for its own attempts, so this stays clear of those.
AGAIN = 5000

_TEXT = {"type": "string"}
_SOLUTION: dict[str, Any] = {
    "type": "object",
    "properties": {
        "files": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "properties": {"path": _TEXT, "code": _TEXT},
                "required": ["path", "code"],
            },
        }
    },
    "required": ["files"],
}
_TRIAL: dict[str, Any] = {
    "type": "object",
    "properties": {"code": _TEXT},
    "required": ["code"],
}

_SOLVE = """Do this coding task. Your version will be compared with someone else's, to find inputs \
on which they differ.

TASK:
{brief}

FILES BEFORE THE TASK:
{files}

Write the smallest version that meets every requirement. Prefer plain and obviously correct code \
to fast or clever code. Work through the edge cases that the task text decides. Do not add checks \
or features that the task does not ask for. Use only the standard library.

For each file that you change or add, give its path and its complete new content."""

_TRY = """Someone will do this coding task in their own way. Write a script that makes up random \
cases, so that different versions of the code can be compared.

TASK:
{brief}

FILES BEFORE THE TASK:
{files}

Write one Python function, trial(rng), and the imports it needs. Each call makes up one case, runs \
the code on it and returns what a user of the code would see. It is called hundreds of times.

- Import the code by the names in the task, for example "from notes import add" for notes.py.
- Take every random choice from rng, which has the methods of random.Random, such as randint, \
choice and random. Never use the random module, the time or anything else that changes.
- Over many calls, reach every requirement: ordinary cases, empty and single ones, repeats, limits \
and wrong input that the task says how to handle.
- For code that keeps state, make up a short series of calls and return a list of all results.
- Where the code may raise an exception, call it as attempt(function, arg1, ...), which is already \
defined. It gives the value, or says which exception was raised.
- Return only plain values: numbers, text, lists, tuples and dictionaries. Leave out anything that \
the task leaves open, such as the wording of a message.
- Do not work out what the right answer is, and assert nothing."""


def _tidy(code: str) -> str:
    """The code without what the reply's wrapping left around it: a code fence, or lone brackets
    after its end.

    It only touches code that does not parse, and never anything but a fence on the first line and
    such lines at the end. Raises if it still does not parse.
    """
    lines = code.split("\n")
    if lines[0].strip() in ("```", "```python", "```py"):
        del lines[0]
    while True:
        try:
            ast.parse("\n".join(lines))
        except (SyntaxError, ValueError):
            if len(lines) < 2 or lines[-1].strip(' \t\r`}]"') != "":
                break
            lines.pop()
        else:
            return "\n".join(lines)
    ast.parse(code)
    raise AssertionError("unreachable")


async def write_solution(
    ask: Ask, step: Step, before: Files, seed: int, *, again: bool = True
) -> dict[str, str] | None:
    """The project's files with a second solution in them, or None if it cannot be used.

    With `again`, a reply that cannot be used is asked for once more, with another seed.
    """
    prompt = _SOLVE.format(brief=step.brief(), files=_show(before))
    for one in (seed, seed + AGAIN)[: 1 + again]:
        try:
            files = _solution(await ask(prompt, _SOLUTION, one), step, before)
        except NoAnswer:
            continue
        if files is not None:
            return files
    return None


def _solution(reply: dict[str, Any], step: Step, before: Files) -> dict[str, str] | None:
    files = dict(before)
    for item in reply["files"]:
        path = item["path"].strip().removeprefix("./")
        if path not in before and path not in step.brief():
            continue  # The task does not name it.
        if path.endswith(".py"):
            try:
                item = item | {"code": _tidy(item["code"])}
            except (SyntaxError, ValueError):
                return None
        files[path] = item["code"]
    return None if files == dict(before) else files


async def write_trial(
    ask: Ask, step: Step, before: Files, seed: int, *, again: bool = True
) -> str | None:
    """A script with `trial(rng)`, or None if it cannot be used. `again` is as above."""
    prompt = _TRY.format(brief=step.brief(), files=_show(before))
    for one in (seed, seed + AGAIN)[: 1 + again]:
        try:
            code = _tidy(str((await ask(prompt, _TRIAL, one))["code"]))
            nodes = ast.parse(code).body
        except (NoAnswer, SyntaxError, ValueError):
            continue
        if any(isinstance(node, ast.FunctionDef) and node.name == "trial" for node in nodes):
            return code
    return None


async def meets_examples(
    files: Files, examples: Sequence[RequirementCheck], *, base: Sandbox | None = None
) -> bool:
    """Whether a second solution passes every example that the owner approved."""
    results = await run_requirement_checks(files, examples, base=base)
    return all(result.outcome == "passed" for result in results)


def question(case: Case) -> str:
    """The case as the owner is asked about it."""
    calls = "\n".join(f"  {call}" for call in case.calls) or "  (no calls were recorded)"
    work = {
        "result": f"The work gives {case.work}",
        "unfinished": f"The work gives no result: {case.work}",
        "unstable": f"The work gives another result each time: {case.work}",
    }[case.kind]
    return (
        f"These calls give different results:\n{calls}\n"
        f"{work}\nTwo second solutions give {case.others}\n"
        "Which is right, or does the task leave it open?"
    )


def with_opinion(verdict: Verdict, opinion: Opinion, *, strict: bool = True) -> Verdict:
    """Hold back "done" as "unproven" on a difference. Nothing here can reject work or pass it.

    Work that may be stuck is held back too. With `strict`, so is work that could not be compared
    for any other reason. Use that on real projects unless a test shows that it costs too much.
    """
    if verdict.state != "done" or opinion.state == "agrees":
        return verdict
    if opinion.state == "differs":
        return replace(verdict, state="unproven", reasons=(question(opinion.cases[0]),))
    if strict or opinion.late:
        return replace(verdict, state="unproven", reasons=(f"no second opinion: {opinion.why}",))
    return verdict
