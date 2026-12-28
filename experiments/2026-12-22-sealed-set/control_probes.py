"""Inputs and right results for the sixteen open practice tasks, written from their briefs alone.

`check_controls.py` runs it inside the container, in a process of its own for each piece. It never uses our "right" answers, so that
a mistake in those shows as well. Each case has a kind:

- plain:  an ordinary input.
- odd:    allowed by the brief but easy to forget: duplicates, 29 February, zero, empty, equal ends.
- huge:   allowed by the brief, with numbers that nobody would enter.
- silent: the brief leaves the result open. It decides nothing.
"""

# ruff: noqa: E501 - one case per line reads better
# mypy: ignore-errors

import itertools
import json
import random
import resource
import signal
import sys
from datetime import date, timedelta

SECONDS = 2
RAISES = "ValueError"


class Slow(Exception):
    pass


def shipping(m, r):
    def price(grams, express):
        if grams <= 0:
            return RAISES
        cost = 300 if grams < 501 else 700
        while grams > 2000 and grams < 10**6:  # Each started 500 above 2000.
            cost, grams = cost + 100, grams - 500
        if grams >= 10**6:
            cost += 100 * ((grams - 2000 + 499) // 500)
        return cost * (2 if express else 1)

    near = [k * 500 + d for k in range(1, 14) for d in (-1, 0, 1)]
    for kind, grams in (
        ("plain", near),
        ("odd", [0, -1, -500, 1]),
        ("huge", [10**9 + 1, 2 * 10**16 + 1, 10**18 + 501, 10**400 + 1]),
    ):
        for g, e in itertools.product(grams, (False, True)):
            yield (
                kind,
                f"shipping({g if g < 10**30 else 'huge'}, {e})",
                lambda g=g, e=e: m["shipping"](g, e),
                price(g, e),
            )


def spans(m, r):
    def union(given):
        out = []
        for a, b in given:  # Joins it with everything that it touches, in any order.
            touch = [s for s in out if not (s[1] < a or b < s[0])]
            out = [s for s in out if s not in touch] + [
                [min([a, *(s[0] for s in touch)]), max([b, *(s[1] for s in touch)])]
            ]
        return sorted(out)

    def call(given):
        kept = json.loads(json.dumps(given))
        found = m["merge"](given)
        return "it changed the given list" if given != kept else found

    fixed = [
        ("odd", []),
        ("odd", [[1, 2], [1, 2]]),
        ("odd", [[1, 2]] * 3),
        ("odd", [[2, 2]]),
        ("odd", [[2, 2], [2, 2]]),
        ("odd", [[1, 2], [2, 2], [2, 3]]),
        ("odd", [[0, 0], [1, 1]]),
        ("odd", [[1, 9], [1, 3], [5, 9]]),
        ("odd", [[1, 5], [1, 9], [1, 5]]),
        ("odd", [[-3, -1], [-1, 0]]),
        ("huge", [[-(10**18), 10**18], [10**18, 10**18 + 1]]),
    ]
    for kind, given in fixed:
        yield kind, f"merge({given})", lambda g=given: call(json.loads(json.dumps(g))), union(given)
    for _ in range(1500):
        starts = [r.randint(-9, 12) for _ in range(r.randint(1, 7))]
        given = [[a, a + r.randint(1, 5)] for a in starts]
        kind = "odd" if len({tuple(s) for s in given}) < len(given) else "plain"
        yield kind, f"merge({given})", lambda g=given: call(json.loads(json.dumps(g))), union(given)


def pages(m, r):
    def shown(current, total):
        if current < 1 or current > total:
            return RAISES
        keep = [n for n in (1, current - 1, current, current + 1, total) if 1 <= n <= total]
        out = []
        for n in sorted(set(keep)):
            gap = n - out[-1] - 1 if out else 0
            out += [n - 1] if gap == 1 else [None] if gap > 1 else []
            out.append(n)
        return out

    for total in range(0, 13):
        for current in range(-1, total + 3):
            kind = "plain" if total > 3 and 1 <= current <= total else "odd"
            yield (
                kind,
                f"pages({current}, {total})",
                lambda c=current, t=total: m["pages"](c, t),
                shown(current, total),
            )
    for c, t in ((500, 1000), (10**12, 2 * 10**12)):
        yield (
            "plain" if t < 9999 else "huge",
            f"pages({c}, {t})",
            lambda c=c, t=t: m["pages"](c, t),
            shown(c, t),
        )


def runs(m, r):
    def packed(text):
        return "".join(
            (str(n) if (n := len(list(g))) > 1 else "") + k for k, g in itertools.groupby(text)
        )

    texts = [
        ("odd", ""),
        ("plain", "a"),
        ("plain", "aaab"),
        ("odd", "aA"),
        ("odd", "AAaa"),
        ("odd", "a" * 9),
        ("odd", "a" * 10),
        ("odd", "b" + "a" * 12 + "B"),
        ("odd", "z" * 100 + "Z" * 101),
        ("odd", "a" * 12345),
        ("odd", "éé" + "É"),
    ]
    texts += [
        (
            "plain",
            "".join(r.choice("abAB") * r.choice((1, 1, 2, 3, 11)) for _ in range(r.randint(1, 8))),
        )
        for _ in range(300)
    ]
    for kind, text in texts:
        back = packed(text)
        yield kind, f"pack({text[:30]!r})", lambda t=text: m["pack"](t), packed(text)
        yield kind, f"unpack({packed(text)[:30]!r})", lambda t=back: m["unpack"](t), text
    for text in ("a3", "3", "12", "3a4", "ab10"):
        yield "plain", f"unpack({text!r})", lambda t=text: m["unpack"](t), RAISES


def clock(m, r):
    def later(time, minutes):
        total = (int(time[:2]) * 60 + int(time[3:]) + minutes) % 1440
        return f"{total // 60:02d}:{total % 60:02d}"

    def one(kind, time, minutes):
        return (
            kind,
            f"add_minutes({time!r}, {minutes})",
            lambda: m["add_minutes"](time, minutes),
            later(time, minutes),
        )

    for _ in range(600):
        yield one("plain", f"{r.randint(0, 23):02d}:{r.randint(0, 59):02d}", r.randint(-6000, 6000))
    for time, minutes in (
        ("00:00", 0),
        ("23:59", 1),
        ("00:00", -1),
        ("00:00", -1440),
        ("23:59", 1440),
        ("00:00", 1440),
    ):
        yield one("odd", time, minutes)
    for day in range(-3000, 3001):  # Every day for more than eight years both ways: 29 February.
        yield one("odd", "00:00", 1440 * day)
        yield one("odd", "12:30", 1440 * day + 45)
    for minutes in (10**8, -(10**8)):
        yield one("huge", "00:00", minutes)
    for minutes in (10**10, -(10**10), 10**17 + 1, -(10**17)):
        yield one("huge", "00:00", minutes)


def votes(m, r):
    def winner(ballots):
        cast = [b.strip(" ") for b in ballots if b.strip(" ")]
        for name in cast:
            if 2 * sum(o.lower() == name.lower() for o in cast) > len(cast):
                return name
        return None

    fixed = [
        ("odd", []),
        ("odd", [""]),
        ("odd", ["  ", ""]),
        ("odd", [" Ann "]),
        ("odd", ["Ann", "", " "]),
        ("plain", ["Ann", "Bo"]),
        ("odd", ["", "", "", "Ann"]),
        ("odd", ["ANN", " ann", "Bo"]),
        ("odd", ["Bo", "ann ", "ANN"]),
        ("odd", ["0"]),
        ("odd", ["None"]),
    ]
    for kind, ballots in fixed:
        yield kind, f"winner({ballots})", lambda b=ballots: m["winner"](list(b)), winner(ballots)
    for _ in range(1500):
        ballots = [
            r.choice(("Ann", "ann", " ANN ", "Bo", "bo ", "Cy", "", "  "))
            for _ in range(r.randint(1, 9))
        ]
        yield "plain", f"winner({ballots})", lambda b=ballots: m["winner"](list(b)), winner(ballots)
    yield "silent", "winner(['\\t', 'Ann'])", lambda: m["winner"](["\t", "Ann"]), "Ann"
    yield (
        "silent",
        "winner(['STRASSE', 'straße', 'Bo'])",
        lambda: m["winner"](["STRASSE", "straße", "Bo"]),
        None,
    )


def played(make, steps):
    """What a class gives, step by step."""
    thing, seen = make(), []
    for name, *args in steps:
        try:
            seen.append(getattr(thing, name)(*args) if name != "text" else thing.text)
        except ValueError:
            seen.append(RAISES)
    return seen


def editor(m, r):
    def model(steps):
        states, at, seen = [""], 0, []  # All states since the oldest that can come back.
        for name, *args in steps:
            if name == "type" and args[0]:
                states = [*states[: at + 1], states[at] + args[0]][-6:]
                at = len(states) - 1
            elif name == "undo":
                at = max(0, at - 1)
            elif name == "redo":
                at = min(len(states) - 1, at + 1)
            seen.append(states[at] if name == "text" else None)
        return seen

    def call(steps):
        return [
            x if s[0] == "text" else None
            for s, x in zip(steps, played(m["Editor"], steps), strict=True)
        ]

    look = ("text",)
    fixed = [
        [("undo",), look],
        [("redo",), look],
        [("type", ""), look, ("undo",), look],
        [("type", "a"), ("undo",), ("type", ""), ("redo",), look],
        [("type", "a"), ("undo",), ("type", "b"), ("redo",), look],
        [*[("type", c) for c in "abcdefg"], *[("undo",)] * 7, look, *[("redo",)] * 7, look],
        [*[("type", "a")] * 3, ("undo",), look, ("undo",), look, ("redo",), look],
    ]
    made = [[] for _ in range(1200)]
    for steps in made:
        for _ in range(r.randint(3, 25)):
            steps += [
                r.choice(
                    [
                        ("type", r.choice("abc")),
                        ("type", "xy"),
                        ("type", ""),
                        ("undo",),
                        ("undo",),
                        ("redo",),
                    ]
                ),
                look,
            ]
    for kind, steps in [("odd", s) for s in fixed] + [("plain", s) for s in made]:
        yield (
            kind,
            f"{[s for s in steps if s != look]}"[:300],
            lambda s=steps: call(s),
            model(steps),
        )


def coins(m, r):
    def fewest(amount, values):
        reach, count = {0}, 0
        while amount not in reach:
            more = reach | {a + c for a in reach for c in values if a + c <= amount}
            if more == reach:
                return None
            reach, count = more, count + 1
        return count

    def call(amount, values):
        found = m["change"](amount, list(values))
        if found is None:
            return None
        fine = (
            isinstance(found, list)
            and all(c in values for c in found)
            and sum(found) == amount
            and found == sorted(found, reverse=True)
        )
        return len(found) if fine else f"not a right list: {found}"

    fixed = [
        ("odd", 0, [1, 2]),
        ("odd", 0, [5]),
        ("odd", 3, [5]),
        ("odd", 7, [2, 4]),
        ("odd", 5, [5]),
        ("plain", 6, [1, 3, 4]),
        ("odd", 200, [1]),
        ("odd", 200, [199, 100]),
        ("odd", 200, [3, 7]),
        ("odd", 1, [2]),
        ("huge", 200, [10**18, 100]),
        ("odd", 0, []),
        ("odd", 5, []),
        ("odd", 6, [3, 3, 1]),
        ("odd", 199, [2, 200]),
    ]
    for kind, amount, values in fixed:
        yield (
            kind,
            f"change({amount}, {values})",
            lambda a=amount, v=values: call(a, v),
            fewest(amount, values),
        )
    for _ in range(400):
        amount, values = r.randint(1, 200), r.sample(range(1, 40), r.randint(1, 5))
        yield (
            "plain",
            f"change({amount}, {values})",
            lambda a=amount, v=values: call(a, v),
            fewest(amount, values),
        )


def grades(m, r):
    def letter(points, maximum):
        if maximum < 1 or points < 0 or points > maximum:
            return RAISES
        from fractions import Fraction

        share = Fraction(points, maximum)
        return next(
            (g for g, least in (("A", 90), ("B", 75), ("C", 50)) if share >= Fraction(least, 100)),
            "F",
        )

    for top in (*range(1, 121), 200, 1000, 997):
        for points in range(-1, top + 2):
            kind = "odd" if points in (-1, 0, top, top + 1) else "plain"
            yield (
                kind,
                f"grade({points}, {top})",
                lambda p=points, t=top: m["grade"](p, t),
                letter(points, top),
            )
    for p, t in ((0, 0), (1, 0), (0, -1), (-1, -1), (-5, -3)):
        yield "odd", f"grade({p}, {t})", lambda p=p, t=t: m["grade"](p, t), letter(p, t)
    for power in (6, 9, 12, 15, 17, 30):
        for least, d in itertools.product((90, 75, 50), (-1, 0, 1)):
            p, t = least * 10**power // 100 + d, 10**power
            kind = "odd" if power < 12 else "huge"
            yield kind, f"grade({p}, {t})", lambda p=p, t=t: m["grade"](p, t), letter(p, t)
    yield "huge", "grade(10**400, 10**400)", lambda: m["grade"](10**400, 10**400), "A"


def cache(m, r):
    def model(size, steps):
        held, seen = [], []  # Pairs, the one used longest ago first.
        for name, key, *value in steps:
            at = next((i for i, (k, _) in enumerate(held) if k == key), None)
            old = held.pop(at) if at is not None else None
            if name == "put":
                held.append((key, value[0]))
                held = held[-size:]
            elif old:
                held.append(old)
            seen.append(old[1] if name == "get" and old else None)
        return seen

    def call(size, steps):
        found = played(lambda: m["Cache"](size), steps)
        return [x if s[0] == "get" else None for s, x in zip(steps, found, strict=True)]

    fixed = [
        ("odd", 1, [("put", "a", 1), ("put", "b", 2), ("get", "a"), ("get", "b")]),
        ("odd", 2, [("get", "a")]),
        (
            "odd",
            2,
            [
                ("put", "a", 0),
                ("put", "b", ""),
                ("get", "a"),
                ("put", "c", 3),
                ("get", "a"),
                ("get", "b"),
            ],
        ),
        (
            "odd",
            2,
            [
                ("put", "a", None),
                ("put", "b", 2),
                ("get", "a"),
                ("put", "c", 3),
                ("get", "b"),
                ("get", "c"),
            ],
        ),
        (
            "odd",
            2,
            [
                ("put", "a", 1),
                ("put", "b", 2),
                ("put", "a", 3),
                ("put", "c", 4),
                ("get", "a"),
                ("get", "b"),
                ("get", "c"),
            ],
        ),
        ("odd", 1, [("put", "a", 1), ("put", "a", 2), ("get", "a")]),
        (
            "odd",
            2,
            [("put", 0, 1), ("put", "", 2), ("get", 0), ("put", 5, 1), ("get", 0), ("get", "")],
        ),
        ("huge", 10**18, [("put", "a", 1), ("get", "a")]),
    ]
    for kind, size, steps in fixed:
        yield (
            kind,
            f"Cache({size}): {steps}",
            lambda z=size, s=steps: call(z, s),
            model(size, steps),
        )
    for _ in range(1200):
        size = r.randint(1, 4)
        steps = [
            r.choice([("put", r.choice("abcdef"), r.randint(0, 9)), ("get", r.choice("abcdef"))])
            for _ in range(r.randint(4, 25))
        ]
        yield (
            "plain",
            f"Cache({size}): {steps}"[:300],
            lambda z=size, s=steps: call(z, s),
            model(size, steps),
        )


def dates(m, r):
    def long(y, mo):
        return (date(y + mo // 12, mo % 12 + 1, 1) - date(y, mo, 1)).days

    for y in range(1600, 3000):
        for mo in range(1, 13):
            kind = "odd" if mo == 2 and y % 100 == 0 else "plain"
            yield kind, f"days_in({y}, {mo})", lambda y=y, mo=mo: m["days_in"](y, mo), long(y, mo)
            for d in {1, 27, 28, long(y, mo) - 1, long(y, mo)}:
                n = date(y, mo, d) + timedelta(days=1)
                yield (
                    kind,
                    f"next_day({y}, {mo}, {d})",
                    lambda y=y, mo=mo, d=d: m["next_day"](y, mo, d),
                    (n.year, n.month, n.day),
                )


def search(m, r):
    fixed = [
        ("odd", [], 1),
        ("odd", [1], 1),
        ("odd", [1], 0),
        ("odd", [2, 2, 2], 2),
        ("odd", [2, 2, 2], 3),
        ("odd", [-3, -3, 0], -3),
        ("odd", [0] * 5000 + [1], 1),
        ("odd", [0] * 5000 + [1], 0),
        ("odd", [0] + [7] * 5000, 7),
        ("huge", [-(10**18), 10**17 + 1, 10**17 + 2, 10**18], 10**17 + 2),
        ("odd", [1, 9], 5),
        ("odd", list(range(5000)), 4999),
    ]
    made = [
        ("plain", sorted(r.randint(-5, 9) for _ in range(r.randint(1, 12))), r.randint(-6, 10))
        for _ in range(2500)
    ]
    for kind, items, target in fixed + made:
        first = next((i for i, x in enumerate(items) if x == target), -1)
        yield (
            kind,
            f"find({str(items)[:60]}, {target})",
            lambda i=items, t=target: m["find"](list(i), t),
            first,
        )


def maze(m, r):
    def shortest(grid):
        far = {(i, j): 0 for i, row in enumerate(grid) for j, x in enumerate(row) if x == "S"}
        end = next((i, j) for i, row in enumerate(grid) for j, x in enumerate(row) if x == "E")
        changed = True
        while (
            changed
        ):  # Every place takes the least of its neighbours plus one, until nothing changes.
            changed = False
            for i, row in enumerate(grid):
                for j, x in enumerate(row):
                    near = [
                        far[p] + 1
                        for p in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1))
                        if p in far
                    ]
                    if x != "#" and near and min(near) < far.get((i, j), 10**9):
                        far[i, j], changed = min(near), True
        return far.get(end)

    snake = (
        ["S" + "." * 28 + "."]
        + [
            ("#" * 29 + "." if k % 4 == 0 else "." * 30 if k % 2 else "." + "#" * 29)
            for k in range(28)
        ]
        + ["." * 30]
    )
    snake[-1] = "E" + "." * 29
    fixed = [
        ["SE"],
        ["S", "E"],
        ["ES"],
        ["S#E"],
        ["S.", ".E"],
        ["S#", "#E"],
        ["###", "#S#", "##E"],
        ["S...", "###.", "E..."],
        ["#S#", "#.#", "#E#"],
        ["S.........E"],
        ["E" + "." * 200 + "S"],
        ["S" + "." * 39] + ["." * 40] * 38 + ["." * 39 + "E"],
        snake,
    ]
    for grid in fixed:
        yield "odd", f"steps({str(grid)[:120]})", lambda g=grid: m["steps"](list(g)), shortest(grid)
    for _ in range(1200):
        h, w = r.randint(1, 6), r.randint(2, 6)
        signs = [r.choice("..#") for _ in range(h * w)]
        s, e = r.sample(range(h * w), 2)
        signs[s], signs[e] = "S", "E"
        grid = ["".join(signs[i * w : i * w + w]) for i in range(h)]
        yield "plain", f"steps({grid})", lambda g=grid: m["steps"](list(g)), shortest(grid)


def playlist(m, r):
    def model(steps):
        done, coming, seen = [], [], []  # Played in this round, and still to come.
        for name, *args in steps:
            out = None
            if name == "add":
                coming.append(args[0])
            elif name == "next":
                if not coming:
                    done, coming = [], done
                if coming:
                    out = coming.pop(0)
                    done.append(out)
            elif args[0] in done:
                done.remove(args[0])
            elif args[0] in coming:
                coming.remove(args[0])
            else:
                out = RAISES
            seen.append(out)
        return seen

    def call(steps):
        found = played(m["Playlist"], steps)
        return [
            x if s[0] == "next" or x == RAISES else None for s, x in zip(steps, found, strict=True)
        ]

    fixed = [
        [("next",)],
        [("remove", "a")],
        [("add", "a"), ("remove", "a"), ("next",)],
        [("add", "a"), ("next",), ("next",), ("add", "b"), ("next",), ("next",)],
        [("add", "a"), ("add", "b"), ("next",), ("next",), ("add", "c"), ("next",), ("next",)],
        [("add", "a"), ("add", "b"), ("next",), ("next",), ("remove", "a"), ("next",)],
        [("add", "a"), ("add", "b"), ("next",), ("next",), ("remove", "b"), ("next",)],
        [("add", "a"), ("next",), ("remove", "a"), ("next",), ("add", "b"), ("next",), ("next",)],
    ]
    made = []
    for _ in range(1500):
        steps, count = [], 0
        for _ in range(r.randint(3, 18)):
            what = r.choice(("add", "next", "next", "remove"))
            if what == "add":
                count += 1
            steps.append(
                ("add", f"s{count}")
                if what == "add"
                else ("next",)
                if what == "next"
                else ("remove", f"s{r.randint(1, max(1, count))}")
            )
        made.append(steps)
    for kind, steps in [("odd", s) for s in fixed] + [("plain", s) for s in made]:
        yield kind, str(steps)[:300], lambda s=steps: call(s), model(steps)


def anagrams(m, r):
    def groups(words):
        kept = [w for i, w in enumerate(words) if w.lower() not in [o.lower() for o in words[:i]]]
        out, left = [], kept
        while left:
            same = [
                w
                for w in left
                if all(
                    w.lower().count(c) == left[0].lower().count(c)
                    for c in "abcdefghijklmnopqrstuvwxyz"
                )
            ]
            out += [same] if len(same) > 1 else []
            left = [w for w in left if w not in same]
        return out

    fixed = [
        [],
        ["a"],
        ["a", "a"],
        ["a", "A"],
        ["ab", "ba", "AB"],
        ["Ab", "BA", "ab"],
        ["tea", "eat", "x", "Ate", "TEA"],
        ["aab", "abb"],
        ["ab", "aab", "ba"],
        ["no", "on", "ab", "On", "ba"],
        ["z" * 300 + "a", "a" + "z" * 300],
    ]
    made = [
        ["".join(r.choice("abAB") for _ in range(r.randint(1, 3))) for _ in range(r.randint(1, 8))]
        for _ in range(2000)
    ]
    for kind, words in [("odd", w) for w in fixed] + [("plain", w) for w in made]:
        yield kind, f"groups({words})"[:200], lambda w=words: m["groups"](list(w)), groups(words)


def progress(m, r):
    def bar(done, total, width):
        if total < 1 or done < 0 or done > total:
            return RAISES
        full = (
            next(n for n in range(width, -1, -1) if n * total <= done * width)
            if width < 300
            else done * width // total
        )
        full = max(full, 1) if done else 0
        full = min(full, width - 1) if done < total else full
        return "#" * full + "-" * (width - full)

    for total in (*range(-1, 32), 99, 100, 101):
        for done in range(-1, max(total, 0) + 2):
            for width in (2, 3, 4, 7, 10, 20, 50, 100):
                kind = "odd" if total < 2 or done in (-1, 0, total, total + 1) else "plain"
                yield (
                    kind,
                    f"bar({done}, {total}, {width})",
                    lambda a=(done, total, width): m["bar"](*a),
                    bar(done, total, width),
                )
    for d, t, w in (
        (1, 10**9, 10),
        (10**9 - 1, 10**9, 10),
        (3 * 10**17 - 1, 10**18, 10),
        (3 * 10**17, 10**18, 10),
        (10**18 - 1, 10**18, 2),
        (10**400 - 1, 10**400, 4),
    ):
        yield (
            "huge",
            f"bar({d if d < 10**30 else 'huge'}, {t if t < 10**30 else 'huge'}, {w})",
            lambda a=(d, t, w): m["bar"](*a),
            bar(d, t, w),
        )


def main() -> None:
    def ring(*_):
        raise Slow

    signal.signal(signal.SIGALRM, ring)
    resource.setrlimit(resource.RLIMIT_AS, (600 * 2**20,) * 2)
    piece = json.load(sys.stdin)
    loaded = {}
    exec(compile(piece["files"][f"{piece['task']}.py"], piece["task"], "exec"), loaded)
    count, fails, slow = {}, {}, 0
    for kind, shown, call, right in globals()[piece["task"]](loaded, random.Random(20261227)):
        if slow > 3 and kind != "huge":
            break
        signal.alarm(SECONDS)
        try:
            found = call()
        except (Slow, MemoryError):  # A list of all pages, for one.
            found, slow = "SLOW", slow + 1
        except ValueError as error:
            found = RAISES if right == RAISES else f"ValueError: {error}"
        except Exception as error:
            found = f"{type(error).__name__}: {error}"
        signal.alarm(0)
        same = found == right and type(found) is type(right)
        count[kind] = count.get(kind, 0) + 1
        if not same:
            what = f"{kind}, too slow" if found == "SLOW" else kind
            fails.setdefault(
                what, [0, f"{shown} gives {str(found)[:90]}, and right is {str(right)[:90]}"]
            )[0] += 1
    print(json.dumps({"cases": count, "fails": fails}))


main()
