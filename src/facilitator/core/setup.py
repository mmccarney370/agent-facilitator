"""Finds what this machine can use, and keeps the owner's choice of agent and models for a project.

It looks for coding agents on the PATH, model servers on this machine, and the GPU and memory. It
contacts no other machine unless the owner names it. Cloud models are asked for in `providers.py`,
only if the project allows them. It runs nothing but `--version` and `nvidia-smi`, and changes
nothing.

It also says of each agent and model whether a build can use it today. Much that is found cannot be
used yet, and a list that hides this promises too much.

A reviewing model that has not passed its bar on this machine can be chosen, but it then works in
shadow mode only: its verdicts are recorded and change nothing.
"""

from __future__ import annotations

import hashlib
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
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from facilitator.core import fingerprint
from facilitator.core.bars import surely_below
from facilitator.core.modes import FREE, Mode
from facilitator.workspace.whereabouts import LOOPBACK, elsewhere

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
# The agents that our container can run, by the package that it holds for each.
RUNS = {
    "claude": "@agentclientprotocol/claude-agent-acp",
    "codex": "@agentclientprotocol/codex-acp",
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
    address: str = ""  # host:port of its server, "" for a cloud model.
    api: Literal["ollama", "openai", ""] = ""
    context: int = (
        0  # The longest input that it was made for, in tokens. 0 if the server kept quiet.
    )
    made: str = ""  # How it was compressed, such as "Q4_K_M".
    can: tuple[str, ...] = ()  # What the server says it can do, such as "tools" and "thinking".

    @property
    def key(self) -> str:
        return f"{self.name}@{self.digest[:12]}" if self.digest else self.name


ROOM_TO_WORK = 1.15  # A model needs more than its file: the text that it reads and writes.
LEFT_FREE = 4 * 1024  # MiB that stay free when a build starts.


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

    def too_much(self, model: Model, *, now: bool = False) -> str:
        """Why this model would overload the machine. Empty if it would not, or nobody can tell.

        Half of the memory stays for the owner's own work, whatever is free at the moment. `now`
        also looks at what is free, for the moment in which a build starts.
        """
        if model.cloud or not model.size or not self.ram:
            return ""
        needs = int(model.size * ROOM_TO_WORK) // 2**20
        card = max((total for _, total, _ in self.gpus), default=0) * 9 // 10
        most = card + self.ram // 2
        if needs > most:
            return (
                f"it is too large for this machine: it needs about {needs / 1024:.0f} GiB, and "
                f"{most / 1024:.0f} GiB is the most that leaves room for your own work"
            )
        free = max((free for _, _, free in self.gpus), default=0) * 9 // 10
        if now and needs > free + self.ram_free - LEFT_FREE:
            return (
                f"there is not enough free memory for it now: it needs about {needs / 1024:.0f} "
                "GiB. Close something, or start the build later"
            )
        return ""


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


def _model(
    name: str, where: str, said: dict[str, Any], address: str, api: Literal["ollama", "openai"]
) -> Model:
    if elsewhere(name, said):
        return Model(name, f"in the cloud, through {where}", cloud=True, address=address, api=api)
    size, digest = int(said.get("size", 0)), said.get("digest", "")
    details = said.get("details")
    made = str(details.get("quantization_level") or "") if isinstance(details, dict) else ""
    return Model(name, where, size, digest, address=address, api=api, made=made)


def _post(url: str, body: dict[str, Any], seconds: float) -> object | None:
    request = urllib.request.Request(  # noqa: S310 - http to a server that was found or named
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=seconds) as reply:  # noqa: S310
            result: object = json.load(reply)
            return result
    except (OSError, ValueError, urllib.error.URLError):
        return None


def _described(model: Model, seconds: float) -> Model:
    """With what Ollama says about one model. Reading this loads nothing onto the card."""
    said = _post(f"http://{model.address}/api/show", {"model": model.name}, seconds)
    if not isinstance(said, dict):
        return model
    info = said.get("model_info")
    lengths = [
        value
        for key, value in (info.items() if isinstance(info, dict) else ())
        if key.endswith(".context_length") and type(value) is int
    ]
    can = said.get("capabilities")
    return replace(
        model,
        context=max(lengths, default=0),
        can=tuple(sorted(str(one) for one in can)) if isinstance(can, list) else (),
    )


def _server(kind: str, address: str, seconds: float = 1.5) -> list[Model] | None:
    base = f"http://{address}"
    where = f"{kind} at {address}"
    tags = _get(f"{base}/api/tags", seconds)
    if isinstance(tags, dict) and isinstance(tags.get("models"), list):
        served = [
            _model(m["name"], f"Ollama at {address}", m, address, "ollama")
            for m in tags["models"]
            if isinstance(m, dict) and "name" in m
        ]
        return [one if one.cloud else _described(one, seconds) for one in served]
    listed = _get(f"{base}/v1/models", seconds)
    if isinstance(listed, dict) and isinstance(listed.get("data"), list):
        return [
            _model(m["id"], where, m, address, "openai")
            for m in listed["data"]
            if isinstance(m, dict) and "id" in m
        ]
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


def pinned() -> dict[str, str]:
    """What runs each agent inside our container. It is not the program found on this machine.

    Read from the list that the image is built from. Empty if the tool was installed without it.
    """
    try:
        path = Path(__file__).parents[3] / "sandbox" / "package.json"
        wanted = json.loads(path.read_text())["dependencies"]
    except (OSError, ValueError, KeyError, IndexError):
        return {}
    return {
        program: f"{package.rsplit('/', 1)[-1]} {wanted[package]}"
        for program, package in RUNS.items()
        if package in wanted
    }


def why_not(entry: Agent | Model) -> str:
    """Why a build cannot use this agent or model today. Empty if it can.

    `facilitator start` refuses for the same reasons, so the list and the start cannot disagree.
    """
    if isinstance(entry, Agent):
        if entry.program not in RUNS:
            return "our container cannot run this agent yet"
        return ""
    if entry.cloud:
        return "it runs in the cloud, and a build uses local models or one paid model"
    if entry.api != "ollama":
        return "a build can only use models that Ollama serves"
    if entry.address.rsplit(":", 1)[0] not in LOOPBACK:
        return "a build can only use a server on this machine"
    return ""


def find(*, named: Iterable[str] = (), cloud: bool = False) -> Found:
    """`cloud`: also the models that a local server passes on to somebody else's machine."""
    with ThreadPoolExecutor() as pool:
        found_agents = pool.submit(agents)
        found_servers = pool.submit(servers, list(named))
        found_hardware = pool.submit(hardware)
        answered, models = found_servers.result()
        return Found(
            found_agents.result(),
            models if cloud else tuple(m for m in models if not m.cloud),
            found_hardware.result(),
            answered,
        )


# The bar for a first pass, on tasks that may have been used before. The same as the verifier's.
MIN_WRONG = MIN_CORRECT = 20
# To leave shadow mode, the sealed set must also show with this confidence that fewer than 1 in 20
# wrong pieces are called "done": no miss in 59, 1 in 93 or 2 in 124.
MAX_MISS_RATE = 1 / 20


def machine() -> str:
    """This machine, without saying which it is."""
    try:
        raw = Path("/etc/machine-id").read_text().strip()
    except OSError:
        raw = os.uname().nodename
    gpus = ",".join(name for name, _, _ in hardware().gpus)
    return hashlib.sha256(f"{raw}|{gpus}".encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Serving:
    """How a model is run. Any change gives a new model, which needs a scorecard of its own."""

    context: int = 32768
    thinking: bool = True
    samples: int = 1
    prompt: str = ""  # What the model was sent when it was scored: see fingerprint.py.
    checking: str = ""  # The code that ran and judged its answers then.

    def now(self) -> Serving:
        """These settings with the prompts and code in use now, whatever they were before."""
        return replace(self, prompt=fingerprint.prompts(), checking=fingerprint.checking())


@dataclass(frozen=True)
class Scorecard:
    model: str  # Model.key: the name, and the digest where the server gives one.
    role: str  # One of ROLES, or "worker".
    suite: str
    machine: str
    serving: Serving
    date: str  # ISO 8601. Only the latest card for a model, role, machine and setting counts.
    wrong: int = 0
    caught: int = 0
    missed: int = 0
    correct: int = 0
    rejected: int = 0
    passed_correct: int = 0
    # On the sealed confirmation set: the wrong pieces, and those called "done".
    sealed_wrong: int = 0
    sealed_missed: int = 0

    @property
    def confirmed(self) -> bool:
        return surely_below(self.sealed_missed, self.sealed_wrong, MAX_MISS_RATE)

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
            data["serving"] = Serving(**data["serving"])
            cards.append(Scorecard(**data))
        except (OSError, ValueError, TypeError, KeyError):
            continue  # A broken or older file is no scorecard.
    return tuple(cards)


def _outdated(
    model: Model, role: str, cards: Sequence[Scorecard], serving: Serving, here: str
) -> str:
    """Why the latest scorecard for this model no longer counts, if only the tool has changed."""

    def settings(one: Serving) -> Serving:
        return replace(one, prompt="", checking="")

    old = [
        card
        for card in cards
        if (card.role, card.model, card.machine) == (role, model.key, here)
        and settings(card.serving) == settings(serving)
    ]
    if not old:
        return ""
    then = max(old, key=lambda card: card.date).serving
    changed = [
        what
        for what, same in (
            ("the prompts", then.prompt == serving.prompt),
            ("the code that judges the answers", then.checking == serving.checking),
        )
        if not same
    ]
    verb = "have" if changed[0] == "the prompts" or len(changed) > 1 else "has"
    return f"needs a new test: {' and '.join(changed)} {verb} changed since its scorecard"


def standing(
    model: Model, role: str, cards: Sequence[Scorecard], serving: Serving, here: str
) -> str:
    """How a model stands in a role on this machine with these settings, in a few words.

    A card counts only for the same build of the model, which means the digest wherever the server
    gives one, the same settings and the same machine. Of those, only the latest counts: a later
    fail undoes an earlier pass, and cards are never combined.
    """
    serving = serving.now()
    mine = [
        card
        for card in cards
        if card.role == role
        and card.model == model.key
        and card.machine == here
        and card.serving == serving
    ]
    if not mine:
        return _outdated(model, role, cards, serving, here) or "no scorecard"
    if role == "worker":
        return "scorecard, no bar for workers"
    latest = max(mine, key=lambda card: card.date)
    if not latest.passed:
        return "scorecard, not passed"
    return "passed" if latest.confirmed else "passed, not yet confirmed on the sealed set"


@dataclass(frozen=True)
class Choice:
    model: str
    where: str
    shadow: bool  # True unless the model passed its bar for this role on this machine.
    serving: Serving = Serving()


@dataclass(frozen=True)
class Setup:
    agent: str
    agent_model: str  # "" for the agent's own default.
    mode: Literal["simple", "advanced"]
    roles: dict[str, Choice]
    allow_cloud: bool = False
    project: str = ""  # The project's full path.
    cost: Mode = FREE  # What a build may use. Anything but free only needs `allow_cloud`.


def choice(
    model: Model, role: str, cards: Sequence[Scorecard], here: str, serving: Serving = Serving()
) -> Choice:
    serving = serving.now()
    shadow = standing(model, role, cards, serving, here) != "passed"
    return Choice(model.key, model.where, shadow, serving)


def config_path(project: Path) -> Path:
    """The tool keeps each project's settings in its own folder, never inside the project.

    The folder is named from the project's full path, so two projects with the same name do not
    share settings.
    """
    full = project.resolve()
    tag = hashlib.sha256(str(full).encode()).hexdigest()[:8]
    return home() / "projects" / f"{full.name}-{tag}" / "config.toml"


def recheck(
    config: dict[str, object], models: Sequence[Model], cards: Sequence[Scorecard], here: str
) -> dict[str, Choice]:
    """The saved roles, with their standing worked out again now. A session calls this on start.

    A model that is gone, or that the server now gives under another digest, is a model without a
    scorecard, so its role is in shadow mode.
    """
    roles = config.get("roles")
    found = {model.key: model for model in models}
    now: dict[str, Choice] = {}
    for role, saved in (roles if isinstance(roles, dict) else {}).items():
        if not isinstance(saved, dict):
            continue
        serving = Serving(**saved.get("serving", {})).now()
        model = found.get(str(saved.get("model")))
        shadow = model is None or standing(model, role, cards, serving, here) != "passed"
        now[role] = Choice(str(saved.get("model")), str(saved.get("where")), shadow, serving)
    return now


def answers(model: Model, seconds: float = 300) -> str:
    """Asks the model for a word, to see that it runs. Returns what went wrong, or "".

    An Ollama model is unloaded straight after, so the check leaves the GPU as it found it. A cloud
    model is not asked, because that would cost money.
    """
    if model.cloud or not model.address:
        return ""
    if model.api == "ollama":
        url, body = f"http://{model.address}/api/generate", {
            "model": model.name, "prompt": "Reply with the word ready.", "stream": False,
            "options": {"num_predict": 16}, "keep_alive": 0, "think": False,
        }  # fmt: skip
    else:
        url, body = f"http://{model.address}/v1/chat/completions", {
            "model": model.name, "max_tokens": 16,
            "messages": [{"role": "user", "content": "Reply with the word ready."}],
        }  # fmt: skip
    request = urllib.request.Request(  # noqa: S310 - http to a server that was found or named
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=seconds) as reply:  # noqa: S310
            data = json.load(reply)
    except (OSError, ValueError, urllib.error.URLError) as error:
        return f"{model.name} did not answer: {error}"
    text = data.get("response") if model.api == "ollama" else (
        (data.get("choices") or [{}])[0].get("message", {}).get("content")
    )  # fmt: skip
    return "" if isinstance(text, str) and text.strip() else f"{model.name} gave an empty answer"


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
        f"cost = {_string(setup.cost if setup.allow_cloud else FREE)}",
    ]
    lines[3:3] = [f"project = {_string(setup.project)}", ""]
    for role, chosen in setup.roles.items():
        lines += [
            "",
            f"[roles.{role}]",
            f"model = {_string(chosen.model)}",
            f"where = {_string(chosen.where)}",
            f"shadow = {str(chosen.shadow).lower()}",
            "",
            f"[roles.{role}.serving]",
            f"context = {chosen.serving.context}",
            f"thinking = {str(chosen.serving.thinking).lower()}",
            f"samples = {chosen.serving.samples}",
            f"prompt = {_string(chosen.serving.prompt)}",
            f"checking = {_string(chosen.serving.checking)}",
        ]
    text = "\n".join(lines) + "\n"
    tomllib.loads(text)  # Never write a file that cannot be read back.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
