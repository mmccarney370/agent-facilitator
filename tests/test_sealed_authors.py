"""The transcripts of the sealed tasks' authors: a look outside of their folder is noticed."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from facilitator.testing.needs import image_exists

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import authors

from facilitator.workspace.sandbox import IMAGE

PLACE = Path("/var/tmp/small-tasks/x")


def found(tmp_path: Path, name: str, given: dict[str, str]) -> dict[str, int]:
    log = tmp_path / "log.jsonl"
    use = {"type": "tool_use", "name": name, "input": given}
    log.write_text(
        json.dumps({"type": "system", "message": "a text"})
        + "\nnot json\n"
        + json.dumps({"type": "assistant", "message": {"content": [use]}})
    )
    rows = dict(authors.looked(log, PLACE))
    assert rows.pop(f"uses of {name}") == 1
    return rows


@pytest.mark.parametrize(
    "name, given, what",
    [
        ("Bash", {"command": "cat ../../x"}, "commands that name a place outside"),
        ("Bash", {"command": "ls ~/notes"}, "commands that name a place outside"),
        ("Read", {"file_path": "/etc/passwd"}, "files outside"),
        ("Read", {"file_path": "../y/task.json"}, "files outside"),
        ("Glob", {"pattern": "/var/tmp/small-tasks/*"}, "looked for another author"),
        ("Glob", {"pattern": f"{authors.BOXES}/another/box"}, "looked for another author"),
        ("Write", {"content": "open('/home/x/a')"}, "files that name a place outside"),
        ("Edit", {"new_string": "import urllib.request"}, "files that name the web"),
        ("Bash", {"command": "echo agent-facilitator"}, "named this project"),
        ("WebFetch", {"url": "x"}, "other tools"),
    ],
)
def test_a_look_outside_is_noticed(
    tmp_path: Path, name: str, given: dict[str, Any], what: str
) -> None:
    assert found(tmp_path, name, given) == {what: 1}


@pytest.mark.parametrize(
    "name, given",
    [
        ("Bash", {"command": f"python3 {PLACE}/01/tests.py"}),
        ("Write", {"file_path": f"{PLACE}/01/a.py", "content": 'x = a / b\ny = "/".join(z)'}),
        ("Read", {"file_path": "01/task.json"}),
        ("Bash", {"command": f"{authors.BOXES / PLACE.name / 'box'} 01/tests.py"}),
    ],
)
def test_ordinary_work_is_not(tmp_path: Path, name: str, given: dict[str, Any]) -> None:
    assert found(tmp_path, name, given) == {}


def test_the_second_author_starts_with_the_first_ones_answers_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    place, kept = tmp_path / "place", tmp_path / "kept"
    monkeypatch.setattr(authors, "PLACE", place)
    monkeypatch.setattr(authors, "KEPT", kept)
    monkeypatch.setattr(authors, "BOXES", tmp_path / "boxes")
    seen: list[list[str]] = []

    def session(_: str, folder: Path, log: Path) -> dict[str, Any]:
        seen.append(sorted(str(path.relative_to(place)) for path in place.rglob("*")))
        authors.box(folder)
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("")
        if not seen[1:]:
            task = folder / "01"
            for name in ("before", "right", "wrong-1"):
                (task / name).mkdir(parents=True)
            text = {"name": "x", "goal": "G", "requirements": [], "wrong": [{"breaks": "R1"}]}
            (task / "task.json").write_text(json.dumps(text))
        return {}

    monkeypatch.setattr(authors, "session", session)
    authors.first("b1", 1)
    assert not list(place.iterdir()) and (kept / "b1" / "first" / "01" / "right").exists()
    authors.second("b1")
    assert seen == [["b1-a"], ["b1-b", "b1-b/01", "b1-b/01/before", "b1-b/01/task.json"]]
    given = json.loads((kept / "b1" / "second" / "01" / "task.json").read_text())
    assert set(given) == {"goal", "requirements"}
    (place / "left").mkdir()
    with pytest.raises(SystemExit, match="move these out"):
        authors.second("b1")


LOOK = """
import os, socket, sys
for path in sys.argv[1:]:
    try:
        open(path).read()
        print("READ", path)
    except OSError:
        print("not there")
