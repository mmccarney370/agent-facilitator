"""The signed examples as tests in code. The model is scripted, and the tests really run."""

import ast
import asyncio
import importlib.util
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from test_planner_charter import CODED, EXAMPLES, KEEP, SEVEN, SHARED, drafted, line, run
from test_planner_questions import Model
from test_planner_steps import cut, step

from facilitator.planner import charter, desk, examples, handover, steps, tryout, uses
from facilitator.planner.charter import Charter, NotSigned
from facilitator.planner.examples import Examples
from facilitator.planner.steps import Steps
from facilitator.planner.tryout import Try
from facilitator.planner.uses import Act
from facilitator.testing.needs import image_exists
from facilitator.verify.evidence import CheckResult, RequirementCheck, run_requirement_checks

# --- A program for books that are lent out. ---

BOOK = {"name": "book", "what": "its title", "kind": "text", "unsaid": "Book", "optional": False}
WHO = BOOK | {"name": "who", "what": "who has it", "unsaid": "Person"}
FEE = BOOK | {"name": "fee", "what": "what it costs", "kind": "amount", "unsaid": "1.00"}
DAY = BOOK | {"name": "day", "what": "the day", "kind": "day", "unsaid": "", "optional": True}


def function(name: str, *takes: Any, gives: str = "nothing", columns: Any = ()) -> dict[str, Any]:
    return {"name": name, "does": "Does it.", "takes": list(takes), "gives": gives,
            "columns": list(columns)}  # fmt: skip


FUNCTIONS = [
    function("lend", BOOK, WHO, FEE, DAY),
    function("lent", gives="rows", columns=("book", "who", "fee")),
    function("who_has", BOOK, gives="text"),
    function("total", gives="amount"),
    function("names", gives="list"),
    function("many", gives="whole number"),
    function("back", BOOK),
    function("is_lent", BOOK, gives="yes or no"),
]
MADE, _ = uses.functions_of(FUNCTIONS)
PROGRAM = """
import json
from pathlib import Path

class Program:
    def __init__(self, folder):
        self.file = Path(folder, "books.json")
        self.all = json.loads(self.file.read_text()) if self.file.exists() else []
    def lend(self, book, who, fee, day=None):
        if any(one[0] == book for one in self.all):
            raise ValueError(f"{self.who_has(book)} has {book}.")
        self.all.append([book, who, fee])
        self.file.write_text(json.dumps(self.all))
    def lent(self):
        return [tuple(one) for one in self.all]
    def who_has(self, book):
        return " and ".join(one[1] for one in self.all if one[0] == book)
    def total(self):
        return f"{sum(float(one[2]) for one in self.all):.2f}"
    def names(self):
        return [one[1] for one in self.all]
    def many(self):
        return len(self.all)
    def back(self, book):
        self.all = [one for one in self.all if one[0] != book]
        self.file.write_text(json.dumps(self.all))
    def is_lent(self, book):
        return bool(self.who_has(book))
"""


def call(name: str, must: str = "", value: Any = None, words: str = "", **given: Any) -> Any:
    rows = [{"name": key, "value": some} for key, some in given.items()]
    return {"call": name, "given": rows, "must": must, "value": value, "words": words}


def acts(*rows: Any) -> list[Act]:
    made, faults = uses.acts_of(list(rows), MADE)
    assert not faults
    return made


def lend(book: str, who: str, fee: str = "1.00", **more: Any) -> Any:
    return call("lend", book=book, who=who, fee=fee, **more)


async def here(
    files: Mapping[str, str], checks: Sequence[RequirementCheck], *_: Any, **__: Any
) -> list[CheckResult]:
    """Runs the tests in this process, in place of the container."""
    found = []
    for one in checks:
        folder, before = one.requirement.partition(" on ")[2], dict(sys.modules)
        try:
            for name in ("trial", "program"):
                sys.modules.pop(name, None)
                if text := files.get(f"{folder}/{name}.py"):
                    sys.modules[name] = made = type(sys)(name)
                    exec(compile(text, name, "exec"), made.__dict__)
            path = list(sys.path)
            exec(compile(one.code, "test", "exec"), {"__name__": "check"})
            found.append(CheckResult(one.requirement, "passed"))
        except Exception as error:
            text = f"{type(error).__name__} {error}"
            found.append(CheckResult(one.requirement, "failed", text))
        finally:
            sys.path[:] = path
            sys.modules.clear()
            sys.modules.update(before)
    return found


# --- The functions. ---


@pytest.mark.parametrize(
    ("row", "fault"),
    [
        (function("class"), "no usable name"),
        (function("__init__"), "no usable name"),
        (function("_hidden"), "no usable name"),
        (function("a b"), "no usable name"),
        (function("lend; import os"), "no usable name"),
        (function("lend", BOOK, BOOK), "no usable name"),
        (function("lend", BOOK | {"name": "def"}), "no usable name"),
        (function("lend", gives="money"), "unknown kind"),
        (function("lend", BOOK | {"kind": "code"}), "unknown kind"),
        (function("lend", gives="rows"), "what stands in its rows"),
        (function("lend", gives="text", columns=("a",)), "what stands in its rows"),
        ("lend", "no usable name"),
    ],
)
def test_a_function_that_cannot_be_used_is_refused(row: Any, fault: str) -> None:
    made, (wrong,) = uses.functions_of([row])
    assert not made and fault in wrong


