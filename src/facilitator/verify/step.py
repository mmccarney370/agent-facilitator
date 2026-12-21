"""What a step must achieve, as the owner approved it."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Requirement:
    id: str
    text: str
    # Already true, and must stay true. A fair check of it passes before the work.
    unchanged: bool = False


@dataclass(frozen=True)
class Step:
    goal: str
    requirements: tuple[Requirement, ...]

    def brief(self) -> str:
        lines = [f"{item.id}. {item.text}" for item in self.requirements]
        return "\n".join([self.goal, "", "Requirements:", *lines])
