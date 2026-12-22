"""Which of the project's files the model gets to see."""

from __future__ import annotations

import re
from collections.abc import Mapping

from facilitator.verify.step import Step


def _imports(text: str) -> set[str]:
    names = re.findall(r"^\s*(?:from|import)\s+([\w.]+)", text, re.MULTILINE)
    return {name.replace(".", "/") for name in names}


def relevant(step: Step, files: Mapping[str, str], room: int) -> tuple[dict[str, str], list[str]]:
    """The files to show the model, in at most `room` characters, and those that did not fit.

    First those that the step names, then what these import, then the rest, small ones first.
    """
    brief = step.brief()
    named = [name for name in files if name in brief]
    near = {module for name in named for module in _imports(files[name])}

    def order(name: str) -> tuple[int, int, str]:
        path = name.removesuffix(".py").removesuffix("/__init__")
        rank = 0 if name in named else 1 if any(one.endswith(path) for one in near) else 2
        return rank, len(files[name]), name

    shown, left = dict[str, str](), []
    for name in sorted(files, key=order):
        if len(files[name]) <= room:
            shown[name] = files[name]
            room -= len(files[name])
        else:
            left.append(name)
    return {name: shown[name] for name in files if name in shown}, left