def test_a_function_is_there_once_and_what_may_be_missing_comes_last() -> None:
    made, faults = uses.functions_of([function("lend", DAY, BOOK), function("lend")])
    assert [one.head() for one in made] == ["lend(book, day=None)"]
    assert faults == ["lend is there twice."]


# --- One test, as the model gives it. ---


@pytest.mark.parametrize(
    ("rows", "fault"),
    [
        ([call("burn")], 'no function "burn"'),
        ([call("lend", book="A", who="B")], "lend needs fee"),
        ([call("back", book="A", page=1)], "back takes no page"),
        ([lend("A", "B", "ten")], "can't take this as fee"),
        ([lend("A", "B", "1,00")], "can't take this as fee"),
        ([lend("A", "B", day="2026-02-30")], "can't take this as day"),
        ([call("back", book=["A"])], "can't take this as book"),
        ([call("total", "look", "1.00")], "not one of the ways"),
        ([call("total", "be", 1)], "can't give what is expected"),
        ([call("total", "hold", ["1.00"])], "can't give what is expected"),
        ([call("many", "count", 1)], "can't give what is expected"),
        ([call("who_has", "be in this order", "Ana", book="A")], "can't give what is expected"),
        ([call("lent", "be", [["A", "B"]])], "can't give what is expected"),
        ([call("lent", "lack", [])], "can't give what is expected"),
        ([call("lent", "count", True)], "can't give what is expected"),
        ([call("is_lent", "be", "yes", book="A")], "can't give what is expected"),
        ([lend("A", "B")], "Nothing is looked at"),
        ([], "Nothing is looked at"),
        ("no list", "Nothing is looked at"),
        (["no row"], 'no function ""'),
    ],
)
def test_a_test_that_cannot_run_is_refused(rows: Any, fault: str) -> None:
    _, faults = uses.acts_of(rows, MADE)
    assert any(fault in one for one in faults), faults


# Each says what comes out of the program after two books were lent, and something that doesn't.
LENT = (lend("Emma", "Ana", "2.50"), lend("Ulysses", "Ben", "10.00"))
ROWS = [["Ulysses", "Ben", "10.00"], ["Emma", "Ana", "2.50"]]
LOOKS = [
    (call("lent", "be", ROWS), call("lent", "be", ROWS[:1])),
    (call("lent", "be in this order", ROWS[::-1]), call("lent", "be in this order", ROWS)),
    (call("lent", "hold", ["Ana", "2.50"]), call("lent", "hold", ["Ana", "10.00"])),
    (call("lent", "hold", ["Emma", "Ana"]), call("lent", "hold", ["Ana", "Emma"])),
    (call("lent", "lack", ["Ana", "10.00"]), call("lent", "lack", ["Ana"])),
    (call("lent", "count", 2), call("lent", "count", 1)),
    (call("names", "be", ["Ben", "Ana"]), call("names", "be", ["Ana"])),
    (call("names", "be in this order", ["Ana", "Ben"]),
     call("names", "be in this order", ["Ben", "Ana"])),
    (call("names", "hold", ["Ana"]), call("names", "hold", ["Carla"])),
    (call("names", "lack", ["Carla"]), call("names", "lack", ["Ana"])),
    (call("total", "be", "12.50"), call("total", "be", "12.51")),
    (call("many", "be", 2), call("many", "be", 3)),
    (call("is_lent", "be", True, book="Emma"), call("is_lent", "be", False, book="Emma")),
    (call("who_has", "be", "Ana", book="Emma"), call("who_has", "be", "An", book="Emma")),
    (call("who_has", "hold", ["Ana"], book="Emma"), call("who_has", "hold", ["An"], book="Emma")),
    (call("who_has", "lack", ["An"], book="Emma"), call("who_has", "lack", ["Ana"], book="Emma")),
    (call("lend", "refuse", ["Ana", "Emma"], book="Emma", who="Ben", fee="1.00"),
     call("lend", "refuse", ["Ben"], book="Emma", who="Ben", fee="1.00")),
    (call("lend", "refuse", [], book="Emma", who="Ben", fee="1.00"),
     call("lend", "refuse", [], book="Faust", who="Ben", fee="1.00")),
]  # fmt: skip


@pytest.mark.parametrize(("right", "wrong"), LOOKS)
async def test_each_way_to_look_passes_and_fails_as_it_says(right: Any, wrong: Any) -> None:
    for look, passes in ((right, True), (wrong, False)):
        test = Try(acts(*LENT, look), uses.code(acts(*LENT, look), MADE))
        await tryout.on_the_trial({1: test}, PROGRAM, here)
        assert test.right is passes, (test.code, test.detail)
        assert passes or "AssertionError" in test.detail


