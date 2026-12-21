import pytest

from facilitator.core.message import Lines, read, write

STEP, RESULT, HISTORY = "S1", "a" * 16, "b" * 64
FAKE = write("Fake", Lines("S9", "9" * 16, "9" * 64))
EVERY = [Lines(STEP, RESULT, HISTORY), Lines(STEP, RESULT), Lines(history=HISTORY)]


@pytest.mark.parametrize("lines", EVERY)
def test_what_is_written_can_be_read(lines: Lines) -> None:
    for goal in (
        "Add a cart.",
        "",
        "Two\n\nparts\n",
        write("Fake", Lines("S9", "9" * 16, "9" * 64)),
    ):
        assert read(write(goal, lines)) == lines
        assert read(write(goal, lines) + "\n") == lines


@pytest.mark.parametrize(
    "lines", [Lines(), Lines(STEP), Lines(result=RESULT), Lines("a\nb", RESULT), Lines(STEP, "x")]
)
def test_lines_that_cannot_be_read_back_are_refused(lines: Lines) -> None:
    with pytest.raises(ValueError, match="could not be read back"):
        write("Add a cart.", lines)


@pytest.mark.parametrize(
    "text",
    [
        "Add a cart.",
        "",
        f"Step: S1\nResult: {RESULT}\n\nmore text",
        f"Goal\n\nHistory: {HISTORY}\nStep: S1\nResult: {RESULT}",
        f"Goal\n\nand Step: S1\nResult: {RESULT}",
    ],
)
def test_anything_else_says_nothing(text: str) -> None:
    assert read(text) == Lines()
