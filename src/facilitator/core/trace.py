"""The list of all that was signed, with the time and the place. For an idea and for a build.

It is no signature itself. It is there so that the owner notices a signature that isn't theirs.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

TERMINAL = "in the terminal"
PAGE = "on the page"


class Signed(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    at: datetime
    what: str
    where: str


def add(file: Path, what: str, where: str) -> None:
    one = Signed(at=datetime.now().replace(microsecond=0), what=what, where=where)
    with file.open("a") as kept:
        kept.write(one.model_dump_json() + "\n")


def _read(file: Path) -> list[Signed | None]:
    """None for a line that can't be read, for example because the power went while it was written.
    Nothing must stay closed because of that."""
    some = list[Signed | None]()
    for row in file.read_text(errors="replace").splitlines() if file.exists() else []:
        try:
            some.append(Signed.model_validate_json(row))
        except ValidationError:
            some.append(None)
    return some


def told(file: Path) -> list[str]:
    return [
        f"{one.what}: {one.at:%d %B %Y at %H:%M}, {one.where}." if one
        else "A line of this list can't be read."
        for one in _read(file)
    ]  # fmt: skip


def in_short(file: Path) -> str:
    """The same in one line. Empty if there is no list."""
    some = [one for one in _read(file) if one]
    if not some:
        return ""
    places = [f"{sum(one.where == where for one in some)} {where}"
              for where in dict.fromkeys(one.where for one in some)]  # fmt: skip
    first, last = (f"{one.at:%d %B %Y at %H:%M}" for one in (some[0], some[-1]))
    return (
        f"The list of what was signed there goes from {first} to {last}: {' and '.join(places)}. "
        "If that wasn't you, stop here."
    )