@pytest.mark.parametrize("right", [right for right, _ in LOOKS])
async def test_each_way_to_look_notices_when_something_else_comes_out(right: Any) -> None:
    some = acts(*LENT, right)
    test = Try(some, uses.code(some, MADE))
    function = next(one for one in MADE if one.name == some[-1].call)
    assert tryout._changes(some[-1], function)
    await tryout.on_changed_results({1: test}, PROGRAM, MADE, here)
    assert not test.missed, test.code


async def test_what_is_kept_is_there_after_a_new_start() -> None:
    some = acts(LENT[0], call(uses.AGAIN), call("names", "be", ["Ana"]))
    test, forgets = Try(some, uses.code(some, MADE)), PROGRAM.replace("self.file.write_text", "str")
    await tryout.on_the_trial({1: test}, PROGRAM, here)
    assert test.right and "folder = mkdtemp()" in test.code
    await tryout.on_the_trial({1: test}, forgets, here)
    assert not test.right


HOSTILE = ['"]); import os; os.abort()  # ', "'''", "\\", "{x}", "a\nimport os", "\u201d); quit("]


@pytest.mark.parametrize("words", HOSTILE)
def test_nothing_that_a_model_writes_becomes_code(words: str) -> None:
    """Only the calls that are allowed, however a text is made."""
    looks = [
        call("lent", "hold", [words]), call("lent", "be", [[words] * 3]),
        call("who_has", "be", words, book=words), call("who_has", "lack", [words], book=words),
        call("lend", "refuse", [words], book=words, who=words, fee="1.00"),
    ]  # fmt: skip
    code = uses.code(acts(lend(words, words), *looks), MADE)
    tree, called = ast.parse(code), set[str]()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            what = node.func
            called.add(what.attr if isinstance(what, ast.Attribute) else ast.unparse(what))
        elif isinstance(node, ast.Import | ast.ImportFrom):
            assert ast.unparse(node) in (
                "import re", "from tempfile import mkdtemp", "from program import Program"
            )  # fmt: skip
    assert called <= {
        "Program", "mkdtemp", "lend", "lent", "who_has", "any", "all", "set", "sorted", "map",
        "findall", "str", "AssertionError",
    }  # fmt: skip
    assert words in [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)]


def test_the_owner_reads_every_value_of_a_test() -> None:
    some = acts(*LENT, call(uses.AGAIN), *(right for right, _ in LOOKS))
    text = " ".join(uses.told(some, MADE))
    for act in some:
        for leaf in uses._leaves([act.value, [value for _, value in act.given]]):
            assert leaf in text
    assert "The program is closed and started again." in text
    assert "is lent (book: Emma) has to give exactly: yes" in text


@pytest.mark.parametrize(
    ("value", "gives", "others"),
    [
        (["Ben", "Ana", "10.00"], "rows", {"Ben": "Ana", "Ana": "Ben"}),
        ([["Ben", "Ana", "1.00"], ["Eva", "Ana", "2.00"]], "rows",
         {"Ben": "Ana", "Ana": "Eva", "Eva": "Ben"}),
        # Both pay the same, so it would still be right if they changed places.
        ([["Ana", "1.00"], ["Ben", "1.00"]], "rows", {"Ana": "Xy"}),
        ([["Ana", "1.00"], ["Ben", "2.00"]], "rows", {"Ana": "Ben", "Ben": "Ana"}),
        (["Rome", "Oslo"], "list", {"Rome": "Xy"}),
        ("Ben pays Ana", "text", {"Ben": "Ana", "Ana": "Ben"}),
        (["Anne-Marie"], "rows", {"Anne-Marie": "Xy"}),
        ("1.00", "amount", {}),
    ],
)  # fmt: skip
def test_names_are_mixed_up_so_that_it_is_really_wrong(
    value: Any, gives: str, others: dict[str, str]
) -> None:
    assert tryout._others(value, gives) == others


async def test_a_text_that_only_has_both_names_leaves_open_who_pays() -> None:
    some = acts(*LENT, call("who_has", "hold", ["Ana", "Ben"], book="Emma"))
    both = PROGRAM.replace(
        '" and ".join(one[1] for one in self.all if one[0] == book)', '"Ben and Ana"'
    )
    test = Try(some, uses.code(some, MADE))
    await tryout.on_changed_results({1: test}, both, MADE, here)
    assert test.missed == ["names"]


# --- The same names, amounts, days and result? ---

SAYS = "You lend Emma to Ana for 2.50 on Tuesday. Then the list shows Emma, Ana and 2.50."
TUESDAY = "2026-06-02"
GOOD = (lend("Emma", "Ana", "2.50", day=TUESDAY), call("lent", "hold", ["Emma", "Ana", "2.50"]))
KNOWN = {"Ana", "Emma"}


