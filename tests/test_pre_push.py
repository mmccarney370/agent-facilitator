"""The push check tests the working folder. So it must refuse unless that is the pushed commit."""

import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).parents[1] / "scripts" / "pre-push"
ZERO = "0" * 40


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args],
        cwd=repo, capture_output=True, text=True, check=True,
    )  # fmt: skip
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A small repository whose "checks" pass, and can be told to do something meanwhile."""
    (tmp_path / "scripts").mkdir()
    shutil.copy(HOOK, tmp_path / "scripts" / "pre-push")
    check = tmp_path / "scripts" / "check.sh"
    check.write_text('#!/bin/sh\n[ -f "$MEANWHILE" ] && sh "$MEANWHILE"\necho "all passed"\n')
    check.chmod(0o755)
    (tmp_path / "sandbox").mkdir()
    (tmp_path / "sandbox" / "package.json").write_text("{}\n")
    (tmp_path / ".gitignore").write_text("node_modules/\n")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "one")
    return tmp_path


def push(repo: Path, sha: str, meanwhile: str = "") -> subprocess.CompletedProcess[str]:
    script = repo.parent / f"{repo.name}-meanwhile.sh"
    script.write_text(meanwhile)
    return subprocess.run(
        ["sh", "scripts/pre-push", "origin", "url"],
        cwd=repo, input=f"refs/heads/main {sha} refs/heads/main {ZERO}\n",
        capture_output=True, text=True, check=False,
        env={"PATH": "/usr/bin:/bin", "MEANWHILE": str(script) if meanwhile else "/nowhere"},
    )  # fmt: skip


def test_the_commit_that_is_checked_out_and_clean_is_pushed(repo: Path) -> None:
    done = push(repo, git(repo, "rev-parse", "HEAD"))
    assert (done.returncode, done.stdout.strip()) == (0, "all passed")
    # What git ignores, such as installed packages, is not in the way.
    (repo / "sandbox" / "node_modules").mkdir()
    (repo / "sandbox" / "node_modules" / "x.js").write_text("")
    assert push(repo, git(repo, "rev-parse", "HEAD")).returncode == 0


def test_another_commit_than_the_tested_one_is_refused(repo: Path) -> None:
    first = git(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_text("a")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "two")
    done = push(repo, first)
    assert done.returncode == 1 and "would be tested" in done.stderr


@pytest.mark.parametrize(
    "path", ["new.py", "docs/new.md", "sandbox/extra.js", "sandbox/package.json", "README"]
)
def test_a_changed_or_new_file_anywhere_is_refused(repo: Path, path: str) -> None:
    (repo / path).parent.mkdir(exist_ok=True)
    (repo / path).write_text("changed\n")
    done = push(repo, git(repo, "rev-parse", "HEAD"))
    assert done.returncode == 1 and "the folder is not the commit" in done.stderr
    assert "all passed" not in done.stdout  # The checks did not even run.


@pytest.mark.parametrize(
    ("meanwhile", "why"),
    [
        ("echo x > late.txt", "it changed while the checks ran"),
        ("echo x >> sandbox/package.json", "it changed while the checks ran"),
        (
            "echo x > late.txt && git add -A && "
            "git -c user.name=t -c user.email=t@localhost commit -qm late",
            "HEAD moved while the checks ran",
        ),
    ],
)
def test_what_moves_while_the_checks_run_is_refused(repo: Path, meanwhile: str, why: str) -> None:
    done = push(repo, git(repo, "rev-parse", "HEAD"), meanwhile)
    assert done.returncode == 1 and why in done.stderr


def test_deleting_a_branch_needs_no_checks(repo: Path) -> None:
    (repo / "dirty").write_text("")
    done = push(repo, ZERO)
    assert done.returncode == 0 and "all passed" not in done.stdout
