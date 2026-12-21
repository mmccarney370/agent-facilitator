from pathlib import Path

import pytest

from facilitator.workspace.sandbox import PROXY_DIR, WORKSPACE, Sandbox


@pytest.fixture(autouse=True)
def ordinary_user(monkeypatch: pytest.MonkeyPatch) -> None:
    """The sandbox refuses to run as root, but these tests start nothing and may run as root."""
    monkeypatch.setattr("os.getuid", lambda: 1000)


def test_root_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("os.getuid", lambda: 0)
    with pytest.raises(RuntimeError, match="root"):
        Sandbox(tmp_path).run_args("n", ["agent"], {})


def test_container_is_locked_down(tmp_path: Path) -> None:
    clone, sockets = tmp_path / "clone", tmp_path / "sockets"
    clone.mkdir()
    sockets.mkdir()
    args = Sandbox(clone, sockets).run_args("n", ["agent", "--acp"], {"KEY": "placeholder"})
    line = " ".join(args)
    for flag in (
        "--network none", "--cap-drop ALL", "--security-opt no-new-privileges", "--read-only",
        "--pids-limit", "--memory ",
    ):  # fmt: skip
        assert flag in line
    mounts = [args[i + 1] for i, arg in enumerate(args) if arg == "--mount"]
    assert mounts == [
        f"type=bind,source={clone},target={WORKSPACE}",
        f"type=bind,source={sockets},target={PROXY_DIR},readonly",
    ]
    assert args[-2:] == ["agent", "--acp"]


def test_host_environment_stays_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOME_API_KEY", "secret")
    command = Sandbox(tmp_path).command(["agent"], {})
    assert "secret" not in str(command.argv) + str(command.env)


def test_rejects_paths_that_would_inject_mount_options(tmp_path: Path) -> None:
    clone = tmp_path / "a,readonly=false"
    clone.mkdir()
    with pytest.raises(ValueError, match="comma"):
        Sandbox(clone).run_args("n", ["agent"], {})


def test_project_tools_are_read_only(tmp_path: Path) -> None:
    packages = tmp_path / "packages"
    packages.mkdir()
    sandbox = Sandbox(tmp_path, tools={"/packages": packages}, settings={"PYTHONPATH": "/packages"})
    args = sandbox.run_args("n", ["agent"], {})
    assert f"type=bind,source={packages},target=/packages,readonly" in args
    assert "PYTHONPATH=/packages" in args