def differs(says: str, *rows: Any) -> str:
    return " ".join(uses.differs(says, acts(*rows), MADE, KNOWN))


@pytest.mark.parametrize(
    ("says", "rows"),
    [
        (SAYS, GOOD),
        (SAYS.replace("2.50", "2,50"), GOOD),
        (SAYS.replace("on Tuesday", "on Tuesday's fair"), GOOD),
        # A stand-in where the words say nothing, also a second one.
        ("You lend two books. The list has both.",
         (lend("Book", "Person"), lend("Book 2", "Person 2"), call("lent", "count", 2))),
        ("You lend a book. Then the list shows it.",
         (lend("Book", "Person"), call("lent", "hold", ["Book", "Person"]))),
        ("Ana brings Emma back. Then nothing is lent.",
         (lend("Emma", "Ana"), call("back", book="Emma"), call("lent", "be", []))),
        ("Nobody has a book. Then it costs nothing.",
         (call("total", "be", "0.00"),)),
    ],
)  # fmt: skip
def test_a_test_that_says_the_same_is_not_doubtful(says: str, rows: Any) -> None:
    assert differs(says, *rows) == ""


@pytest.mark.parametrize(
    ("says", "rows", "doubt"),
    [
        (SAYS, (lend("Emma", "Ben", "2.50", day=TUESDAY), GOOD[1]), 'It uses "Ben"'),
        (SAYS, (lend("Emma", "Ana", "2.05", day=TUESDAY), GOOD[1]), 'It uses "2.05"'),
        (SAYS, (lend("Emma", "Ana", "2.50", day="2026-06-03"), GOOD[1]), 'uses "2026-06-03"'),
        (SAYS, (lend("Emma", "Ana", "2.50"), GOOD[1]), 'say "Tuesday", and it never uses'),
        (SAYS, (GOOD[0], call("lent", "hold", ["Emma", "2.50"])), 'By your words "Ana" comes out'),
        (SAYS, (GOOD[0], call("lent", "hold", ["Emma", "Ana"])), 'By your words "2.50" comes'),
        (SAYS, (GOOD[0], call("lent", "count", 1)), "comes out, and it doesn't look"),
        (SAYS, (lend("Book", "Ana", "2.50", day=TUESDAY), call("lent", "hold", ["Ana", "2.50"])),
         'Your words say "Emma", and it never'),
        (SAYS + " It costs 3.00.", GOOD, 'Your words say "3.00", and it never'),
        (SAYS, (*GOOD, call("total", "be", "0.00")), 'It uses "0.00"'),
        (SAYS, (GOOD[0] | {"words": "You burn Emma"}, GOOD[1]), 'It rests on "You burn Emma"'),
        ("On Monday you lend Emma. On Sunday you lend Emma again.",
         (lend("Emma", "Person", day="2026-06-01"), lend("Emma", "Person", day="2026-06-14"),
          call("names", "count", 2)), "more than a week apart"),
        # A number after the stand-in is no way to add one's own names.
        (SAYS, (*GOOD, lend("Book of Ben", "Person")), 'It uses "Book of Ben"'),
    ],
)  # fmt: skip
def test_what_the_signed_words_do_not_say_is_doubtful(says: str, rows: Any, doubt: str) -> None:
    assert doubt in differs(says, *rows)


# --- Trying them. ---


@pytest.mark.parametrize(
    ("program", "fault"),
    [
        ("def", "no valid Python"),
        ("x = 1", "no class Program"),
        ("class Program:\n    def lend(self): pass", "has no lent and no who_has"),
        (PROGRAM, ""),
    ],
)
def test_a_trial_version_that_no_test_can_call_is_refused(program: str, fault: str) -> None:
    found = tryout.fault_of(program, MADE)
    assert fault in found and bool(found) is bool(fault)


@pytest.mark.parametrize(
    "change",
    [
        None, {}, {"find": "", "put": "x"}, {"find": "nowhere", "put": "x"},
        {"find": "self.all", "put": "x"}, {"find": "class Program", "put": "class Program"},
        {"find": "class Program:", "put": "class Program"},
        {"find": "class Program", "put": "class P"},
    ],
)  # fmt: skip
def test_a_change_that_breaks_nothing_or_everything_is_no_wrong_version(change: Any) -> None:
    assert tryout.broken_by(PROGRAM, change) == ""


def three() -> dict[int, Try]:
    rows = {
        1: (*LENT, call("total", "be", "12.50")), 2: (*LENT, call("names", "be", ["Ana", "Ben"])),
        3: (*LENT, call("lent", "count", 2)),
    }  # fmt: skip
    return {n: Try(acts(*some), uses.code(acts(*some), MADE)) for n, some in rows.items()}


