import subprocess
from pathlib import Path

import pytest
from pydantic import SecretStr

from facilitator.agents.sandboxed import CodeWouldLeave, NoLimit, sandboxed_claude, sandboxed_codex
from facilitator.workspace.credential_proxy import ANTHROPIC, OPENAI
from facilitator.workspace.fresh_copy import SecretsFound, find_secrets, fresh_copy

FAKE_KEY = "sk-" + "a1" * 15


def git(repo: Path, *args: str) -> None:
    who = ["-c", "user.name=t", "-c", "user.email=t@localhost"]
    subprocess.run(["git", "-C", str(repo), *who, *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A project with a secret in an ignored file, and another that was committed and deleted."""
    folder = tmp_path / "project"
    folder.mkdir()
    git(folder, "init", "--quiet")
    (folder / "old.py").write_text(f"KEY = '{FAKE_KEY}'")
    git(folder, "add", ".")
    git(folder, "commit", "-m", "oops")
    (folder / "old.py").unlink()
    (folder / ".gitignore").write_text(".env\n")
    (folder / ".env").write_text(FAKE_KEY)
    (folder / ".env.example").write_text("DB=postgres://dev:devpass@localhost/dev\n")
    git(folder, "add", ".")
    git(folder, "commit", "-m", "fixed")
    return folder


def test_leaves_out_ignored_files_and_history(repo: Path, tmp_path: Path) -> None:
    copy = tmp_path / "copy"
    commit = fresh_copy(repo, copy)
    assert len(commit) == 40
    assert {path.name for path in copy.iterdir()} == {".gitignore", ".env.example"}


def test_refuses_a_copy_with_a_secret_and_does_not_repeat_it(repo: Path, tmp_path: Path) -> None:
    with pytest.raises(SecretsFound, match=r"old\.py: API key") as caught:
        fresh_copy(repo, tmp_path / "copy", "HEAD~1")
    assert FAKE_KEY not in str(caught.value)


@pytest.mark.parametrize(
    ("name", "text", "secret"),
    [
        (".env", "", True),
        ("deploy/.env.production", "", True),
        ("server.pem", "", True),
        ("a.yml", "url: postgres://admin:hunter22@db.example.com/x", True),
        ("a.py", 'api_key = "Zx81mPq02LrT55vNw7Yb"', True),
        ("a.md", "https://hooks.slack.com/" + "services/T0AB/B0CD/" + "x1" * 12, True),
        ("a.md", "https://hooks.slack.com/services/T.../B.../...", False),
        ("a.py", "secret = config.client_secret_value_here", False),
        ("a.py", 'token = "a_long_name_without_digits"', False),
    ],
)
def test_what_counts_as_a_secret(tmp_path: Path, name: str, text: str, secret: bool) -> None:
    (tmp_path / name).parent.mkdir(exist_ok=True)
    (tmp_path / name).write_text(text)
    assert bool(find_secrets(tmp_path)) == secret


async def test_code_goes_to_a_cloud_model_only_if_allowed(tmp_path: Path) -> None:
    with pytest.raises(CodeWouldLeave, match=r"api\.anthropic\.com"):
        async with sandboxed_claude(tmp_path, ANTHROPIC, SecretStr("x")):
            pass
    with pytest.raises(CodeWouldLeave, match=r"api\.openai\.com"):
        async with sandboxed_codex(tmp_path, OPENAI, SecretStr("x"), "m"):
            pass


async def test_a_cloud_model_needs_a_spending_limit(tmp_path: Path) -> None:
    with pytest.raises(NoLimit, match=r"api\.anthropic\.com may cost money"):
        async with sandboxed_claude(tmp_path, ANTHROPIC, SecretStr("x"), cloud=True):
            pass
    with pytest.raises(NoLimit, match=r"api\.openai\.com may cost money"):
        async with sandboxed_codex(tmp_path, OPENAI, SecretStr("x"), "m", cloud=True):
            pass
