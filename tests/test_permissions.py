import pytest

from facilitator.agents.base import ToolCall, ToolKind
from facilitator.policy.permissions import EditsWithinRoot


@pytest.mark.parametrize(
    ("kind", "paths", "expected"),
    [
        ("edit", ("/workspace/a.py",), "allow"),
        ("edit", ("src/a.py",), "allow"),
        ("edit", ("/workspace/a.py", "/etc/passwd"), "deny"),
        ("edit", ("/workspace/../etc/passwd",), "deny"),
        ("edit", ("/workspace-other/a.py",), "deny"),
        ("edit", (), "deny"),
        ("execute", ("/workspace/a.py",), "deny"),
        ("other", ("/workspace/a.py",), "deny"),
    ],
)
def test_edits_within_root(kind: ToolKind, paths: tuple[str, ...], expected: str) -> None:
    assert EditsWithinRoot("/workspace")(ToolCall(id="1", kind=kind, paths=paths)) == expected
