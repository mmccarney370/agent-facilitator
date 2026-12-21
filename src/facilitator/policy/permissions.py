"""A minimal permission policy for the M0 spike.

It judges paths the agent reports about itself, so it is only a second line of defence:
the sandbox is the boundary. Parsed command rules arrive with milestone M3.
"""

from __future__ import annotations

import os.path
from dataclasses import dataclass
from pathlib import PurePosixPath

from facilitator.agents.base import PermissionOutcome, ToolCall


@dataclass(frozen=True)
class EditsWithinRoot:
    """Allows file edits inside `root`, given as the agent sees it. Denies all else."""

    root: str

    def __call__(self, call: ToolCall) -> PermissionOutcome:
        if call.kind != "edit" or not call.paths:
            return "deny"
        return "allow" if all(self._inside(path) for path in call.paths) else "deny"

    def _inside(self, path: str) -> bool:
        # Lexical only: these paths may exist solely inside the container.
        full = PurePosixPath(os.path.normpath(os.path.join(self.root, path)))
        return full.is_relative_to(os.path.normpath(self.root))
