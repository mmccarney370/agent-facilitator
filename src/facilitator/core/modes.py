"""The cost mode of a project: what a build may use, and what it may never use.

Plain code decides it, outside the container. No model and no agent is asked, and none can change
it: the mode lives in the tool's own folder, which no agent is given.

Only "free only" is built in full. It has three locks, and each holds without the others:

1. The choice. A paid model is refused before the first question (`refuse` here).
2. The proxy. It passes requests to a model server on this machine only, for one model that runs
   here, and it refuses to start with a spending limit (`CredentialProxy.free`).
3. The key. In this mode no key of a provider is read from the disk or handed to anything.

"Free" has three kinds, and this mode uses the first alone:

- a model on this machine;
- a free tier in the cloud, which may keep the code or train on it and so needs a permission of its
  own. Not built;
- a plan that the owner already pays for. Not used, until its provider allows that in writing.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, get_args

Mode = Literal["free only", "balanced", "best quality"]
MODES: tuple[Mode, ...] = get_args(Mode)
FREE: Mode = "free only"

# Shown side by side at the first start. Where nothing is measured, it says so and guesses nothing.
TOLD: dict[Mode, tuple[str, str]] = {
    "free only": (
        "Costs nothing. Only models on this machine are used, and no code leaves it. A paid model "
        "is never used, not even after a failure: the tool then says so and asks you.",
        "Quality: what your own models can do. For building it is not measured on this machine.",
    ),
    "balanced": (
        "Costs up to your limit. Free models for easy steps where they are proven close to the "
        "best one, and the best one for hard or risky steps.",
        "Quality: no free model is proven close enough yet, so today a paid model does every "
        "step, as in best quality.",
    ),
    "best quality": (
        "Costs up to your limit. The code is sent to the provider.",
        "Quality: the best measured model for each task. Nothing is measured yet, so today the "
        "one paid model that you name does every step.",
    ),
}


class NotFree(ValueError):
    """Something would cost money or leave this machine, and the project is free only."""


def of(config: Mapping[str, object]) -> Mode:
    """The mode of a saved project. Whatever is missing, unknown or half allowed is free only."""
    models = config.get("models")
    if not isinstance(models, dict):
        return FREE
    cost = models.get("cost")
    if cost in MODES and cost != FREE and models.get("allow_cloud") is True:
        mode: Mode = cost
        return mode
    return FREE


def refuse(mode: Mode, *, paid: bool) -> None:
    """The first lock. `paid`: a paid model is asked for now, or was allowed for this build."""
    if mode == FREE and paid:
        raise NotFree(
            "This project is free only, so no paid model is used, not even one that was allowed "
            "before. Nothing was started and no key was read. To change the mode, run "
            "`facilitator setup --allow-cloud` for it."
        )


def unfinished(mode: Mode, steps: int, proven: int, hidden: int = 0) -> str:
    """What a free build says of the steps that no free model got proven. Never "finished".

    `hidden`: steps whose verdict the owner has not judged yet. Their number is given, and not how
    many of them the verifier let pass, since that would give the verdicts away.
    """
    if mode != FREE or proven >= steps:
        return ""
    paid = "No paid model was used, and none will be unless you change the mode"
    if hidden:
        return (
            f"Free only: {proven} of {steps} steps are proven so far, and {hidden} wait for your "
            f"judgement (facilitator judge). Nothing else counts as finished. {paid}."
        )
    return (
        f"Free only: {steps - proven} of {steps} steps are not proven, so they are not finished. "
        f"{paid}. You can try again, give a step to a stronger local model, or change the mode "
        "in `facilitator setup --allow-cloud`."
    )
