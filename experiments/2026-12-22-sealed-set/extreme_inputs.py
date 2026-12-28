"""The wrong pieces of the sealed run in two groups, beside the main score. See the README.

    python extreme_inputs.py    # refuses until the score is on GitHub

One group fails with ordinary inputs, and the other only with extreme ones: a whole number or a
decimal beyond 1,000,000,000 that a test hands to the work. Written before the set was put together.
It changes nothing in the score, which stays strict and is the only one that decides.

How a piece is sorted: the tests that graded it run once more, without the assertions that hand over
such a number. If they still refuse the piece, it fails with ordinary inputs. **Whatever code can't
tell counts as ordinary,** so that this can't make the number look nicer than it is.
"""

from __future__ import annotations

import ast
import asyncio
import json
import tempfile
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import agents
import lost_checks
import sealed_verifier as v

LINE = 1_000_000_000
ORDINARY, EXTREME = "fails with ordinary inputs", "fails only with extreme inputs"
Row = dict[str, Any]


def number(node: ast.AST) -> int | float | None:
    """The value of a plain number, also if it is written as 10**18 or 2 * 10**9 + 1."""
    match node:
        case ast.Constant(value=int() | float() as value) if not isinstance(value, bool):
            return value
        case ast.UnaryOp(op=ast.USub(), operand=inner):
            found = number(inner)
            return None if found is None else -found
        case ast.BinOp(left=left, op=op, right=right):
            a, b = number(left), number(right)
            if a is None or b is None:
                return None
            match op:
                case ast.Add():
                    return a + b
                case ast.Sub():
                    return a - b
                case ast.Mult():
                    return a * b
                case ast.Pow() if abs(a) <= 1000 and 0 <= b <= 1000:
                    power: int | float = a**b
                    return power
    return None


def beyond(node: ast.AST) -> bool:
    found = number(node)
    if found is not None:
        return abs(found) > LINE
    return any(beyond(child) for child in ast.iter_child_nodes(node))


def hands_over(node: ast.AST, own: set[str]) -> bool:
    """Whether the work is called with such a number. What a test expects doesn't count, and
    neither does a call of the tests' own helpers, where the number may be what they expect."""
    for call in ast.walk(node):
        if isinstance(call, ast.Call):
            name = call.func.attr if isinstance(call.func, ast.Attribute) else ""
            name = call.func.id if isinstance(call.func, ast.Name) else name
            given = [*call.args, *(word.value for word in call.keywords)]
            # What stands inside a call within this one belongs to that call.
            direct = [
                one for one in given if not any(isinstance(n, ast.Call) for n in ast.walk(one))
            ]
            if (
                name not in own
                and not name.lower().startswith("assert")
                and any(map(beyond, direct))
            ):
                return True
    return False


class Without(ast.NodeTransformer):
    """Takes out single assertions and calls, and a `with` or `try` around only one of them."""

    def __init__(self, own: set[str]) -> None:
        self.own, self.out = own, 0

    def leave_out(self, node: ast.stmt) -> ast.stmt:
        if not hands_over(node, self.own):
            return node
        self.out += 1
        return ast.copy_location(ast.Pass(), node)

    visit_Assert = visit_Expr = leave_out

    def around(self, node: ast.With | ast.Try) -> ast.AST:
        if len(node.body) == 1 and isinstance(node.body[0], ast.Assert | ast.Expr | ast.Assign):
            return self.leave_out(node) if hands_over(node.body[0], self.own) else node
        return self.generic_visit(node)

    visit_With = visit_Try = around


def ordinary_only(tests: str) -> tuple[str, int]:
    """The tests without what hands over an extreme number, and how many places that were."""
    tree = ast.parse(tests)
    own = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.ClassDef)}
    without = Without(own)
    changed = ast.fix_missing_locations(without.visit(tree))
    return ast.unparse(changed), without.out


async def sort_task(task: Row, wrong: Iterable[str]) -> tuple[dict[str, str], str]:
    """The group of each wrong piece, and what there was to go by."""
    batch, name = task["name"].split("/")
    wrong = list(wrong)
    all_ordinary = dict.fromkeys(wrong, ORDINARY)
    texts = [ordinary_only(path.read_text()) for path in agents.tests_of(batch, name)]
    if not any(out for _, out in texts):
        return all_ordinary, "no test hands over an extreme number"
    with tempfile.TemporaryDirectory(prefix="facilitator-extreme-") as temp:
        paths = [Path(temp, f"tests-{number}.py") for number in range(len(texts))]
        for path, (text, _) in zip(paths, texts, strict=True):
            path.write_text(text)

        async def refused(files: dict[str, str]) -> bool:
            return any([bool(await agents.tried(files, path)) for path in paths])

        for files in agents.right_answers(batch, name).values():
            if await refused(files):
                return all_ordinary, "the shorter tests refuse a right answer, so all are ordinary"
        found = {
            piece: ORDINARY if await refused(task["work"][piece]) else EXTREME for piece in wrong
        }
    return found, "sorted"


def told(tasks: list[Row], key: Row, results: list[Row], groups: dict[str, str]) -> list[str]:
    rule = v.RULES[0]
    lines = [
        "| Wrong pieces | Number | Caught | Unproven | Called done | Share called done |",
        "|---|---|---|---|---|---|",
    ]
    for size, large in (("Small tasks", False), ("Larger tasks, apart", True)):
        for title, some in (
            ("all, as in the score" if not large else "all", {ORDINARY, EXTREME}),
            (ORDINARY, {ORDINARY}),
            (EXTREME, {EXTREME}),
        ):
            ends = Counter(
                work["states"][rule]
                for result in results
                for name, work in result["work"].items()
                if not key[name]["correct"] and key[name]["large"] == large and groups[name] in some
            )
            many = ends.total()
            cells = [many, *(ends[end] for end in ("not_done", "unproven", "done"))]
            share = f"{ends['done'] / many:.1%}" if many else "none there"
            lines.append(f"| {size}: {title} | {' | '.join(map(str, cells))} | {share} |")
    return lines


async def count() -> None:
    tasks, key = (
        json.loads((lost_checks.SET / f"{name}.json").read_text()) for name in ("tasks", "key")
    )
    folder = lost_checks.SET / "results"
    results = [json.loads((folder / f"{n:03}.json").read_text()) for n in range(1, len(tasks) + 1)]
    if [task["name"] for task in tasks] != [result["task"] for result in results]:
        raise SystemExit("the results do not fit the tasks")
    groups, how = dict[str, str](), Counter[str]()
    for task in tasks:
        found, what = await sort_task(task, [n for n in task["work"] if not key[n]["correct"]])
        groups |= found
        how[what] += 1
    print("\n".join(told(tasks, key, results, groups)))
    print("\nWhat there was to go by:")
    for what, many in how.most_common():
        print(f"- {many} tasks: {what}")


def main() -> None:
    lost_checks.must_be_published()
    asyncio.run(count())


if __name__ == "__main__":
    main()
