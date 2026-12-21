"""Finds what this machine can use, and keeps the owner's choice of agent and models for a project.

It looks for coding agents on the PATH, model servers on this machine, and the GPU and memory. It
contacts no other machine unless the owner names it, and lists cloud models only if the project
allows them. It runs nothing but `--version` and `nvidia-smi`, and changes nothing.

A reviewing model that has not passed its bar on this machine can be chosen, but it then works in
shadow mode only: its verdicts are recorded and change nothing.
"""

from __future__ import annotations

import itertools
import json
import os
import shutil
import subprocess
import tomllib
import urllib.error
import urllib.request
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

ROLES = ("check_writer", "reviewer", "proofreader")
Role = Literal["check_writer", "reviewer", "proofreader"]

# Coding agents by the program that starts them.
AGENTS = {
    "claude": "Claude Code",
    "codex": "Codex",
    "qwen": "Qwen Code",
    "gemini": "Gemini CLI",
    "opencode": "OpenCode",
    "aider": "Aider",
    "goose": "Goose",
    "crush": "Crush",
    "cursor-agent": "Cursor CLI",
    "kimi": "Kimi CLI",
}
# Where each kind of server listens by default, on this machine.
SERVERS = (
    ("Ollama", "127.0.0.1:11434"),
    ("llama.cpp", "127.0.0.1:8080"),
    ("LM Studio", "127.0.0.1:1234"),
    ("vLLM", "127.0.0.1:8000"),
)
# Shown only if the project allows cloud models, and only for a provider whose key is set.
CLOUD = {
    "ANTHROPIC_API_KEY": (
        "Anthropic",
        ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"),
    ),
}


def home() -> Path:
    return Path(os.environ.get("FACILITATOR_HOME", Path.home() / ".local/share/agent-facilitator"))


@dataclass(frozen=True)
class Agent:
    program: str
    name: str
    path: str
    version: str


@dataclass(frozen=True)
class Model:
    name: str
    where: str  # "Ollama at 127.0.0.1:11434", or "Anthropic (cloud)".
    size: int = 0  # Bytes on disk, 0 if unknown.
    digest: str = ""
    cloud: bool = False

    @property
    def key(self) -> str:
        return f"{self.name}@{self.digest[:12]}" if self.digest else self.name


@dataclass(frozen=True)
class Hardware:
    gpus: tuple[tuple[str, int, int], ...]  # Name, total and free memory in MiB.
    ram: int  # MiB.
    ram_free: int

    def fit(self, model: Model) -> str:
        if model.cloud or not model.size:
            return ""
        mib = model.size // 2**20
        largest = max((free for _, _, free in self.gpus), default=0)
        if mib < largest * 0.9:
            return "fits in GPU memory free now"
        if self.gpus and mib < max(total for _, total, _ in self.gpus) * 0.9:
            return "fits in GPU memory once it is free"
        return "partly in RAM, slower" if mib < self.ram_free else "too large for free memory"


@dataclass(frozen=True)
class Found:
    agents: tuple[Agent, ...]
    models: tuple[Model, ...]
    hardware: Hardware
    servers: tuple[str, ...] = field(default=())  # Where a server answered.


