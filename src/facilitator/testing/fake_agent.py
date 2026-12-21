"""A scripted agent that speaks ACP, for testing the facilitator without a model.

    python fake_agent.py BEHAVIOUR

It uses only the standard library and does not import the ACP SDK, so it checks our client
against the wire format and can also break the rules.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

BEHAVIOURS = (
    "edit", "outside", "lazy", "hang", "stubborn", "crash", "big", "garbage", "bad-version",
    "error", "always-only", "env", "modes",
)  # fmt: skip


def send(**message: Any) -> None:
    print(json.dumps({"jsonrpc": "2.0", **message}), flush=True)


def receive() -> dict[str, Any]:
    line = sys.stdin.readline()
    if not line:
        sys.exit(0)
    message: dict[str, Any] = json.loads(line)
    return message


def update(session: str, kind: str, /, **fields: Any) -> None:
    send(
        method="session/update",
        params={"sessionId": session, "update": {"sessionUpdate": kind, **fields}},
    )


def say(session: str, text: str) -> None:
    update(session, "agent_message_chunk", content={"type": "text", "text": text})


def edit(session: str, path: Path, option_kinds: tuple[str, ...]) -> str:
    """Ask to write a file, and write it only if allowed. Returns the stop reason."""
    update(
        session, "tool_call", toolCallId="call-1", title=f"Write {path.name}", kind="edit",
        status="pending", locations=[{"path": str(path)}],
    )  # fmt: skip
    options = [{"optionId": kind, "name": kind, "kind": kind} for kind in option_kinds]
    send(
        id="ask-1",
        method="session/request_permission",
        params={"sessionId": session, "toolCall": {"toolCallId": "call-1"}, "options": options},
    )
    cancelled = False
    while (message := receive()).get("id") != "ask-1":
        cancelled |= message.get("method") == "session/cancel"
    outcome = message["result"]["outcome"]
    if cancelled:
        return "cancelled"
    allowed = str(outcome.get("optionId", "")).startswith("allow")
    if allowed:
        path.write_text("hello from the fake agent\n")
    status = "completed" if allowed else "failed"
    update(session, "tool_call_update", toolCallId="call-1", status=status)
    say(session, f"picked {outcome.get('optionId')}")
    return "end_turn"


def run_turn(behaviour: str, session: str, cwd: Path) -> dict[str, Any]:
    every_option = ("allow_always", "allow_once", "reject_once", "reject_always")
    result: dict[str, Any] = {"stopReason": "end_turn"}
    match behaviour:
        case "edit":
            result["stopReason"] = edit(session, cwd / "hello.txt", every_option)
            result["usage"] = {"totalTokens": 15, "inputTokens": 10, "outputTokens": 5}
        case "outside":
            edit(session, cwd / ".." / "escaped.txt", every_option)
        case "always-only":
            edit(session, cwd / "hello.txt", ("allow_always", "reject_always"))
        case "lazy":
            say(session, "All done, everything works!")
        case "hang":
            while receive().get("method") != "session/cancel":
                pass
            result["stopReason"] = "cancelled"
        case "stubborn":
            # Ignores the cancel and has a child process that would outlive it.
            child = subprocess.Popen(["sleep", "300"])
            say(session, str(child.pid))
            time.sleep(300)
        case "crash":
            say(session, "about to crash")
            print("fatal: simulated crash", file=sys.stderr, flush=True)
            os._exit(3)
        case "big":
            say(session, "x" * 1_000_000)
            print("noise " * 100_000, file=sys.stderr, flush=True)
        case "garbage":
            print("this is not JSON", flush=True)
            say(session, "still here")
        case "env":
            say(session, json.dumps(dict(os.environ)))
    return result


def main() -> None:
    behaviour = sys.argv[1] if len(sys.argv) > 1 else ""
    if behaviour not in BEHAVIOURS:
        sys.exit(f"behaviour must be one of: {', '.join(BEHAVIOURS)}")
    cwd = Path.cwd()
    sessions = 0
    mode = "auto"
    while True:
        message = receive()
        method, request_id = message.get("method"), message.get("id")
        if request_id is None:
            continue
        match method:
            case "initialize":
                version = 99 if behaviour == "bad-version" else 1
                info = {"name": f"fake-{behaviour}", "version": "1.0"}
                send(id=request_id, result={"protocolVersion": version, "agentInfo": info})
            case "session/new":
                sessions += 1
                cwd = Path(message["params"]["cwd"])
                created: dict[str, Any] = {"sessionId": f"fake-session-{sessions}"}
                if behaviour == "modes":
                    offered = [{"id": name, "name": name} for name in ("auto", "ask")]
                    created["modes"] = {"currentModeId": mode, "availableModes": offered}
                send(id=request_id, result=created)
            case "session/set_mode":
                mode = message["params"]["modeId"]
                send(id=request_id, result={})
            case "session/prompt" if behaviour == "modes":
                say(message["params"]["sessionId"], mode)
                send(id=request_id, result={"stopReason": "end_turn"})
            case "session/prompt" if behaviour == "error":
                send(id=request_id, error={"code": -32000, "message": "model unavailable"})
            case "session/prompt":
                result = run_turn(behaviour, message["params"]["sessionId"], cwd)
                send(id=request_id, result=result)
            case _:
                send(id=request_id, error={"code": -32601, "message": "method not found"})


if __name__ == "__main__":
    main()