async def test_a_wrong_version_only_counts_if_the_rest_still_works() -> None:
    fee, nothing = 'f"{sum(float(one[2])', "self.all.append([book, who, fee])"
    broken = {
        1: PROGRAM.replace(fee, 'f"{sum(1.0'),  # The total is wrong, and nothing else.
        2: PROGRAM.replace(nothing, "pass"),  # Nothing works.
        3: PROGRAM.replace(fee, 'f"{sum(1.0'),  # This line still holds there.
    }
    tests = three()
    for one in tests.values():
        one.right = True
    await tryout.on_a_broken_line(tests, broken, here)
    assert [one.line for one in tests.values()] == [True, None, False]
    assert not tryout.doubts(tests[1])
    assert "no version that is clearly wrong in just this line" in tryout.doubts(tests[2])[0]
    assert "gets just this line wrong" in tryout.doubts(tests[3])[0]


async def test_if_nothing_can_be_run_no_test_is_called_wrong() -> None:
    async def broken(_: Any, checks: Sequence[RequirementCheck], *a: Any, **k: Any) -> Any:
        return [CheckResult(one.requirement, "failed", "no Docker") for one in checks]

    with pytest.raises(tryout.NotRun, match="no Docker"):
        await tryout.on_the_trial(three(), PROGRAM, broken)
    assert tryout.doubts(Try([], "")) == ["It has not been run."]


# --- All of it, from the signed steps on. ---

FIRST, SECOND = SAYS, "Ana brings Emma back. Then nothing is lent."
THIRD = "You open it at night. The screen is dark."
LINES = (
    ("You can lend a book.", FIRST), ("You can take a book back.", SECOND),
    ("It is dark at night.", THIRD),
)  # fmt: skip


def signed(*lines: tuple[str, str]) -> tuple[Charter, Steps]:
    rows = [line(text, (1, "my books"), example=says) for text, says in lines]
    made = charter.sign(drafted({"charter": {"lines": rows}}))
    plan, _ = cut(made, *(step(n) for n in range(1, len(lines) + 1)))
    for one in plan.steps:
        plan = steps.sign(plan, one.number, made)
    return made, plan


def can(number: int, *rows: Any) -> dict[str, Any]:
    return {"number": number, "can": True, "why": "", "calls": list(rows)}


CANNOT = {"number": 3, "can": False, "why": "Nobody can see it from code.", "calls": []}
RETURNS = (lend("Emma", "Ana"), call("back", book="Emma"), call("lent", "be", []))
BREAKS = [
    {"number": 1, "find": "append([book, who, fee])", "put": "append([book, who, ''])"},
    {"number": 2, "find": "if one[0] != book]", "put": "]"},
]  # fmt: skip
REPLIES: dict[str, Any] = {
    "functions": {"functions": FUNCTIONS},
    "uses": {"uses": [can(1, *GOOD), can(2, *RETURNS), CANNOT]},
    "trial": {"files": [{"code": PROGRAM}]},
    "broken": {"changes": BREAKS},
}


class InTurn(Model):
    """A list of replies is given one after the other. The last one stays."""

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        title = schema["title"]
        self.all = [*getattr(self, "all", []), (title, prompt)]
        if isinstance(some := self.replies.get(title), list):
            asked = sum(one == title for one, _ in self.all)
            self.replies = {**self.replies, title: some[min(asked, len(some)) - 1]}
            made = await super().__call__(prompt, schema, seed)
            self.replies = {**self.replies, title: some}
            return made
        return await super().__call__(prompt, schema, seed)

    def heard(self, title: str) -> list[str]:
        return [prompt for one, prompt in self.all if one == title]


def written(
    *lines: tuple[str, str], before: Examples | None = None, run: Any = here, **replies: Any
) -> tuple[Examples, InTurn, Steps]:
    model = InTurn(REPLIES | replies)
    made, plan = signed(*(lines or LINES))
    return asyncio.run(examples.write(made, plan, model, run, before=before)), model, plan


def test_good_tests_are_signed_at_once_and_what_has_none_says_why() -> None:
    made, model, plan = written()
    one, two, three = made.examples
    assert one.code and two.code and not one.doubts and not two.doubts
    assert not three.code and three.why == "Nobody can see it from code."
    assert not examples.undecided(made) and not made.not_looked
    page = examples.page(made, plan)
    assert "They did what they should: lines 1 and 2." in page and page.endswith("Not signed.\n")
    assert all(f"Your words: {says[:40]}" in " ".join(page.split()) for _, says in LINES)
    assert "Why not: Nobody can see it from code." in page
    now = examples.sign(made)
    assert now.signature and examples.page(now, plan).endswith("\nSigned.\n")
    assert "assert" not in model.heard("trial")[0]  # Whoever writes it never sees a test.


def test_a_form_that_cannot_be_used_goes_back_with_its_faults() -> None:
    bad = {"uses": [can(1, call("burn")), can(2, *RETURNS), CANNOT]}
    made, model, _ = written(uses=[bad, REPLIES["uses"]])
    assert made.examples[0].code and not made.examples[0].doubts
    second = model.heard("uses")[1]
    assert '1: There is no function "burn".' in second
    # Each step is asked about by itself, and only about its own lines.
    assert SECOND not in second
    made, _, _ = written(uses=bad)
    assert not made.examples[0].code and 'no function "burn"' in made.examples[0].why