names = [
    os.path.join(top, name)
    for part in sorted(os.listdir("/"))
    if part not in ("proc", "sys", "workspace")
    for top, inside, files in os.walk("/" + part)
    for name in [*inside, *files]
]
print("the project:", [n for n in names if "sealed-set" in n.lower() or "arcform" in n.lower()])
print("folder:", sorted(os.listdir("/workspace")))
try:
    socket.create_connection(("1.1.1.1", 443), 3)
    print("NETWORK")
except OSError:
    print("no network")
open("made.txt", "w").write("x")
"""


@pytest.mark.docker
@pytest.mark.skipif(
    subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode != 0,
    reason="needs the sandbox image",
)
def test_an_authors_python_cannot_read_this_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "work"
    (folder / "01").mkdir(parents=True)
    (folder / "01" / "look.py").write_text(LOOK)
    monkeypatch.setattr(authors, "BOXES", tmp_path / "boxes")
    box = authors.box(folder)
    targets = [str(authors.HERE / "README.md"), str(Path.home() / ".profile"), str(box)]
    done = subprocess.run(
        [str(box), "look.py", *targets], cwd=folder / "01", capture_output=True, text=True
    )
    assert done.stdout.splitlines() == [
        "not there", "not there", "not there", "the project: []", "folder: ['01']", "no network",
    ], done.stderr  # fmt: skip
    assert (folder / "01" / "made.txt").read_text() == "x"
    # Not from another folder either, and code on standard input works.
    done = subprocess.run([str(box), "-"], cwd=tmp_path, capture_output=True, text=True, input="1")
    assert done.returncode == 2
    done = subprocess.run(
        [str(box), "-"], cwd=folder, capture_output=True, text=True, input="print(6 * 7)"
    )
    assert done.stdout == "42\n"


@pytest.mark.docker
@pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")
async def test_the_reader_gets_only_what_does_not_fit_and_code_checks_the_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    kept, folder = tmp_path / "kept", tmp_path / "reader"
    monkeypatch.setattr(authors, "KEPT", kept)
    folder.mkdir()
    right, wrong = "def f(x): return x + 1\n", "def f(x): return x + 1 if x < 9 else x\n"
    sees, blind = "from a import f\nassert f(9) == 10\n", "from a import f\nassert f(1) == 2\n"
    odd = "from a import f\nassert f(1) == 3\n"  # Asks for something that the text does not say.
    for number, theirs in (("01", sees), ("02", blind), ("03", odd), ("04", odd)):
        for who, tests in (("first", sees), ("second", theirs)):
            task = kept / "b" / who / number
            (task / "right").mkdir(parents=True)
            (task / "right" / "a.py").write_text(right)
            (task / "tests.py").write_text(tests)
            (task / "task.json").write_text(json.dumps({"goal": "G", "by": who}))
            (task / "open.json").write_text("[]")
        (kept / "b" / "first" / number / "wrong-1").mkdir()
        (kept / "b" / "first" / number / "wrong-1" / "a.py").write_text(wrong)
    assert await authors.lay_out("b", folder) == 3
    assert sorted(path.name for path in folder.iterdir()) == ["02", "03", "04"]  # 01 fits.
    names = {"task.json", "open.json", "right-a", "right-b", "tests-a.py", "tests-b.py"}
    names |= {"what-happened.txt"}
    assert {path.name for path in (folder / "02").iterdir()} == {*names, "doubted-1"}
    assert {path.name for path in (folder / "03").iterdir()} == names
    assert json.loads((folder / "02" / "task.json").read_text())["by"] == "second"
    for number, final in (("02", sees), ("03", sees), ("04", odd)):
        told = {"outcome": "kept", "at_fault": ["tests-b"], "doubted": {}, "why": ""}
        if number == "02":
            told["doubted"] = {"doubted-1": "wrong"}
        (folder / number / "settled.json").write_text(json.dumps(told))
        (folder / number / "final.py").write_text(final)
        (folder / number / "right").mkdir()
        (folder / number / "right" / "a.py").write_text(right)
    folder.rename(kept / "b" / "settled")
    capsys.readouterr()
    await authors.settled("b")
    assert json.loads(capsys.readouterr().out) == {
        "tasks that were settled": 3,
        "at fault: tests-b": 3,
        "wrong answers that turned out right": 0,
        "wrong answers that the final tests catch": 2,
        "kept": 2,
        "dropped by code, because the final tests do not fit": 1,
    }
