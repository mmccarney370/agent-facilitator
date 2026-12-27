"""Writes the pages of the scripted ideas, with made-up answers. No model is asked. The tests in
code really run, in the container.

python experiments/2026-12-25-planner/show.py
"""

from __future__ import annotations

import asyncio
import json
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from facilitator.planner import answers, charter, command, desk, examples, screen, steps
from facilitator.planner.gaps import Seen
from facilitator.planner.questions import SCRIPTED, Batch, ask_about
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
    "contradicts-itself": ["a", "c", "a", "a", "b"],
}  # fmt: skip


def opened(batch: Batch) -> str:
    """What the owner reads, and below it all that "all details" opens."""
    read, more = screen.as_text(screen.screen(batch)), answers.page(batch)
    many = f"The owner reads the {screen.words(read)} words above. All details have"
    return f"{read}\n{'=' * 92}\n{many} {screen.words(more)}:\n{'=' * 92}\n\n{more}"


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
        f"{name}-1-questions.txt": opened(first),
        f"{name}-2-second-batch.txt": opened(second),
        f"{name}-3-charter.txt": charter.page(draft),
    }
    if not any(one.beyond for one in draft.lines):
        # Kept and signed here only to show the next page. In the command, only the owner does it.
        kept = tuple(charter.mark(one, draft) for one in charter.undecided(draft))
        signed = charter.sign(draft.model_copy(update={"kept": kept}))
        made[f"{name}-4-steps.txt"] = steps.page(await steps.cut(signed, ask), signed)
    return made


def coded(name: str) -> str:
    """The tests in code, after the question that was left open is answered and all is signed."""
    script = HERE / f"{name}.json"
    keep, sign = (f"keep {n}" for n in range(1, 5)), (f"sign {n}" for n in range(1, 8))
    typed = iter([*TYPED[name], *keep, "sign", "answer 6", "a", "sign", *sign, "stop"])
    with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
        command.run(script, Path(folder), lambda _: next(typed))
        at = desk.look(desk.draft_path(Path(folder, "ideas", f"scripted-{name}.json")))
    return examples.page(at.tests, at.steps) + "\n" + examples.as_code(at.tests)


if __name__ == "__main__":
    for name in TYPED:
        for file, text in asyncio.run(pages(name)).items():
            (HERE / file).write_text(text)
            print(file)
    (HERE / "shared-costs-5-tests.txt").write_text(coded("shared-costs"))
    print("shared-costs-5-tests.txt")