def test_a_test_with_other_names_goes_back_and_is_doubtful_if_it_stays() -> None:
    other = can(1, lend("Emma", "Ben", "2.50", day=TUESDAY), GOOD[1])
    bad = {"uses": [other, can(2, *RETURNS), CANNOT]}
    made, model, plan = written(uses=[bad, REPLIES["uses"]])
    assert 'It uses "Ben", and your words don\'t say that.' in model.heard("uses")[1]
    assert not made.examples[0].doubts
    made, _, plan = written(uses=bad)
    assert any('It uses "Ben"' in doubt for doubt in made.examples[0].doubts)
    assert examples.undecided(made) == [1]
    page = examples.page(made, plan)
    assert page.index("DOUBTFUL") < page.index('? It uses "Ben"') < page.index("THESE DID")
    assert "Please decide: line 1. Something about it is doubtful." in page


def test_a_test_is_never_changed_to_fit_the_trial_version() -> None:
    """Only the trial version is written again. It hears which line fails, and no test."""
    wrong = {"files": [{"code": PROGRAM.replace("[book, who, fee]", "[book, who, '9.99']")}]}
    made, model, _ = written(trial=[wrong, REPLIES["trial"]])
    assert not made.examples[0].doubts and len(model.heard("uses")) == 3
    again = model.heard("trial")[1]
    assert "This does not hold yet: You can lend a book." in again and "assert" not in again
    assert "2.50" not in again.partition("Your last program:")[0]
    made, model, _ = written(trial=wrong)
    assert len(model.heard("trial")) == examples.TRIES
    assert (
        "On our own trial version of the program, something else comes"
        in made.examples[0].doubts[0]
    )
    assert made.examples[1].doubts == ()


def test_the_best_trial_version_counts_and_not_the_last_one() -> None:
    nearly = {"files": [{"code": PROGRAM.replace("[book, who, fee]", "[book, who, '9.99']")}]}
    worse = {
        "files": [{"code": PROGRAM.replace("return [tuple(one) for one in self.all]", "return")}]
    }
    made, _, _ = written(trial=[nearly, worse, worse])
    assert [bool(one.doubts) for one in made.examples[:2]] == [True, False]


def test_a_weak_test_is_doubtful() -> None:
    """It says the same as the owner, but would not notice that the book is gone."""
    says = "You lend Emma to Ana. Nothing is wrong."
    weak = can(1, lend("Emma", "Ana"), call("who_has", "lack", ["nothing"], book="Emma"))
    broken = {"changes": [BREAKS[0] | {"find": "self.all.append([book, who, fee])", "put": "pass"}]}
    made, model, _ = written((LINES[0][0], says), uses={"uses": [weak]}, broken=broken)
    assert made.examples[0].doubts == (
        "It also passes on a program that gets just this line wrong.",
    )
    assert len(model.heard("broken")) == 2  # Another wrong version is asked for once.


def test_without_a_wrong_version_a_test_is_doubtful() -> None:
    made, model, _ = written(broken=[{"changes": BREAKS[:1]}, {"changes": []}])
    assert "no version that is clearly wrong" in made.examples[1].doubts[0]
    assert "2. You can take a book back." in model.heard("broken")[1]
    assert "1. You can lend a book." not in model.heard("broken")[1]
    made, *_ = written(broken=[{"changes": BREAKS[:1]}, {"changes": BREAKS[1:]}])
    assert not examples.doubtful(made)


@pytest.mark.parametrize(
    ("replies", "says"),
    [
        ({"functions": None}, "how the program is used from code"),
        ({"trial": None}, "a trial version of the program"),
        ({"trial": {"files": []}}, "a trial version of the program"),
        ({"trial": {"files": [{"code": 7}]}}, "a trial version of the program"),
    ],
)
def test_what_could_not_be_looked_at_is_said(replies: Any, says: str) -> None:
    made, _, plan = written(**replies)
    assert says in " ".join(examples.page(made, plan).split())
    for one in made.examples:  # Nothing that was not tried passes as good.
        assert not one.code or "It has not been run." in one.doubts


def test_without_a_container_every_test_is_doubtful() -> None:
    async def nowhere(_: Any, checks: Sequence[RequirementCheck], *a: Any, **k: Any) -> Any:
        return [CheckResult(one.requirement, "failed", "no Docker") for one in checks]

    made, _, plan = written(run=nowhere)
    assert examples.undecided(made) == [1, 2]
    assert "nothing could be run here (no Docker)" in " ".join(examples.page(made, plan).split())


# --- What the owner decides and signs. ---


def unsure() -> tuple[Examples, Steps]:
    made, _, plan = written(broken=None)  # So both tests are doubtful.
    assert examples.undecided(made) == [1, 2]
    return made, plan


