"""Keeps verified copies of the work in a git repository that the agent cannot see.

Git never runs inside the agent's folder, which could hold hooks or settings that the agent
planted. Files are copied out first, and git is told to ignore any settings found among them.
"""

from __future__ import annotations

import filecmp
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from collections import Counter
from collections.abc import Callable, Collection, Iterator
from pathlib import Path

# Made by tools and not part of the work. Named here, because the agent can edit .gitignore.
SKIP = frozenset(
    {
        ".git",
        "__pycache__",
        ".venv",
        "node_modules",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".hypothesis",
        ".coverage",
        "htmlcov",
    }
)

MAX_READ = 10_000_000


def _files(root: Path, skip: Collection[str]) -> Iterator[Path]:
    """Files and links below `root`, as relative paths. Links are never followed."""
    for folder, folders, names in os.walk(root):
        links = [name for name in folders if Path(folder, name).is_symlink()]
        folders[:] = [name for name in folders if name not in skip and name not in links]
        for name in [*names, *links]:
            path = Path(folder, name)
            if name not in skip and (path.is_symlink() or path.is_file()):
                yield path.relative_to(root)


def all_files(root: Path) -> Iterator[Path]:
    return _files(root, SKIP)


def same_file(a: Path, b: Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and a.readlink() == b.readlink()
    return a.is_file() and b.is_file() and filecmp.cmp(a, b)


def _lines(path: Path) -> Counter[bytes]:
    if path.is_symlink():
        return Counter([os.fsencode(path.readlink())])
    if path.is_file() and path.stat().st_size > MAX_READ:
        return Counter({b"": path.stat().st_size // 40})  # Too big to read, so estimate.
    return Counter(path.read_bytes().splitlines()) if path.is_file() else Counter()


def changed_files(before: Path, after: Path, skip: Collection[str] = SKIP) -> list[Path]:
    """Files that were added, removed or changed, as relative paths."""
    names = {*_files(before, skip), *_files(after, skip)}
    return sorted(name for name in names if not same_file(before / name, after / name))


def added_lines(before: Path, after: Path) -> list[bytes]:
    """Lines of one file that were not in it before. A file over `MAX_READ` is not read."""
    return list((_lines(after) - _lines(before)).elements()) if _readable(after) else []


def _readable(path: Path) -> bool:
    return path.is_symlink() or (path.is_file() and path.stat().st_size <= MAX_READ)


def changed_lines(before: Path, after: Path, skip: Collection[str] = SKIP) -> int:
    """Lines added plus lines removed. Moving a line within a file does not count."""
    total = 0
    for name in changed_files(before, after, skip):
        was, now = _lines(before / name), _lines(after / name)
        # A change that this cannot see as lines, such as a new empty file, counts as one.
        total += max((was - now).total() + (now - was).total(), 1)
    return total


def replace_contents(source: Path, target: Path, skip: Collection[str] = SKIP) -> None:
    """Make `target` hold exactly the files in `source`, apart from skipped names."""
    target.mkdir(parents=True, exist_ok=True)
    for name in list(_files(target, skip)):
        (target / name).unlink()
    for name in _files(source, skip):
        goal = target / name
        if goal.is_dir() and not goal.is_symlink():
            shutil.rmtree(goal)  # Only empty folders and skipped names are left in it.
        goal.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, goal, follow_symlinks=False)


class Snapshots:
    """`verified` is always a plain copy of the last commit on the run branch."""

    def __init__(self, folder: Path, skip: Collection[str] = SKIP) -> None:
        self.verified = folder / "verified"
        self._git_dir = folder / "record.git"
        self._skip = skip

    def _git(self, *args: str) -> str:
        env = {
            "PATH": os.environ["PATH"],
            "GIT_DIR": str(self._git_dir),
            "GIT_WORK_TREE": str(self.verified),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
        for role in ("AUTHOR", "COMMITTER"):
            env |= {f"GIT_{role}_NAME": "facilitator", f"GIT_{role}_EMAIL": "facilitator@localhost"}
        done = subprocess.run(  # noqa: S603
            ["git", "-c", "core.hooksPath=" + os.devnull, *args],  # noqa: S607
            env=env, cwd=self.verified, capture_output=True, text=True, check=False,
        )  # fmt: skip
        if done.returncode:
            raise RuntimeError(f"git {args[0]} failed: {done.stderr.strip()}")
        return done.stdout.strip()

    def start(self, source: Path) -> str:
        replace_contents(source, self.verified, self._skip)
        self._git("init", "--quiet", "--initial-branch=run")
        # This file outranks any .gitattributes in the work, which could change what is stored.
        info = self._git_dir / "info"
        info.mkdir(exist_ok=True)
        (info / "attributes").write_text(
            "* -text -filter -ident -working-tree-encoding merge -export-ignore -export-subst\n"
        )
        return self._commit("Starting point")

    def recover(self) -> None:
        """Put `verified` back to the last commit, if a run was cut off while it was committing.

        Only for the one run that uses this folder: it removes the locks that git left behind.
        """
        for lock in self._git_dir.rglob("*.lock"):
            lock.unlink()
        self._git("reset", "--quiet", "--hard")
        self._git("clean", "--quiet", "-ffdx")

    def _commit(self, message: str) -> str:
        self._git("add", "--all", "--force", ".")
        self._git("commit", "--quiet", "--allow-empty", "--message", message)
        return self.head()

    def head(self) -> str:
        return self._git("rev-parse", "HEAD")

    def accept(self, work: Path, message: str | Callable[[str], str]) -> str:
        """Commit a verified copy of the work. The message may need git's name for the files."""
        replace_contents(work, self.verified, self._skip)
        if not isinstance(message, str):
            self._git("add", "--all", "--force", ".")
            message = message(self._git("write-tree"))
        return self._commit(message)

    def undo_tree(self, commit: str, head: str = "HEAD") -> str | None:
        """Git's name for the files that undoing a commit gives, or None if it cannot tell.

        Nothing is written to the files or the history.
        """
        try:
            return self._git(
                "merge-tree", "--write-tree", f"--merge-base={commit}", head, f"{commit}^"
            )
        except RuntimeError:
            return None  # Later work changed the same lines, or there is no such commit.

    def write_tree(self, tree: str, folder: Path) -> None:
        """Write stored files to a folder, so that they can be checked before they are committed."""
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="facilitator-tree-") as temp:
            packed = Path(temp, "files.tar")
            self._git("archive", "--format=tar", f"--output={packed}", tree)
            with tarfile.open(packed) as files:
                files.extractall(folder, filter="tar")

    def left_of(self, commits: Collection[str], at: str) -> list[str]:
        """The lines that these commits wrote and that are still in the files at another commit.

        Lines that were moved are followed. What the commits deleted, and lines that somebody else
        changed since, are not found.
        """
        names = set[str]()
        for commit in commits:
            text = self._git("diff", "--name-only", "-z", "--no-renames", f"{commit}^", at)
            names |= {name for name in text.split("\0") if name}
        there = set(self._git("ls-tree", "-r", "-z", "--name-only", at).split("\0"))
        found = []
        for name in sorted(names & there):
            text = self._git("blame", "-M", "-C", "--line-porcelain", at, "--", name)
            writer, number = "", ""
            for line in text.split("\n"):
                if line.startswith("\t"):
                    if writer in commits and line.strip():
                        found.append(f"{name}:{number}: {line[1:].strip()[:200]}")
                elif match := re.match(r"([0-9a-f]{40}) \d+ (\d+)", line):
                    writer, number = match[1], match[2]
        return found

    def roll_back(self, commit: str, message: str = "") -> str:
        """Undo one verified stop with a new commit, keeping the ones after it."""
        try:
            self._git("revert", "--no-edit", commit)
        except RuntimeError:
            self._git("revert", "--abort")
            raise
        if message:
            self._git("commit", "--quiet", "--amend", "--allow-empty", "--message", message)
        return self.head()

    def commits(self) -> list[tuple[str, str, str]]:
        """The name, the files' name and the message of every commit, the oldest first."""
        text = self._git("log", "-z", "--reverse", "--format=%H%x00%T%x00%B")
        # No message can contain a zero byte, so it is safe to split on.
        parts = text.removesuffix("\0").split("\0")
        return [
            (name, tree, message.strip("\n"))
            for name, tree, message in zip(parts[::3], parts[1::3], parts[2::3], strict=True)
        ]

    def restore(self, target: Path) -> None:
        """Put the last verified files back into the agent's folder."""
        replace_contents(self.verified, target, self._skip)
