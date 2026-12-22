"""Which single commands an agent may run: taken apart into words, never matched as text."""

from typing import Any

import pytest
from pydantic import ValidationError

from facilitator.agents.base import ToolCall
from facilitator.policy.charter import Charter

RULES = [["python3", "-m", "unittest", "..."], ["python3", "*.py"], ["make", "test"], ["ls", "..."]]
CHARTER = Charter.model_validate({"commands": RULES})


def asks(command: Any, **more: Any) -> str:
    call = ToolCall(id="1", kind="execute", title="ls", raw_input={"command": command} | more)
    return CHARTER.refuses(call)


@pytest.mark.parametrize(
    "command",
    [
        "make test",
        "python3 -m unittest",
        "python3 -m unittest discover -s tests",
        "python3 'my game.py'",
        "ls 'a;b' \"c && d\"",
        ["make", "test"],
        ["bash", "-lc", "make test"],  # Codex wraps every command like this.
    ],
)
def test_what_the_owner_listed_runs(command: Any) -> None:
    assert asks(command) == ""


@pytest.mark.parametrize(
    "command",
    [
        "make test && git push",
        "make test; git push",
        "make test\ngit push",
        "make test | sh",
        "ls x\ngit push",
        'ls "a" ; git push',
        "ls 'a' ; git push",
        "make test &",
        "make test > /etc/x",
        "make test < x",
        "ls $(git push)",
        "ls `git push`",
        'ls "$(git push)"',
        'ls "`git push`"',
        "ls $HOME",
        "(make test)",
        "ls 'open",
        "A=1 make test",
        "env make test",
        "/bin/sh -c 'make test'",
        "xargs make test",
        "make test all",
        "make",
        "git push",
        "/tmp/make test",
        "",
        "   ",
        ["bash", "-lc", "make test && git push"],
        ["bash", "x.sh"],
        ["make", "test && git push"],
        ["make", 1],
        None,
        17,
    ],
)
def test_everything_else_does_not(command: Any) -> None:
    assert asks(command)


def test_an_escaped_quote_does_not_hide_a_second_command() -> None:
    assert asks(r"ls \" ; git push \"")
    assert asks(r"ls '\' ; git push")
    assert asks(r'ls "\" ; x"') == ""


def test_nothing_runs_in_the_background_and_the_title_is_no_evidence() -> None:
    assert asks("make test", run_in_background=True)
    assert CHARTER.refuses(ToolCall(id="1", kind="execute", title="make test"))


def test_without_a_list_it_is_not_decided_here_and_an_empty_one_allows_nothing() -> None:
    call = ToolCall(id="1", kind="execute", raw_input={"command": "make test"})
    assert Charter().refuses(call) == ""
    assert Charter(commands=()).refuses(call)
    assert CHARTER.refuses(call.model_copy(update={"kind": "edit"})) == ""


@pytest.mark.parametrize("rule", [[], ["..."], ["*", "x"], ["sh", "x"], ["sudo", "..."], ["a b;c"]])
def test_a_list_that_would_allow_anything_is_refused(rule: list[str]) -> None:
    with pytest.raises(ValidationError):
        Charter.model_validate({"commands": [rule]})


def test_the_agent_is_told_what_it_may_run() -> None:
    assert "make test; " in CHARTER.brief() and "one at a time" in CHARTER.brief()
    assert "none at all" in Charter(commands=()).brief()
