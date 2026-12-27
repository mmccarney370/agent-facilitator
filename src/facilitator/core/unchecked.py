"""Finished work that waits for its check, kept so that no cut-off throws it away.

A check can take much longer than the work itself. Whoever stops in the middle of one, or runs out
of the time for it, goes on with the check and not with the agent. It only counts for the very same
step, in the version that the owner signed, on top of the same commit.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from pydantic import TypeAdapter

from facilitator.agents.turn import StoppedBy
from facilitator.core.control import replace_text
from facilitator.verify.step import Step, digest
from facilitator.workspace.snapshots import replace_contents


@dataclass(frozen=True)
class Seen:
    """What counts of a turn of the agent once it is over."""

    stopped_by: StoppedBy
    ended: str
    gone: bool  # The agent was killed, or crashed.
    claims_done: bool
    question: str  # What it says that it needs the owner for.
    tried: tuple[str, ...]  # What only the owner may run.
    refused: tuple[str, ...]
    seconds: float

    @property
    def own(self) -> bool:
        """It stopped by itself. Work that was cut off is not finished."""
        return self.stopped_by == "agent" and not self.gone


@dataclass(frozen=True)
class _About:
    step: str
    text: str
    commit: str
    told: str
    seen: Seen


class Unchecked:
    def __init__(self, folder: Path) -> None:
        self._files, self._about = folder / "files", folder / "about.json"

    def keep(self, files: Path, step: Step, commit: str, told: str, seen: Seen) -> None:
        self.drop()
        replace_contents(files, self._files)
        about = _About(step.id, digest(step.text()), commit, told, seen)
        # Written last. Without it the files count for nothing.
        replace_text(self._about, json.dumps(asdict(about)))

    def put_back(self, step: Step, commit: str, work: Path) -> tuple[str, Seen] | None:
        """Puts the files into `work`, and gives what the agent was told and what was seen of it.
        Nothing happens if nothing waits, or if it was for something else."""
        if not self._about.exists():
            return None
        about = TypeAdapter(_About).validate_json(self._about.read_text())
        if (about.step, about.text, about.commit) != (step.id, digest(step.text()), commit):
            self.drop()
            return None
        replace_contents(self._files, work)
        return about.told, about.seen

    def drop(self) -> None:
        self._about.unlink(missing_ok=True)
        shutil.rmtree(self._files, ignore_errors=True)
