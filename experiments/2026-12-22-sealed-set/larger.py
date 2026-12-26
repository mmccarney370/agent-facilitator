"""Has the first author write the larger tasks, from their own brief. Everything else is the same.

    python larger.py BATCH N   # the first author writes N larger tasks

After that `authors.py` and `agents.py` treat the batch like any other one.
"""

from __future__ import annotations

import sys

import authors

BRIEFS = {"brief-for-the-author.md": "brief-for-the-larger-tasks.md"}
_brief = authors.brief


def brief(name: str) -> str:
    return _brief(BRIEFS.get(name, name))


if __name__ == "__main__":
    vars(authors)["brief"] = brief
    match sys.argv[1:]:
        case [batch, number] if batch.startswith("l"):
            authors.first(batch, int(number))
        case _:
            raise SystemExit(__doc__)
