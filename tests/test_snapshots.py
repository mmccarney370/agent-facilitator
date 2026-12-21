import os
from pathlib import Path

import pytest

from facilitator.workspace.snapshots import Snapshots, changed_lines, replace_contents


@pytest.fixture
def work(tmp_path: Path) -> Path:
    folder = tmp_path / "work"
    (folder / "pkg").mkdir(parents=True)
    (folder / "a.py").write_text("one\ntwo\n")
    (folder / "pkg" / "b.py").write_text("three\n")
    return folder


def contents(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): p.read_text() for p in folder.rglob("*") if p.is_file()}


def test_each_verified_stop_can_be_undone_alone(work: Path, tmp_path: Path) -> None:
    record = Snapshots(tmp_path / "record")
    record.start(work)
    (work / "a.py").write_text("bad\n")
    bad = record.accept(work, "bad stretch")
    (work / "pkg" / "b.py").unlink()
    (work / "c.py").write_text("good\n")
    record.accept(work, "good stretch")
    record.roll_back(bad)
    record.restore(work)
    assert contents(work) == {"a.py": "one\ntwo\n", "c.py": "good\n"}


def test_the_agent_cannot_change_what_is_recorded(work: Path, tmp_path: Path) -> None:
    """Git settings, hooks and ignore rules in the work have no effect."""
    record = Snapshots(tmp_path / "record")
    record.start(work)
    hooks = work / ".git" / "hooks"
    hooks.mkdir(parents=True)
    marker = tmp_path / "hook-ran"
    for name in ("pre-commit", "post-commit"):
        (hooks / name).write_text(f"#!/bin/sh\ntouch '{marker}'\n")
        (hooks / name).chmod(0o755)
    (work / ".gitignore").write_text("hidden.py\n")
    (work / ".gitattributes").write_text("* text eol=crlf\n")
    (work / "hidden.py").write_text("x\n")
    record.accept(work, "tricks")
    assert not marker.exists()
    (work / "hidden.py").write_text("changed\n")
    record.accept(work, "more")
    record.roll_back(record.head())
    assert (record.verified / "hidden.py").read_bytes() == b"x\n"
    assert not (record.verified / ".git").exists()


def test_links_are_kept_as_links(work: Path, tmp_path: Path) -> None:
    secret = tmp_path / "secret"
    secret.mkdir()
    (secret / "key").write_text("private")
    (work / "folder").symlink_to(secret)
    (work / "file").symlink_to(secret / "key")
    copy = tmp_path / "copy"
    replace_contents(work, copy)
    assert os.readlink(copy / "folder") == str(secret)
    assert (copy / "file").is_symlink()
    replace_contents(tmp_path / "empty", work)  # Clearing the copy must not reach through a link.
    assert (secret / "key").read_text() == "private"


def test_counts_changed_lines(work: Path, tmp_path: Path) -> None:
    before = tmp_path / "before"
    replace_contents(work, before)
    assert changed_lines(before, work) == 0
    (work / "a.py").write_text("one\nTWO\n")
    (work / "new.py").write_text("x\n" * 5)
    (work / "empty.py").touch()
    (work / "pkg" / "b.py").unlink()
    (work / "node_modules").mkdir()
    (work / "node_modules" / "big.js").write_text("x\n" * 999)
    assert changed_lines(before, work) == 2 + 5 + 1 + 1
