"""Runs the owner's probes on the project's code before and after a change.

A probe states a promise by what the code does, so it holds however the code is arranged, and even
if the owner approved the change that broke it. One that failed before the change is not blamed on
the change. As soon as it passes once, it has to keep passing.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

from facilitator.policy.charter import Probe
from facilitator.verify.evidence import RequirementCheck, run_requirement_checks
from facilitator.workspace.sandbox import Sandbox

Found = tuple[tuple[str, ...], tuple[str, ...]]


async def run_probes(
    probes: Sequence[Probe], before: Path, after: Path, base: Sandbox | None = None
) -> Found:
    """What the change broke, and what was broken already."""
    checks = [RequirementCheck(probe.name, probe.code) for probe in probes]
    old, new = await asyncio.gather(
        *(run_requirement_checks(p, checks, base=base, seconds=60) for p in (before, after))
    )
    broke: list[str] = []
    already: list[str] = []
    for was, now in zip(old, new, strict=True):
        if now.outcome != "passed":
            (broke if was.outcome == "passed" else already).append(f"{now.name}: {now.detail}")
    return tuple(broke), tuple(already)


def prover(
    probes: Sequence[Probe], base: Sandbox | None = None
) -> Callable[[Path, Path], Awaitable[Found]]:
    """For `run_plan`."""
    return lambda before, after: run_probes(probes, before, after, base)
