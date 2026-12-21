"""Makes the only copy of a project that an agent may see.

An agent can read anything in its container without asking, so nothing secret may be in there.
The copy holds the files of one commit and no history, which leaves out everything git ignores and
everything that was ever deleted. It is then searched, and refused if anything looks like a secret.
"""

from __future__ import annotations

import io
import re
import subprocess
import tarfile
from pathlib import Path


class SecretsFound(Exception):
    """Lists where, and never what."""


_NAMES = re.compile(
    r"(^|/)(\.env(\.(?!example$|sample$|template$)[^/]+)?|\.netrc|\.pgpass|id_(rsa|dsa|ecdsa|ed25519)"
    r"|credentials(\.json)?|[^/]+\.(pem|key|p12|pfx|kdbx))$"
)
_TEXT = {
    "private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY",
    "AWS key": rb"\bAKIA[0-9A-Z]{16}\b",
    "GitHub token": rb"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})",
    "API key": rb"\bsk-[A-Za-z0-9_-]{20,}",
    "Google key": rb"\bAIza[0-9A-Za-z_-]{35}",
    "Slack token": rb"\bxox[abprs]-[0-9A-Za-z-]{10,}",
    "Slack webhook": rb"\bhooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]{10,}",
    "signed token": rb"\beyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{10,}",
    # A login on this machine is a throwaway one for development.
    "password in a URL": rb"://[^/\s:@{}$<]+:[^/\s@{}$<]{3,}@(?!localhost\b|127\.0\.0\.1\b)",
    "quoted secret": rb"(?i)(api_?key|secret|password|token)[\"']?\s*[:=]\s*[\"'](?=[^\"']*\d)"
    rb"[A-Za-z0-9_\-/+=]{20,}[\"']",
}
_PATTERNS = {name: re.compile(pattern) for name, pattern in _TEXT.items()}


def find_secrets(folder: Path) -> list[str]:
    found = []
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if _NAMES.search(name):
            found.append(f"{name}: secret by name")
        if path.is_file() and not path.is_symlink():
            data = path.read_bytes()
            found += [
                f"{name}: {kind}" for kind, found_in in _PATTERNS.items() if found_in.search(data)
            ]
    return found


def fresh_copy(repository: Path, target: Path, commit: str = "HEAD") -> str:
    """Copy one commit's files into the new folder `target`. Returns the full commit id."""
    git = ["git", "-C", str(repository)]
    resolve = [*git, "rev-parse", "--verify", f"{commit}^{{commit}}"]
    full = subprocess.run(resolve, check=True, capture_output=True, text=True).stdout.strip()  # noqa: S603
    archive = subprocess.run([*git, "archive", full], check=True, capture_output=True).stdout  # noqa: S603
    target.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        files.extractall(target, filter="data")
    if found := find_secrets(target):
        raise SecretsFound("\n".join(found))
    return full
