"""Writes the pages of the scripted ideas, with made-up answers. No model is asked.

python experiments/2026-12-25-planner/show.py
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from facilitator.planner import answers, charter, steps
from facilitator.planner.gaps import Seen
from facilitator.planner.questions import SCRIPTED, ask_about
from facilitator.planner.scripted import Scripted
from facilitator.planner.second import go_over
from facilitator.planner.talk import LEAVE, Talk

HERE = Path(__file__).parent
# What a made-up owner types, in the order of the questions.
TYPED = {
    "shared-costs": [
        "a", "b",
        "Usually we only name who is left out. For hotel rooms I want to type exact amounts.",
        "any", "a", "later", LEAVE, "a", "b",
    ],
    "very-vague": ["b", "any", "any", "any", "any", "any", LEAVE],
    "contradicts-itself": ["a", "c", "a", "b", "a"],
}  # fmt: skip


async def pages(name: str) -> dict[str, str]:
    script = json.loads((HERE / f"{name}.json").read_text())
    ask, typed = Scripted(script["replies"]), iter(TYPED[name])

    def owner(prompt: str) -> str:
        return next(typed)

    def quiet(line: str) -> None:
        pass

    seen = Seen()
    first = await ask_about(script["idea"], ask, SCRIPTED)
    talk = Talk(batches=(first,), answers=answers.answer(first, owner, tell=quiet))
    second = await go_over(talk, ask, seen=seen)
    said = answers.answer(second, owner, talk.answers, quiet)
    draft = await charter.draft(Talk(batches=(first, second), answers=said), ask, seen=seen)
    made = {
        f"{name}-1-questions.txt": answers.page(first),
        f"{name}-2-second-batch.txt": answers.page(second),
        f"{name}-3-charter.txt": charter.page(draft),
    }
    if not any(one.beyond for one in draft.lines):
        # Kept and signed here only to show the next page. In the command, only the owner does it.
        kept = tuple(charter.mark(one, draft) for one in charter.undecided(draft))
        signed = charter.sign(draft.model_copy(update={"kept": kept}))
        made[f"{name}-4-steps.txt"] = steps.page(await steps.cut(signed, ask), signed)
    return made


if __name__ == "__main__":
    for name in TYPED:
        for file, text in asyncio.run(pages(name)).items():
            (HERE / file).write_text(text)
            print(file)
