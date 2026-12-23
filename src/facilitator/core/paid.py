"""One model that is paid by use, for one build: which one, how much it may cost, and its key.

The owner allows it for this build alone. The sum is set once and cannot be raised, so starting
again never gives more money. The key is for the API. A login of a plan is refused, and nothing here
ever looks for one.
"""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from facilitator.workspace.spending import PRICES, Spending

# The two kinds that the Console makes for the API. A login of a plan (oat, ort, sid) and a key that
# manages the organization (admin) are other kinds, and so is anything that we do not know.
_KEY = re.compile(r"sk-ant-(api\d\d|usr)-[A-Za-z0-9_-]{20,}")


def key_path() -> Path:
    home = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(home, "agent-facilitator", "anthropic.key")


def keep_key(text: str) -> Path:
    """Only the owner's account can read the file. No message ever holds any part of the key."""
    text = text.strip()
    if not _KEY.fullmatch(text):
        raise ValueError(
            "this is not a key for the API, which starts with sk-ant-api or sk-ant-usr"
        )
    path = key_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    part = path.with_suffix(".part")
    part.unlink(missing_ok=True)
    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(text)
    part.replace(path)
    return path


def key() -> SecretStr:
    path = key_path()
    try:
        about, text = path.stat(), path.read_text().strip()
    except FileNotFoundError:
        raise ValueError(
            "there is no key yet: run `facilitator key` in your own terminal"
        ) from None
    if about.st_uid != os.getuid() or stat.S_IMODE(about.st_mode) & 0o077:
        raise ValueError(f"others can read {path}: remove that key and make a new one")
    if not _KEY.fullmatch(text):
        raise ValueError(f"{path} does not hold a key for the API")
    return SecretStr(text)


class Paid(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    model: str
    dollars: float = Field(gt=0, le=1000)


def paid(folder: Path) -> Paid | None:
    """What the owner allowed for this build. None: only models on this machine."""
    try:
        return Paid.model_validate_json((folder / "paid.json").read_text())
    except FileNotFoundError:
        return None


def wanted(folder: Path, model: str | None, dollars: float | None) -> Paid | None:
    """What the owner asks for now. It can be repeated, and not changed."""
    before = paid(folder)
    if model is None and dollars is None:
        return before
    if model is None or dollars is None:
        raise ValueError("a paid model needs both: --paid MODEL and --limit DOLLARS")
    if model not in PRICES:
        raise ValueError(f"the price of {model} is not known. Known: {', '.join(PRICES)}")
    asked = Paid(model=model, dollars=dollars)
    if before and before != asked:
        raise ValueError(
            f"this build has {before.model} with a limit of ${before.dollars:.2f}, and that stays"
        )
    return asked


def allow(folder: Path, asked: Paid) -> None:
    """Only after the owner said yes."""
    if paid(folder) is None:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        # The sum first: without it, nothing can be spent.
        if not (folder / "spending.json").exists():
            Spending.create(folder / "spending.json", asked.dollars)
        (folder / "paid.json").write_text(asked.model_dump_json())


def spending(folder: Path) -> Spending:
    found, asked = Spending(folder / "spending.json"), paid(folder)
    if asked is None or found.dollars != asked.dollars:
        raise ValueError("the limit on the disk is not the one that the owner set")
    return found
