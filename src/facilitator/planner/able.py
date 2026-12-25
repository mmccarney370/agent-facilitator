"""What the tool can't build yet, so that the owner hears it at the question and not after signing.

A model says what each answer would need. Words such as "phone" count as a sign of it until the
model says otherwise. The list below is what is true of the tool today, and changes with it.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from facilitator.planner import wording as w
from facilitator.planner.wording import rows_of
from facilitator.verify.reviewer import Ask, NoAnswer

TODAY = (
    "Today it only builds Python programs that run in the terminal of one computer, without the "
    "internet."
)
CANT = {
    "phone": "a phone or a tablet",
    "browser": "a web page",
    "window": "a window of its own on the screen",
    "internet": "the internet while it runs",
    "message": "something that sends messages or reminds you while it is closed",
    "account": "another company's program or account",
    "extra": "something to install besides Python",
    "device": "a camera, a printer or another device",
}
NOTHING = "nothing"
_SIGNS = {
    "phone": r"(?:smart)?phones?|tablets?|apps?|android|iphones?",
    "browser": r"web ?(?:site|page)s?|browsers?",
    "window": r"buttons?|mouse|click\w*",
    "internet": r"internet|online|cloud|sync\w*|upload\w*|download\w*",
    "message": r"e-?mails?|sms|text messages?|remind\w*|notif\w*",
    "device": r"cameras?|microphones?|printers?|scanners?|bluetooth",
}
_SIGN = {key: re.compile(rf"\b(?:{words})\b", re.IGNORECASE) for key, words in _SIGNS.items()}


def sign(text: str) -> str:
    """What the words alone point to, or nothing."""
    return next((key for key, words in _SIGN.items() if words.search(text)), "")


async def beyond(texts: Sequence[str], ask: Ask, seed: int = 0) -> tuple[dict[int, str], bool]:
    """What each text needs that the tool can't build, by its place, and if the model replied."""
    found = {n: key for n, text in enumerate(texts) if (key := sign(text))}
    if not texts:
        return found, True
    listed = "\n".join(
        f"{n}. {'* ' if n - 1 in found else ''}{text}" for n, text in enumerate(texts, 1)
    )
    names = {"type": "string", "enum": [*CANT, NOTHING]}
    form = w.rows("able", things=w.row({"number": w.NUMBER, "needs": names}))
    what = "\n".join(f"- {key}: {words}" for key, words in CANT.items())
    try:
        rows = rows_of(await ask(w.ABLE.format(listed=listed, what=what), form, seed), "things")
    except NoAnswer:
        return found, False
    for row in rows:
        number, needs = (row.get("number"), row.get("needs")) if isinstance(row, dict) else (0, "")
        if not isinstance(number, int) or not 1 <= number <= len(texts):
            continue
        if needs == NOTHING:
            found.pop(number - 1, None)
        elif needs in CANT:
            found[number - 1] = str(needs)
    return found, True
