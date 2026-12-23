"""Makes the only copy of a project that an agent may see.

An agent can read anything in its container without asking, so nothing secret may be in there.
The copy holds the files of one commit and no history, which leaves out everything git ignores and
everything that was ever deleted. It is then searched, and refused if anything looks like a secret.
"""

from __future__ import annotations

import io
import mmap
import re
import subprocess
import tarfile
from collections.abc import Iterable
from pathlib import Path


class SecretsFound(Exception):
    """Lists where, and never what."""


_NAMES = re.compile(
    r"(^|/)(\.env(\.(?!example$|sample$|template$)[^/]+)?|\.netrc|\.pgpass|id_(rsa|dsa|ecdsa|ed25519)"
    r"|\.pypirc|credentials(\.json)?|[^/]+\.(pem|key|p12|pfx|kdbx))$"
)
_TEXT = {
    "private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY",
    "AWS key": rb"\bAKIA[0-9A-Z]{16}\b",
    "GitHub token": rb"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})",
    "Anthropic key": rb"sk-ant-[A-Za-z0-9_-]{20,}",
    "API key": rb"\bsk-(?!ant-)[A-Za-z0-9_-]{20,}",
    "Stripe key": rb"\b[rs]k_live_[A-Za-z0-9]{16,}",
    "GitLab token": rb"\bglpat-[A-Za-z0-9_-]{20,}",
    "Hugging Face token": rb"\bhf_[A-Za-z0-9]{30,}",
    "npm token": rb"\bnpm_[A-Za-z0-9]{36}\b",
    "PyPI token": rb"\bpypi-AgE[A-Za-z0-9_-]{40,}",
    "Google key": rb"\bAIza[0-9A-Za-z_-]{35}",
    "Slack token": rb"\bxox[abprs]-[0-9A-Za-z-]{10,}",
    "Slack webhook": rb"\bhooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]{10,}",
    "signed token": rb"\beyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{10,}",
    # A login on this machine is a throwaway one for development.
    "password in a URL": rb"://[^/\s:@{}$<]+:[^/\s@{}$<]{3,}@(?!localhost\b|127\.0\.0\.1\b)",
    "quoted secret": rb"(?i)(api_?key|secret|password|token)[\"']?\s*[:=]\s*[\"'](?=[^\"']*\d)"
    rb"[A-Za-z0-9_\-/+=]{20,}[\"']",
    # As in a file of settings: NAME=value or name: value, and nothing else on the line.
    "unquoted secret": rb"(?im)^[ \t]*(export[ \t]+)?[\w.-]*(api_?key|secret|password|token)[\w-]*"
    rb"[ \t]*[:=][ \t]*(?=[^\s]*\d)[A-Za-z0-9_\-/+=]{20,}[ \t\r]*$",
}
_PATTERNS = {name: re.compile(pattern) for name, pattern in _TEXT.items()}


def find_secrets(folder: Path, names: Iterable[Path] | None = None) -> list[str]:
    """Where something looks like a secret, and which kind. Never what it is.

    `names` are the files that would be copied, if that is not everything in the folder. A link is
    copied as a link, so what it points to stays outside.
    """
    found = []
    if names is None:
        names = (path.relative_to(folder) for path in folder.rglob("*"))
    for one in sorted(names):
        path, name = folder / one, one.as_posix()
        shown = name if name.isprintable() else ascii(name)
        if _NAMES.search(name):
            found.append(f"{shown}: secret by name")
        if path.is_file() and not path.is_symlink() and path.stat().st_size:
            found += [f"{shown}: {kind}" for kind in _kinds(path)]
    return found


def _kinds(path: Path) -> list[str]:
    with path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        # Some editors save text with two bytes for each letter.
        wide = data[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\0" in data[:2]
        text = data[:].replace(b"\0", b"") if wide else data
        return [kind for kind, pattern in _PATTERNS.items() if pattern.search(text)]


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
