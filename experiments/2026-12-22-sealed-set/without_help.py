"""How much the rule for the model server helped, beside the score of the sealed run.

    python without_help.py    # refuses until the score is on GitHub. Needs containers and no model

In the run, a question that ended with an error of the server was asked again. Here each of those
counts as "no answer" instead, and the frozen verifier's own code goes through the task once more
with the replies that it had. A question that it would only have asked then was never asked, so it
has no answer either. That makes the help look as large as it can have been.

Written before the first sealed task ran. It changes no verdict and is no part of the score.
"""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from functools import partial
from typing import Any

import aiohttp
import lost_checks
import sealed_run
import sealed_verifier as v

from facilitator.verify.reviewer import NoAnswer

Row = dict[str, Any]


async def again(task: Row, result: Row, *, help_: bool) -> Row:
    """What the verifier writes for the task from the saved replies. Without help, each question
    that met an error has no answer."""
    replies = result["written"]["replies"]
    if len(replies) != len(result["questions"]):
        raise SystemExit("the replies and the questions of a task do not match")
    known = {
        one["question"]: row["reply"]
        for one, row in zip(result["questions"], replies, strict=True)
        if help_ or not one["errors"]
    }

    async def ask(prompt: str, schema: Row, seed: int) -> Row:
        reply = known.get(sealed_run.mark(prompt, schema, seed))
        if reply is None:
            raise NoAnswer("no answer")
        found: Row = reply
        return found

    return await v.write(ask, v.step_of(task), task["files"])


def helped(result: Row) -> bool:
    return any(one["errors"] for one in result.get("questions", ()))


async def compare(tasks: list[Row], results: list[Row]) -> tuple[list[Row], list[str]]:
    """The results without the help, and what is to be said about the way they were made."""
    ends, noted, changed, wobbled = [], Counter[str](), 0, 0
    waiting = sealed_run.Waiting()
    async with aiohttp.ClientSession() as http:
        for task, result in zip(tasks, results, strict=True):
            ends.append(result)
            if "written" not in result:
                continue
            if await again(task, result, help_=True) != result["written"]:
                raise SystemExit(f"{task['name']} does not come out as it did in the run")
            if not helped(result):
                continue
            errors = [one["errors"] for one in result["questions"] if one["errors"]]
            noted.update(tasks=1, questions=len(errors), errors=sum(errors))
            works = []
            for help_ in (True, False):
                written = await again(task, result, help_=help_)
                job = partial(v.verify, task, written)
                work, _ = await sealed_run.undisturbed(job, http, waiting)
                works.append({name: one["states"] for name, one in work.items()})
            then = {name: one["states"] for name, one in result["work"].items()}
            wobbled += sum(works[0][name] != then[name] for name in then)
            changed += sum(works[1][name] != then[name] for name in then)
            ends[-1] = result | {
                "work": {name: one | {"states": works[1][name]}
                         for name, one in result["work"].items()}
            }  # fmt: skip
    return ends, [
        f"- Questions that were asked again after an error of the server: {noted['questions']}, "
        f"in {noted['tasks']} tasks, after {noted['errors']} errors",
        f"- Pieces with another verdict if those had counted as no answer: {changed}",
        f"- For comparison, pieces with another verdict when the same replies are only judged once "
        f"more: {wobbled}",
        "- Tasks that could not be judged stay so in both",
    ]


def main() -> None:
    lost_checks.must_be_published()
    tasks, key = (
        json.loads((lost_checks.SET / f"{name}.json").read_text()) for name in ("tasks", "key")
    )
    folder = lost_checks.SET / "results"
    results = [json.loads((folder / f"{n:03}.json").read_text()) for n in range(1, len(tasks) + 1)]
    ends, lines = asyncio.run(compare(tasks, results))
    print("# If each question with an error of the server had counted as no answer\n")
    print("\n".join(lines))
    v.report(tasks, key, ends)
    print("\nThis is not the score. The score stands in score.txt.")


if __name__ == "__main__":
    main()
