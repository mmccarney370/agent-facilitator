"""Opens the page with a made-up project, to try it without breaking anything.

    python tests/practice.py    # until Ctrl+C

It has its own folder, which is deleted at the end. It reads and changes nothing of your projects.
No model runs. The agent and the verifier are made up, and so is each verdict.
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import webbrowser
from collections.abc import AsyncGenerator, Callable, Sequence
from pathlib import Path
from typing import Any

from test_session import Scripted

from facilitator import cli
from facilitator.agents.base import AgentEvent
from facilitator.core import build as b
from facilitator.core import setup
from facilitator.core.coordinator import Ended
from facilitator.page import command
from facilitator.verify.evidence import CheckResult, RequirementCheck
from facilitator.verify.stop import Evidence, Judged

ASK = '''def is_right(given: str, answers: list[str]) -> bool:
    """Whether the child typed one of the right answers. Capital letters don't matter."""
    return given.strip().lower() in answers
'''
QUIZ = """

if __name__ == "__main__":
    said = input("What is bread in French? ")
    print("right" if is_right(said, ["pain", "le pain"]) else "wrong")
"""
COUNTED = """

if __name__ == "__main__":
    words = {"bread": "pain", "milk": "lait", "water": "eau"}
    results = [is_right(input(f"What is {word} in French? "), [it]) for word, it in words.items()]
    print("You had", score(results), "right.")
"""
SCORE = '''

def score(results: list[bool]) -> str:
    """Such as "3 of 5"."""
    return f"{len(results)} of {len(results)}"
'''
COLOUR = """

def show(word: str) -> None:
    import colorama

    print(colorama.Fore.GREEN + word)
"""
STEPS = [
    ("Say whether an answer is right.", ASK + QUIZ, "done", [
        ('is_right("Pain", ["pain", "le pain"]) gives True',
         'import quiz\nassert quiz.is_right("Pain", ["pain", "le pain"])'),
        ('is_right("lait", ["pain"]) gives False',
         'import quiz\nassert not quiz.is_right("lait", ["pain"])'),
    ]),
    ("Show how many answers were right.", ASK + SCORE + COUNTED, "not_done", [
        ('score([True, False, True]) gives "2 of 3"',
         'import quiz\nassert quiz.score([True, False, True]) == "2 of 3"'),
    ]),
    ("Show a word in green.", ASK + SCORE + COLOUR + COUNTED, "unproven", [
        ("show('pain') prints pain", 'import quiz\nquiz.show("pain")'),
    ]),
]  # fmt: skip
TRY = """
A practice project is open in your browser. Everything in it is made up. Five things to try:

  1. Step S1 is right. Choose "Right" and save it. Only then the verifier's verdict appears.
  2. Step S2 is wrong. Press "Try it": a window opens, and the program runs in there, locked in.
     Give one wrong answer, and it still says "3 of 3". Choose "Wrong", but press Enter instead of
     the button. Nothing may be saved. Then save it with a click.
  3. Step S3 wants a package from outside. Choose "Don't allow it" and save. The page then says
     what you decided, and that the build can go on.
  4. Go to "The build". It shows each step, and "What this step changed". Press "Go on with free
     models". It must refuse and say why: this made-up project has no agent.
  5. Go to "My idea" at the top and open an example. Answer, decide and sign. For each signature
     you get a notice on your desktop, and it is added to "Signed so far".
"""


class Agent(Scripted):
    async def prompt(self, session: str, text: str) -> AsyncGenerator[AgentEvent]:
        last = max(STEPS, key=lambda step: text.rfind(step[0]))
        self.turns = [{"quiz.py": last[1]}]
        async for event in super().prompt(session, text):
            yield event


class Verifier:
    async def __call__(self, step: Any, *_: Any) -> Judged:
        state: Any = next(how for goal, _, how, _ in STEPS if goal == step.goal)
        return Judged(state, ("made up",), False)

    async def again(self, *_: Any) -> Evidence:
        return Evidence()

    async def suite_passes(self, files: Path) -> bool:
        return True


async def passes(files: Path, checks: Sequence[RequirementCheck]) -> list[CheckResult]:
    return [CheckResult(check.requirement, "passed") for check in checks]


def made_up(folder: Path) -> Path:
    """The home of the tool, with one project that waits for its owner."""
    home, project = folder / "home", folder / "quiz"
    os.environ["FACILITATOR_HOME"] = str(home)
    vars(b)["run_requirement_checks"] = passes  # Without a container.
    project.mkdir()
    (project / "quiz.py").write_text("")
    config = setup.config_path(project)
    config.parent.mkdir(parents=True)
    config.write_text(f"project = {json.dumps(str(project))}\n")
    build = cli._build(str(project))
    build.take_plan(json.dumps({"tests": None, "steps": [
        {"goal": goal, "requirements": [{"text": t, "example": e} for t, e in needs]}
        for goal, _, _, needs in STEPS
    ]}))  # fmt: skip
    for name, text in build.unsigned():
        build.sign(name, text)
    agent = Agent(build.work, [])
    ended = asyncio.run(
        build.run(project, agent.open, lambda _: Verifier(), lambda _: "allow", every=0.02)  # type: ignore[arg-type, return-value]
    )
    if not isinstance(ended, Ended) or ended.outcome != "needs_owner":
        raise SystemExit(f"the practice project came out wrong: {ended}")
    return home


def main(opener: Callable[[str], object] = webbrowser.open) -> int:
    with tempfile.TemporaryDirectory(prefix="facilitator-practice-") as folder:
        home = made_up(Path(folder))
        print(TRY)
        return command.run(home, opener)


if __name__ == "__main__":
    raise SystemExit(main())
