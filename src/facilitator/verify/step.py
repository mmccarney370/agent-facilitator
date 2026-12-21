"""What a step must achieve, as the owner approved it."""

from __future__ import annotations

from dataclasses import dataclass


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

    def brief(self) -> str:
        lines = [self.goal, "", "Requirements:"]
        for item in self.requirements:
            lines.append(f"{item.id}. {item.text}")
            if item.example:
                lines += ["   Example:", *(f"       {line}" for line in item.example.splitlines())]
        return "\n".join(lines)
