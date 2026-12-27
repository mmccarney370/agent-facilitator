"""How a build stands, in the same words for `facilitator status` and for the page."""

from __future__ import annotations

from dataclasses import dataclass

from facilitator.core import modes
from facilitator.core import paid as p
from facilitator.core.build import Build, Status
from facilitator.core.waiting import still_needed


@dataclass(frozen=True)
class Told:
    running: bool
    state: str
    notes: tuple[str, ...]  # What is special about it right now.
    names: str  # About the names of the steps, if they are not simply counted.
    steps: tuple[tuple[str, str, str], ...]  # Id, the first line of its goal, and how it stands.
    last: str
    questions: tuple[str, ...]
    summary: tuple[str, ...]
    allowed: tuple[str, ...]  # The last changes of what it may use.
    files: str


def summary(build: Build, mode: modes.Mode, now: Status | None = None) -> list[str]:
    """What a run leaves behind, in a few lines: built, proven, in doubt, waiting, and the cost."""
    now = now or build.status()
    lines = now.summary.told()
    lines.append(
        f"The agent worked: {now.minutes_today:.0f} minutes today, {now.minutes:.0f} in all"
    )
    if now.running or now.summary.hidden:
        # It could say how long the check of a step took that the owner still has to judge. While
        # it runs, such a step may be in its check right now.
        lines.append(
            "Our checks: you see their time once nothing runs and you have judged every built step"
        )
    else:
        lines.append(f"Our checks: {now.checks_today:.0f} minutes today, {now.checks:.0f} in all")
    if p.paid(build.folder):
        money = p.spending(build.folder)
        lines.append(f"Spent, by our own count: ${money.spent:.2f} of ${money.dollars:.2f}")
    else:
        lines.append("Spent: nothing. No paid model was used.")
    if said := modes.unfinished(mode, now.summary.steps, now.summary.proven, now.summary.hidden):
        lines.append(said)
    return lines


def of(build: Build, mode: modes.Mode) -> Told:
    now, notes, names = build.status(), list[str](), ""
    paused = build.folder / "paused"
    if now.running and paused.exists():
        notes.append(f"Paused by quiet mode: {paused.read_text()}. Nothing is lost.")
    if now.running and now.pressed:
        notes.append(f"You asked it to stop: {now.pressed}")
    if not now.questions and build.answered() and still_needed(build) == []:
        notes.append("You have answered all that it asked, so it can go on.")
    if [id for id, _, _ in now.steps] != [f"S{n}" for n in range(1, len(now.steps) + 1)]:
        names = "The steps, in their order. A step keeps its name for good, so it is no number."
    allowed = []
    for when, change in build.mode_changes()[-3:]:
        was = f"from {change.old} " if change.old else ""
        allowed.append(
            f"What a build may use: set {was}to {change.new} on {when[:10]}, by {change.by}"
        )
    return Told(
        running=now.running,
        state="Running" if now.running else "Not running",
        notes=tuple(notes),
        names=names,
        steps=tuple((id, goal.splitlines()[0], how) for id, goal, how in now.steps),
        last=f"The last run ended: {now.last}" if now.last and not now.running else "",
        questions=tuple(
            f"Waiting for your answer: {one.step}, {one.about} {one.name}" for one in now.questions
        ),
        summary=tuple(summary(build, mode, now)),
        allowed=tuple(allowed),
        files=str(build.work),
    )
