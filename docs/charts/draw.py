"""Draws decision.mmd as an indented tree, narrow enough to read on a phone.

    python docs/charts/draw.py

GitHub's phone app shows Mermaid as raw code, and Mermaid's own drawing of this tree is too wide for
a small screen. The words come from the Mermaid source, so the two cannot differ. The picture has a
background of its own, so it reads the same in light and dark.
"""

from __future__ import annotations

import re
from html import escape
from pathlib import Path

HERE = Path(__file__).parent
WIDTH, FONT = 520, 16
# How wide each character is taken to be. Generous, because every device has its own font.
CHAR = 8.1
BLUE, AMBER, RED = ("#e3edfb", "#2f6cb3"), ("#fdf0d5", "#b7791f"), ("#fde4e1", "#c0392b")
GREEN, GREY = ("#dff3e4", "#2e7d4f"), ("#eef1f5", "#5b6b7f")


def read(source: str) -> tuple[dict[str, str], list[tuple[str, str, str]]]:
    """The words in each box, and the arrows between them: from, words, to."""
    words = {
        id: text.replace("<br/>", " ") for id, text in re.findall(r'(\w+)[\[({]+"([^"]+)"', source)
    }
    plain = re.sub(r'(\w+)[\[({]+"[^"]+"[\])}]+', r"\1", source)
    arrows = re.findall(r"^\s*(\w+)\s*-->(?:\|([^|]+)\|)?\s*(\w+)\s*$", plain, re.MULTILINE)
    return words, [(a, label, b) for a, label, b in arrows]


def colour(text: str, last: bool) -> tuple[str, str]:
    if not last:
        return GREY
    starts = {"Ask you": AMBER, "Stop": RED, "Commit": GREEN}
    return next((c for start, c in starts.items() if text.startswith(start)), BLUE)


def draw(source: str) -> str:
    words, arrows = read(source)
    parts: list[str] = []
    y = 16.0

    def box(x: float, width: float, text: str, last: bool, bold: bool = False) -> float:
        """Draw a box at the present height, and give the height of its middle."""
        fill, edge = colour(text, last)
        weight = ' font-weight="600"' if bold else ""
        parts.append(
            f'<rect x="{x:g}" y="{y:g}" width="{width:g}" height="34" rx="{17 if last else 6}" '
            f'fill="{fill}" stroke="{edge}" stroke-width="1.5"/>'
            f'<text x="{x + width / 2:g}" y="{y + 22:g}" text-anchor="middle"{weight}>'
            f"{escape(text)}</text>"
        )
        return y + 17

    def line(path: str) -> None:
        parts.append(f'<path d="{path}" fill="none" stroke="#5b6b7f" stroke-width="1.5"/>')

    def branch(spine: float, top: float, label: str, id: str) -> tuple[float, float]:
        """An arrow from a line on the left to a box, with its words on the way."""
        text = words[id]
        x = spine + 22 + (len(label) * CHAR * 0.92 + 18 if label else 0)
        last = not any(a == id for a, _, _ in arrows)
        middle = box(x, len(text) * CHAR + 26, text, last, bold=not last)
        line(f"M{spine:g} {top:g} V{middle:g} H{spine + 18:g}")
        if label:
            parts.append(
                f'<text x="{spine + 28:g}" y="{middle + 5:g}" fill="#44546a">{label}</text>'
            )
        return x, middle

    root = arrows[0][0]
    question = arrows[0][2]
    sentences = re.split(r"(?<=\.) ", words[root])
    tall = 12 + 22 * len(sentences)
    parts.append(
        f'<rect x="16" y="{y:g}" width="{WIDTH - 32}" height="{tall}" rx="6" '
        f'fill="{GREY[0]}" stroke="{GREY[1]}" stroke-width="1.5"/>'
    )
    for sentence in sentences:
        y += 22
        parts.append(
            f'<text x="{WIDTH / 2:g}" y="{y:g}" text-anchor="middle">{escape(sentence)}</text>'
        )
    y += 26
    line(f"M{WIDTH / 2:g} {y - 14:g} V{y:g}")
    box(16, WIDTH - 32, words[question], False, bold=True)
    top = y + 34
    y += 50
    for _, label, state in [one for one in arrows if one[0] == question]:
        branch(30, top, label, state)
        below = y + 34
        y += 44
        for _, why, leaf in [one for one in arrows if one[0] == state]:
            branch(70, below, why, leaf)
            y += 42
        y += 10
    height = y + 2
    names = "-apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height:g}" '
        f'width="{WIDTH}" height="{height:g}" role="img" font-family="{names}" '
        f'font-size="{FONT}" fill="#14213d">\n'
        "<title>What happens when the agent stops</title>\n"
        f'<rect width="{WIDTH}" height="{height:g}" rx="10" fill="#ffffff"/>\n'
        + "\n".join(parts)
        + "\n</svg>\n"
    )


if __name__ == "__main__":
    (HERE / "decision.svg").write_text(draw((HERE / "decision.mmd").read_text()))