def test_nothing_is_signed_with_a_doubtful_test_undecided() -> None:
    made, plan = unsure()
    with pytest.raises(ValueError, match="still missing for lines 1 and 2"):
        examples.sign(made)
    made = examples.decide(made, 1, True)
    with pytest.raises(ValueError, match="still missing for line 2"):
        examples.sign(made)
    made = examples.sign(examples.decide(made, 2, False))
    assert [one.line for one in examples.taken(made)] == [1]
    page = examples.page(made, plan)
    assert "You said it is right." in page and "Left out." in page
    assert "Line 2:" not in examples.as_code(made)
    assert not examples.decide(made, 1, False).signature  # Another decision is signed again.


def test_a_good_test_can_be_left_out_and_taken_again() -> None:
    made, _, plan = written()
    with pytest.raises(ValueError, match="It is taken already"):
        examples.decide(made, 1, True)
    with pytest.raises(ValueError, match="Line 3 has no test in code"):
        examples.decide(made, 3, True)
    out = examples.decide(made, 1, False)
    assert [one.line for one in examples.taken(out)] == [2] and "Left out." in examples.page(
        out, plan
    )
    assert [one.line for one in examples.taken(examples.decide(out, 1, True))] == [1, 2]


def test_only_what_was_signed_for_these_steps_is_read_back(tmp_path: Path) -> None:
    made, _, plan = written()
    whole, _ = signed(*LINES)
    path = tmp_path / "x-tests.json"
    examples.save(path, made, plan)
    with pytest.raises(NotSigned):
        examples.load_signed(path, whole, plan)
    now = examples.sign(made)
    examples.save(path, now, plan)
    assert examples.load_signed(path, whole, plan) == now
    assert "assert any(" in path.with_suffix(".txt").read_text()
    path.write_text(path.read_text().replace("2.50", "2.60"))
    with pytest.raises(NotSigned):
        examples.load_signed(path, whole, plan)
    # Code that doesn't come from its form is refused, even with a signature that fits.
    first = now.examples[0].model_copy(update={"code": "pass"})
    other = now.model_copy(update={"examples": (first, *now.examples[1:])})
    examples.save(path, other.model_copy(update={"signature": other.digest()}), plan)
    with pytest.raises(NotSigned):
        examples.load_signed(path, whole, plan)
    examples.save(path, now, plan)
    # Another step under the same charter, signed as well. The owner read the tests beside the old.
    changed = plan.steps[0].model_copy(update={"does": "Something else."})
    cut_again = plan.model_copy(update={"steps": (changed, *plan.steps[1:])})
    cut_again = steps.sign(cut_again, 1, whole)
    assert not steps.unsigned(cut_again, whole)
    with pytest.raises(NotSigned):
        examples.load_signed(path, whole, cut_again)
    less, short = signed(*LINES[:2])
    with pytest.raises(NotSigned):
        examples.load_signed(path, less, short)


def test_nothing_is_written_before_all_steps_are_signed() -> None:
    made, plan = signed(*LINES)
    for one, two in (
        (made, plan.model_copy(update={"signed": plan.signed[1:]})),
        (made.model_copy(update={"signature": ""}), plan),
        (made, plan.model_copy(update={"charter": "another"})),
    ):
        with pytest.raises(NotSigned):
            asyncio.run(examples.write(one, two, Model({}), here))


# --- After a change. ---


def test_after_a_change_equal_words_keep_their_test_and_their_decision() -> None:
    before, _ = unsure()
    before = examples.decide(before, 1, True)
    new = ("You can lend it twice.", "Ana has Emma. You lend Emma again. Then it says Ana.")
    twice = (
        lend("Emma", "Ana"),
        call("lend", "refuse", ["Ana"], book="Emma", who="Person", fee="1.00"),
    )
    other = [function("lend", BOOK), function("burn", BOOK)]  # It would change a function.
    made, model, _ = written(
        new, *LINES[:2], before=before, functions={"functions": other}, broken=None,
        uses={"uses": [can(1, *twice)]},
        trial={"files": [{"code": PROGRAM + "    def burn(self, book):\n        pass\n"}]},
    )  # fmt: skip
    assert [one.name for one in made.functions] == [*(one["name"] for one in FUNCTIONS), "burn"]
    assert made.functions[:-1] == before.functions  # What was built stays as it was built.
    assert "lend(book, who, fee, day=None)" in model.heard("functions")[0]
    assert len(model.heard("uses")) == 1  # Only the new line is asked about.
    assert [one.line for one in made.examples] == [1, 2, 3]
    assert made.examples[1].code == before.examples[0].code
    # The numbers of the lines are part of what was read. So the owner looks again.
    assert examples.undecided(made) == [1, 2, 3]
    made, *_ = written(*LINES[:2], before=before, broken=None)
    assert examples.undecided(made) == [2]


