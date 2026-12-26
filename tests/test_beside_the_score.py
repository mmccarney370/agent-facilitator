"""How much the rule for the server helped, and the signs of nonsense. On made-up replies."""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import lost_checks
import nonsense as n
import sealed_run as s
import sealed_verifier as v
import server_rehearsal as r
import without_help as w

Row = dict[str, Any]


@pytest.fixture
def judged(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    """A verdict that depends on everything that was written, and no container."""
    judged = []

    async def undisturbed(compare: Any, *_: object) -> tuple[Any, list[str]]:
        judged.append(True)
        return await compare(), []

    monkeypatch.setattr(s, "undisturbed", undisturbed)
    monkeypatch.setattr(v, "verify", r.verify)
    return judged


def test_without_the_help_exactly_the_tasks_with_an_error_change(judged: list[bool]) -> None:
    run = asyncio.run(r.rehearse(s, bad=(5, 33, 34)))
    rows = run["rows"]
    assert [w.helped(row) for row in rows] == [True, False, True, False, False, False]
    ends, lines = asyncio.run(w.compare(r.tasks(), rows))
    same = [a["work"] == b["work"] for a, b in zip(ends, rows, strict=True)]
    assert same == [False, True, False, True, True, True]
    said = "\n".join(lines)
    # The 34th was the same question as the 33rd, asked again.
    assert "asked again after an error of the server: 2, in 2 tasks, after 3 errors" in said
    assert "if those had counted as no answer: 2" in said and "judged once more: 0" in said
    assert len(judged) == 4  # Only the tasks with an error, each with and without the help.


def test_a_question_with_an_error_has_no_answer_and_the_others_keep_theirs() -> None:
    row = asyncio.run(r.rehearse(s, bad=(5,)))["rows"][0]
    task = r.tasks()[0]
    assert asyncio.run(w.again(task, row, help_=True)) == row["written"]
    replies = asyncio.run(w.again(task, row, help_=False))["replies"]
    kept = [one["reply"] for one in row["written"]["replies"]]
    lost = [number for number, one in enumerate(row["questions"]) if one["errors"]]
    assert lost == [4]
    assert replies[4]["reply"] is None
    assert [one["reply"] for one in replies if one["reply"]] == kept[:4] + kept[5:]


def test_a_run_without_an_error_needs_no_second_look(judged: list[bool]) -> None:
    rows = asyncio.run(r.rehearse(s))["rows"]
    ends, lines = asyncio.run(w.compare(r.tasks(), rows))
    assert ends == rows and not judged and "asked again after an error of the server: 0" in lines[0]


def test_a_task_that_was_lost_stays_lost(judged: list[bool]) -> None:
    rows = asyncio.run(r.rehearse(s, only="Write part 3."))["rows"]
    ends, _ = asyncio.run(w.compare(r.tasks(), rows))
    assert ends[2] == rows[2] and "lost" in ends[2]


def test_it_refuses_results_that_it_cannot_repeat() -> None:
    rows = asyncio.run(r.rehearse(s, bad=(5,)))["rows"]
    rows[0]["written"]["trials"] = ["something else"] * 3
    with pytest.raises(SystemExit, match="does not come out"):
        asyncio.run(w.compare(r.tasks(), rows))


def test_it_refuses_if_a_question_has_no_note() -> None:
    rows = asyncio.run(r.rehearse(s, bad=(5,)))["rows"]
    rows[0]["questions"].pop()
    with pytest.raises(SystemExit, match="do not match"):
        asyncio.run(w.compare(r.tasks(), rows))


@pytest.mark.parametrize("main", [w.main, n.main])
def test_both_refuse_before_the_score(
    main: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(lost_checks, "HERE", tmp_path)
    monkeypatch.setattr(sys, "argv", ["x"])
    with pytest.raises(SystemExit, match="no score yet"):
        main()


# The signs


THOUGHT = "First I read the task, and then I think about what it asks for, one by one. " * 3


def body(reply: str = '{"code": "x = 1"}', thought: str = THOUGHT, **more: Any) -> Row:
    return {"message": {"content": reply, "thinking": thought}, "done_reason": "stop"} | more


@pytest.mark.parametrize(
    ("made", "sign"),
    [
        (body(thought=THOUGHT + "<unused49>" * 30), "the same word 20 times in a row"),
        (body(thought=THOUGHT + "<unused49>"), "a word that the model keeps for itself"),
        (body(thought=THOUGHT + "again " * 20), "the same word 20 times in a row"),
        (body(json.dumps({"code": "foo " * 25})), "the same word 20 times in a row"),
        (body(thought=THOUGHT + "\nLet me look again.\n" * 1 + "I am not sure now.\n" * 10),
         "the same line 10 times in a row"),
        (body(json.dumps({"code": "x = f(1) + 2\n" * 10})), "the same line 10 times in a row"),
        (body(thought=THOUGHT + "\u0434\u0430 " * 40),
         "more than 1 letter in 20 from another script"),
        (body(thought="Yes."), "fewer than 20 words of thinking"),
        (body(reply='{"code": '), "no usable form, and it was not cut off"),
    ],
)  # fmt: skip
def test_each_sign_is_noticed(made: Row, sign: str) -> None:
    assert sign in n.signs(made)


@pytest.mark.parametrize(
    "made",
    [
        body(),
        body(json.dumps({"code": "# " + "-" * 200 + "\nx = 10000000000000000000000000000\n"})),
        body(json.dumps({"code": "s = '" + "a" * 100 + "'\n" + "\n" * 40})),
        body(thought=THOUGHT + "again " * 19),
        body(thought=THOUGHT + "- - - - - - - - - - - - - - - - - - - - - - - - - - - - -"),
        body(json.dumps({"code": "}\n" * 30})),
        body(thought=THOUGHT + "-=- " * 30),
        body(json.dumps({"code": "name = 'Zo\u00eb', '\u6771'"})),
        body(reply='{"code": ', done_reason="length"),
    ],
)
def test_healthy_replies_show_no_sign(made: Row) -> None:
    assert n.signs(made) == set()


def test_what_the_verifiers_model_wrote_before_shows_no_sign() -> None:
    lines, tasks = n.told(n.old(), thinks=False)
    assert not tasks and lines[0].startswith("637 replies")


def test_the_counts_and_the_longest_row() -> None:
    bad = body(thought=THOUGHT + "<unused49>" * 30)
    rows = [("001", body()), ("001", bad), ("002", bad), ("002", {"error": "x"}), ("002", bad),
            ("003", body(done_reason="length")), ("004", bad)]  # fmt: skip
    lines, tasks = n.told(rows)
    said = "\n".join(lines)
    assert "6 replies, 1 of them cut off at their longest, and 1 errors" in said
    assert "| the same word 20 times in a row | 4 | 3 |" in said and "at most: 3." in said
    assert tasks == {"001", "002", "004"}


def test_the_run_keeps_every_reply_as_it_came() -> None:
    found = asyncio.run(r.rehearse(s, bad=(5,)))
    assert len(found["raw"]) == found["asked"] == 91
    # Each under the number of its task. Otherwise a sign would be reported for the wrong one.
    assert {name.split("-")[0] for name in found["raw"]} == {f"{n:03}" for n in range(1, 7)}
