"""What a step must achieve, as the owner approved it."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Requirement:
    id: str
    text: str
    # Already true, and must stay true. A fair check of it passes before the work.
    unchanged: bool = False
    # A few lines of Python that the owner approved. They show how the code is called, and must
    # pass.
    example: str = ""


@dataclass(frozen=True)
class Step:
    goal: str
    requirements: tuple[Requirement, ...]
    # Areas of the project's charter that the owner lets this step change.
    approved: tuple[str, ...] = ()
    # What the owner's decisions and the commits call it.
    id: str = ""

    def text(self) -> str:
        """Everything the owner approves, with the requirements and their examples."""
        return json.dumps(asdict(self), sort_keys=True)

    def brief(self) -> str:
        lines = [self.goal, "", "Requirements:"]
        for item in self.requirements:
            lines.append(f"{item.id}. {item.text}")
            if item.example:
                lines += ["   Example:", *(f"       {line}" for line in item.example.splitlines())]
        return "\n".join(lines)


def named(plan: Sequence[Step]) -> dict[str, Step]:
    """The steps by id. Those without one are numbered."""
    steps = [replace(step, id=step.id or f"S{number}") for number, step in enumerate(plan, 1)]
    found = {step.id: step for step in steps}
    if len(found) != len(steps):
        raise ValueError("two steps have the same id")
    return found