def _run(args: Sequence[str], seconds: float = 5) -> str:
    try:
        done = subprocess.run(  # noqa: S603 - a program found on this machine
            list(args), capture_output=True, text=True, timeout=seconds, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def agents() -> tuple[Agent, ...]:
    paths = {program: shutil.which(program) for program in AGENTS}
    present = [(program, path) for program, path in paths.items() if path]
    with ThreadPoolExecutor() as pool:
        versions = pool.map(lambda found: _run([found[1], "--version"]), present)
    return tuple(
        Agent(program, AGENTS[program], path, (version.splitlines() or ["version unknown"])[0])
        for (program, path), version in zip(present, versions, strict=True)
    )


def _get(url: str, seconds: float) -> object | None:
    try:
        with urllib.request.urlopen(url, timeout=seconds) as reply:  # noqa: S310 - http only
            result: object = json.load(reply)
            return result
    except (OSError, ValueError, urllib.error.URLError):
        return None


def _server(kind: str, address: str, seconds: float = 1.5) -> list[Model] | None:
    base = f"http://{address}"
    where = f"{kind} at {address}"
    tags = _get(f"{base}/api/tags", seconds)
    if isinstance(tags, dict) and isinstance(tags.get("models"), list):
        return [
            Model(m["name"], f"Ollama at {address}", int(m.get("size", 0)), m.get("digest", ""))
            for m in tags["models"]
            if isinstance(m, dict) and "name" in m
        ]
    listed = _get(f"{base}/v1/models", seconds)
    if isinstance(listed, dict) and isinstance(listed.get("data"), list):
        return [Model(m["id"], where) for m in listed["data"] if isinstance(m, dict) and "id" in m]
    return None


def _address(host: str, port: str) -> str:
    host = host.removeprefix("http://").removeprefix("https://").rstrip("/")
    if host.count(":") == 1:
        host, port = host.split(":")
    if host in ("", "localhost", "0.0.0.0", "::"):  # noqa: S104 - read, never bound
        host = "127.0.0.1"
    return f"{host}:{port}"


def _started_by_ollama(folder: Path) -> bool:
    """Ollama runs each loaded model in a server of its own, which is not one to choose."""
    parent = (folder / "stat").read_text().rsplit(")", 1)[1].split()[1]
    return (Path("/proc") / parent / "comm").read_text().strip() == "ollama"


def running() -> list[tuple[str, str]]:
    """Model servers running on this machine, from what each process was started with.

    Only processes this user may read are looked at. That finds a server on a port that is not its
    default, such as an Ollama started with OLLAMA_HOST.
    """
    found = []
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            args = (folder / "cmdline").read_bytes().decode(errors="replace").split("\0")
            name = Path(args[0]).name
            if name == "ollama" and "serve" in args:
                env = (folder / "environ").read_bytes().decode(errors="replace").split("\0")
                host = next((v[12:] for v in env if v.startswith("OLLAMA_HOST=")), "")
                found.append(("Ollama", _address(host, "11434")))
            elif name in ("llama-server", "llama-swap") and not _started_by_ollama(folder):
                value = dict(itertools.pairwise(args))
                found.append(
                    ("llama.cpp", _address(value.get("--host", ""), value.get("--port", "8080")))
                )
        except OSError:
            continue
    return found


def servers(named: Iterable[str] = ()) -> tuple[tuple[str, ...], tuple[Model, ...]]:
    """Model servers on this machine, and at the addresses the owner named, with their models."""
    places = list(SERVERS)
    if host := os.environ.get("OLLAMA_HOST"):
        places.append(("Ollama", _address(host, "11434")))
    places += running()
    places += [("Server", address) for address in named]
    seen: dict[str, str] = {}
    for kind, address in places:
        seen.setdefault(_address(address, ""), kind)
    with ThreadPoolExecutor() as pool:
        results = list(pool.map(lambda item: _server(item[1], item[0]), seen.items()))
    answered = tuple(
        address for address, models in zip(seen, results, strict=True) if models is not None
    )
    return answered, tuple(model for models in results if models for model in models)


def hardware() -> Hardware:
    gpus = []
    for line in _run(
        ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"]
    ).splitlines():
        name, total, free = (part.strip() for part in line.rsplit(",", 2))
        if total.isdigit() and free.isdigit():
            gpus.append((name, int(total), int(free)))
    info: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, value = line.split(":", 1)
            info[key] = int(value.split()[0]) // 1024
    except (OSError, ValueError):
        pass
    return Hardware(tuple(gpus), info.get("MemTotal", 0), info.get("MemAvailable", 0))


def cloud_models() -> tuple[Model, ...]:
    return tuple(
        Model(name, f"{provider} (cloud)", cloud=True)
        for key, (provider, names) in CLOUD.items()
        if os.environ.get(key)
        for name in names
    )


def find(*, named: Iterable[str] = (), cloud: bool = False) -> Found:
    with ThreadPoolExecutor() as pool:
        found_agents = pool.submit(agents)
        found_servers = pool.submit(servers, list(named))
        found_hardware = pool.submit(hardware)
        answered, models = found_servers.result()
        return Found(
            found_agents.result(),
            models + (cloud_models() if cloud else ()),
            found_hardware.result(),
            answered,
        )


# The bar a reviewing model must pass on this machine before it may act. The same as the verifier's.
MIN_WRONG = MIN_CORRECT = 20


@dataclass(frozen=True)
class Scorecard:
    model: str  # Model.key: the name, and the digest where the server gives one.
    role: str  # One of ROLES, or "worker".
    suite: str
    wrong: int = 0
    caught: int = 0
    missed: int = 0
    correct: int = 0
    rejected: int = 0
    passed_correct: int = 0

    @property
    def passed(self) -> bool:
        if self.role == "worker":
            return False  # Workers have no bar: their scorecard only informs.
        return (
            self.wrong >= MIN_WRONG
            and self.correct >= MIN_CORRECT
            and self.missed * 20 <= self.wrong
            and self.caught * 2 >= self.wrong
            and self.rejected * 10 <= self.correct
            and self.passed_correct * 2 >= self.correct
        )


def scorecards(folder: Path | None = None) -> tuple[Scorecard, ...]:
    """The scorecards stored on this machine, in `scorecards/*.json` under the tool's folder."""
    folder = folder or home() / "scorecards"
    cards = []
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else ():
        try:
            data = json.loads(path.read_text())
            cards.append(Scorecard(**data))
        except (OSError, ValueError, TypeError):
            continue  # A broken file is no scorecard.
    return tuple(cards)


def standing(model: Model, role: str, cards: Sequence[Scorecard]) -> str:
    """How a model stands in a role on this machine, in a few words."""
    mine = [card for card in cards if card.role == role and card.model in (model.key, model.name)]
    if not mine:
        return "no scorecard"
    if role == "worker":
        return "scorecard, no bar for workers"
    return "passed" if any(card.passed for card in mine) else "scorecard, not passed"


@dataclass(frozen=True)
class Choice:
    model: str
    where: str
    shadow: bool  # True unless the model passed its bar for this role on this machine.


@dataclass(frozen=True)
class Setup:
    agent: str
    agent_model: str  # "" for the agent's own default.
    mode: Literal["simple", "advanced"]
    roles: dict[str, Choice]
    allow_cloud: bool = False


def choice(model: Model, role: str, cards: Sequence[Scorecard]) -> Choice:
    return Choice(model.key, model.where, standing(model, role, cards) != "passed")


def config_path(project: Path) -> Path:
    """The tool keeps each project's settings in its own folder, never inside the project."""
    return home() / "projects" / project.resolve().name / "config.toml"


def load(path: Path) -> dict[str, object]:
    try:
        return tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def _string(text: str) -> str:
    return json.dumps(text)  # A JSON string is a valid TOML basic string.


def save(setup: Setup, path: Path) -> None:
    """Writes the choices. The file belongs to `facilitator setup` alone."""
    lines = [
        "# Written by `facilitator setup`. A role marked shadow has no passed scorecard on this",
        "# machine: its verdicts are recorded and change nothing.",
        "",
        "[agent]",
        f"program = {_string(setup.agent)}",
        f"model = {_string(setup.agent_model)}",
        "",
        "[models]",
        f"mode = {_string(setup.mode)}",
        f"allow_cloud = {str(setup.allow_cloud).lower()}",
    ]
    for role, chosen in setup.roles.items():
        lines += [
            "",
            f"[roles.{role}]",
            f"model = {_string(chosen.model)}",
            f"where = {_string(chosen.where)}",
            f"shadow = {str(chosen.shadow).lower()}",
        ]
    text = "\n".join(lines) + "\n"
    tomllib.loads(text)  # Never write a file that cannot be read back.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