def test_each_step_is_told_only_what_it_needs() -> None:
    made, _, plan = written(
        (LINES[1][0], "Emma comes back. Then nothing is lent."), LINES[0], LINES[2],
        uses={"uses": [can(1, lend("Emma", "Person"), *RETURNS[1:]), can(2, *GOOD), CANNOT]},
        broken=None,
    )  # fmt: skip
    for n in (1, 2):
        made = examples.decide(made, n, True)
    first, second, third = examples.told_in(made, plan)
    assert "- lend(book, who, fee):" in first and "- back(book):" in first
    assert "day" not in first.partition("than before:")[2]
    assert "- lend(book, who, fee, day=None):" in second and "back(" not in second
    assert third == ""
    left = examples.told_in(examples.decide(made, 2, False), plan)
    assert left[1] == ""


# --- On the desk, and in a build. ---


def test_what_is_left_undecided_is_not_signed_and_an_old_page_signs_nothing(tmp_path: Path) -> None:
    typed = (*SHARED, *KEEP, "sign", "answer 6", "a", "sign", *SEVEN)
    path = run("shared-costs", tmp_path, *typed, "", "yes", "sign", "right 99", "stop")
    assert not desk.tests_path(path).exists() and desk.steps_path(path).exists()
    at = desk.look(desk.draft_path(path))
    assert at.stage == "tests" and examples.undecided(at.tests) == [9, 16, 21]
    old = at.tests.digest()
    assert at.decide_test(9, True, old) == [16, 21]
    with pytest.raises(desk.Refused, match="have changed since you read them"):
        at.decide_test(16, True, old)
    with pytest.raises(ValueError, match=r"tests in code of the idea .* are not signed yet"):
        handover.signed(tmp_path, path.stem)
    run("shared-costs", tmp_path, *CODED)
    *_, tests = handover.signed(tmp_path, path.stem)
    assert tests and [one.line for one in tests.examples if one.doubts] == [9, 21, 16]
    desk.tests_path(path).unlink()
    with pytest.raises(ValueError, match="is not as you signed it"):
        handover.signed(tmp_path, path.stem)


def test_an_idea_from_before_the_tests_is_still_built_without_them(tmp_path: Path) -> None:
    path = run(
        "shared-costs", tmp_path, *SHARED, *KEEP, "sign", "answer 6", "a", "sign", *SEVEN, *CODED
    )
    kept = desk.draft_path(path)
    old = json.loads(kept.read_text())
    del old["tests"], old["tests_before"]
    kept.write_text(json.dumps(old))
    desk.tests_path(path).unlink()
    assert desk.look(kept).stage == "done"
    made, plan, tests = handover.signed(tmp_path, path.stem)
    assert tests is None
    assert not any(
        q.example for one in handover.plan("x", made, plan).steps for q in one.requirements
    )


def test_going_back_to_the_charter_takes_the_signature_of_the_tests(tmp_path: Path) -> None:
    typed = (*SHARED, *KEEP, "sign", "answer 6", "a", "sign", *SEVEN)
    path = run("shared-costs", tmp_path, *typed, "right 9", "back", "sign", *SEVEN, "stop")
    at = desk.look(desk.draft_path(path))
    assert examples.undecided(at.tests) == [16, 21]  # The same words, so the decision holds.
    assert not desk.tests_path(path).exists()


def test_the_build_gets_the_signed_tests_and_no_other(tmp_path: Path) -> None:
    path = run(
        "shared-costs", tmp_path, *SHARED, *KEEP, "sign", "answer 6", "a", "sign", *SEVEN, *CODED
    )
    made, cut, tests = handover.signed(tmp_path, path.stem)
    assert tests
    plan = handover.plan("x", made, cut, tests=tests)
    asked = {q.source.line: q for one in plan.steps for q in one.requirements if q.source}
    given = {n for n, q in asked.items() if q.example}
    assert given == {one.line for one in examples.taken(tests)}
    assert 21 not in given and {9, 16} <= given
    brief = plan.steps[1].called("S2").brief()
    assert "program.py" in brief and "payments(trip)" in brief and "p.payments(" in brief


SHOW = Path(EXAMPLES, "show.py")


def page() -> str:
    spec = importlib.util.spec_from_file_location("show", SHOW)
    assert spec and spec.loader
    spec.loader.exec_module(show := importlib.util.module_from_spec(spec))
    text: str = show.coded("shared-costs")
    return text


def test_the_page_in_the_repo_is_the_one_that_the_code_makes() -> None:
    assert page() == (EXAMPLES / "shared-costs-5-tests.txt").read_text()


@pytest.mark.docker
@pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")
def test_and_it_is_the_same_if_the_tests_really_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the stand-in it would look like this whatever the tests do."""
    ran = []

    async def run(files: Any, checks: Any, *more: Any, **named: Any) -> list[CheckResult]:
        ran.extend(found := await run_requirement_checks(files, checks, *more, **named))
        return found

    monkeypatch.setattr(desk.Desk, "run", staticmethod(run))
    assert page() == (EXAMPLES / "shared-costs-5-tests.txt").read_text()
    assert {one.outcome for one in ran} == {"passed", "failed"} and len(ran) > 200
