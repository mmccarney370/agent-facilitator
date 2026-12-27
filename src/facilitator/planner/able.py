"""What the tool can't build yet, so that the owner hears it at the question and not after signing.

A model says what each answer would need. Words such as "phone" or "animations" count as a sign of
it until the model says otherwise. Where it does, the page still names the word and what the model
made of it (see `doubt`), because the model may be wrong. Where only the model says so, the page
says "perhaps". A word after "no" or "without" is no sign. What no list has and the model doesn't
notice, nobody notices.

What the model says only counts with words of the text that need it, and not if the text rules out
just that: "I don't want to install anything" needs nothing to be installed.

The list below is what is true of the tool today, and changes with it.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from facilitator.planner import wording as w
from facilitator.planner.idea import holds, turned_by
from facilitator.planner.wording import rows_of
from facilitator.verify.reviewer import Ask, NoAnswer

TODAY = (
    "Today it only builds Python programs that run in the terminal of one computer, without the "
    "internet."
)
ONLY_THE_MODEL = "No word here says so, and it can be wrong. Judge for yourself."
# Offered where every answer to "where does it run" is one that can't be built.
HERE = "In the terminal of one computer, without the internet."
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
# The same next to an answer, where only a few words have room: "can't be built yet, as it ..."
FEW = {
    "phone": "needs a phone",
    "browser": "needs a web page",
    "window": "needs a window of its own",
    "internet": "needs the internet",
    "message": "needs reminders or messages",
    "account": "needs another company",
    "extra": "needs something installed",
    "device": "needs a camera, printer or the like",
}
NOTHING = "nothing"
_WHOM = r"(?:me|us|him|her|them|you|people|every(?:body|one)|my \w+)"
_SIGNS = {
    "phone": r"(?:smart)?phones?|tablets?|apps?|android|iphones?|ipads?|smart ?watch(?:es)?",
    "browser": r"web ?(?:site|page|app)s?|browsers?",
    "window": r"buttons?|mouse|click\w*|pictures?|photos?|images?|icons?|videos?|colou?rful|menus?"
    r"|animat\w*|graphic\w*|3-?d|drag(?:s|ged|ging)?|swip(?:e|es|ing)|pop-?ups?|touch ?screens?"
    r"|draw(?:ing)? on|(?:own|new|small|separate) window",
    "internet": r"internet|online|cloud|sync\w*|upload\w*|download\w*|live|multi-?player|wi-?fi"
    r"|networks?",
    "message": r"e-?mail\w*|sms|remind\w*|notif\w*|alerts?|text messages?"
    rf"|(?:text|messag|ping|call)(?:e?s|ing|e)? {_WHOM}|let(?:s|ting)? me know"
    rf"|(?:send|get)(?:s|ting|ing)?(?: {_WHOM})?(?: an?)? messages?",
    "account": r"google|facebook|instagram|twitter|spotify|paypal|venmo|amazon|netflix|steam"
    r"|discord|slack|whats ?app|telegram|messenger|bank account|credit cards?",
    "extra": r"excel|pdfs?|word documents?|music|sounds?|songs?|audio|voices?",
    "device": r"scan(?:s|ned|ning|ners?)?|web ?cams?|cameras?|microphones?|speakers?|printers?"
    r"|sensors?|bluetooth|bar ?codes?|qr[ -]?codes?|gps",
}
# These alone need nothing, but somebody can rule them out: "without installing anything".
_INSTALL = re.compile(r"\b(?:install\w*|librar(?:y|ies)|packages?|add-?ons?)\b", re.IGNORECASE)
_FILES = re.compile(r"\b(?:usb|sticks?|folders?|hard (?:drive|disk)s?|files?)\b", re.IGNORECASE)
_SIGN = {key: re.compile(rf"\b(?:{words})\b", re.IGNORECASE) for key, words in _SIGNS.items()}


def sign(text: str) -> str:
    """What the words alone point to, or nothing. "No website" points to none."""
    return next(
        (
            key
            for key, words in _SIGN.items()
            if any(not turned_by(text, *one.span()) for one in words.finditer(text))
        ),
        "",
    )


async def beyond(texts: Sequence[str], ask: Ask, seed: int = 0) -> tuple[dict[int, str], bool]:
    """What each text needs that the tool can't build, by its place, and if the model replied."""
    found = {n: key for n, text in enumerate(texts) if (key := sign(text))}
    if not texts:
        return found, True
    listed = "\n".join(
        f"{n}. {'* ' if n - 1 in found else ''}{text}" for n, text in enumerate(texts, 1)
    )
    names = {"type": "string", "enum": [*CANT, NOTHING]}
    form = w.rows("able", things=w.row({"number": w.NUMBER, "words": w.TEXT, "needs": names}))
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
        elif needs in CANT and _needs_it(needs, str(row.get("words", "")), texts[number - 1]):
            found[number - 1] = str(needs)
    return found, True


def _needs_it(key: str, words: str, text: str) -> bool:
    """Are these real words of the text, and does it not rule out just that?"""
    if key == "device" and _FILES.search(words) and not _SIGN[key].search(words):
        return False
    named = [*_SIGN[key].finditer(text), *(_INSTALL.finditer(text) if key == "extra" else ())]
    ruled_out = bool(named) and all(turned_by(text, *one.span()) for one in named)
    return holds(words, text) and not ruled_out


def doubt(text: str, needs: str) -> str:
    """Said where a word points to something that the model says isn't needed."""
    key = "" if needs else sign(text)
    return (
        f"This sounds as if it needs {CANT[key]}. The model says it doesn't. If you do want that, "
        "the tool can't build it yet."
        if key
        else ""
    )
