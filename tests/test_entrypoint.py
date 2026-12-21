"""The sandbox entrypoint, run on the host because its forwarding needs no container."""

import asyncio
import os
import shutil
import socket
import sys
from pathlib import Path

import pytest

NODE = os.environ.get("FACILITATOR_NODE") or shutil.which("node")
ENTRYPOINT = Path(__file__).parents[1] / "sandbox/entrypoint.mjs"

pytestmark = pytest.mark.skipif(NODE is None, reason="needs Node")


async def run(*argv: str, **env: str) -> tuple[int | None, str]:
    assert NODE is not None
    process = await asyncio.create_subprocess_exec(
        NODE, str(ENTRYPOINT), *argv, stdout=asyncio.subprocess.PIPE, env=env
    )
    output, _ = await asyncio.wait_for(process.communicate(), 15)
    return process.returncode, output.decode()


async def test_forwards_to_the_socket_and_passes_the_exit_code(tmp_path: Path) -> None:
    async def echo(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.write(b"proxy saw " + await reader.readline())
        writer.close()

    path = tmp_path / "proxy.sock"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    script = (
        "import socket, sys\n"
        f"s = socket.create_connection(('127.0.0.1', {port}))\n"
        "s.sendall(b'hello\\n'); print(s.recv(100).decode()); sys.exit(7)"
    )
    async with await asyncio.start_unix_server(echo, path):
        code, output = await run(
            sys.executable, "-c", script, ENTRYPOINT_SOCKET=str(path), ENTRYPOINT_PORT=str(port)
        )
    assert (code, output.strip()) == (7, "proxy saw hello")


async def test_runs_without_a_socket_and_reports_a_missing_command(tmp_path: Path) -> None:
    missing = str(tmp_path / "none.sock")
    assert (await run(sys.executable, "-c", "print(1)", ENTRYPOINT_SOCKET=missing))[1] == "1\n"
    assert (await run("/no/such/agent", ENTRYPOINT_SOCKET=missing))[0] == 127
