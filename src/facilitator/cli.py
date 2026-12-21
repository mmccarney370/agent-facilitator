"""The `facilitator` command."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal

from facilitator.core import setup as s

Ask = Callable[[str], str]


def _gib(mib: int) -> str:
    return f"{mib / 1024:.1f} GiB"


def report(found: s.Found, cards: Sequence[s.Scorecard]) -> str:
    """What was found, as the owner sees it before choosing."""
    hw = found.hardware
    lines = ["Hardware"]
    lines += [f"  GPU: {name}, {_gib(total)}, {_gib(free)} free" for name, total, free in hw.gpus]
    lines += ["  GPU: none found"] if not hw.gpus else []
    lines += [f"  RAM: {_gib(hw.ram)}, {_gib(hw.ram_free)} free", "", "Coding agents"]
    lines += [f"  {a.name} ({a.program}): {a.version}" for a in found.agents] or ["  none found"]
    lines += ["", "Model servers"]
    lines += [f"  {address}" for address in found.servers] or ["  none answered"]
    lines += ["", "Models"]
    for model in found.models:
        fit = found.hardware.fit(model)
        lines.append(f"  {model.name}  [{model.where}]{'  ' + fit if fit else ''}")
    if not found.models:
        lines.append("  none found")
    return "\n".join(lines)


def _menu(title: str, options: Sequence[str], ask: Ask, *, default: int = 1) -> int:
    print(f"\n{title}")
    for number, option in enumerate(options, 1):
        print(f"  {number}. {option}")
    while True:
        answer = ask(f"Choose 1-{len(options)} [{default}]: ").strip() or str(default)
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return int(answer) - 1
        print("  Please give one of the numbers.")


def _role_label(
    model: s.Model, roles: Sequence[str], cards: Sequence[s.Scorecard], fit: str, here: str
) -> str:
    stands = {role: s.standing(model, role, cards, s.Serving(), here) for role in roles}
    if len(set(stands.values())) == 1:
        standing = next(iter(stands.values()))
    else:
        standing = ", ".join(f"{role.replace('_', ' ')}: {text}" for role, text in stands.items())
    shadow = "" if all(text == "passed" for text in stands.values()) else ", shadow mode only"
    return f"{model.name}  [{model.where}]  {standing}{shadow}{'  ' + fit if fit else ''}"


def choose(
    found: s.Found,
    cards: Sequence[s.Scorecard],
    ask: Ask,
    *,
    allow_cloud: bool,
    here: str = "",
    project: str = "",
) -> s.Setup:
    if not found.agents:
        raise SystemExit(
            "No coding agent was found on the PATH. Install one, then run setup again."
        )
    agent = found.agents[
        _menu("Coding agent", [f"{a.name} ({a.version})" for a in found.agents], ask)
    ]
    worker_options = ["the agent's own default model"] + [
        f"{m.name}  [{m.where}]  {s.standing(m, 'worker', cards, s.Serving(), here)}"
        for m in found.models
    ]
    picked = _menu(f"Model for {agent.name}", worker_options, ask)
    agent_model = "" if picked == 0 else found.models[picked - 1].key
    if not found.models:
        print(
            "\nNo model was found for the reviewing roles. "
            "Start a model server, then run setup again."
        )
        return s.Setup(agent.program, agent_model, "simple", {}, allow_cloud, project)
    modes: tuple[Literal["simple", "advanced"], ...] = ("simple", "advanced")
    mode = modes[
        _menu(
            "Reviewing models",
            [
                "simple: one model for check writer, reviewer and proofreader",
                "advanced: one per role",
            ],
            ask,
        )
    ]
    groups = [list(s.ROLES)] if mode == "simple" else [[role] for role in s.ROLES]
    roles: dict[str, s.Choice] = {}
    for group in groups:
        title = (
            "Model for every reviewing role"
            if mode == "simple"
            else f"Model for the {group[0].replace('_', ' ')}"
        )
        labels = [_role_label(m, group, cards, found.hardware.fit(m), here) for m in found.models]
        model = found.models[_menu(title, labels, ask)]
        roles.update({role: s.choice(model, role, cards, here) for role in group})
    return s.Setup(agent.program, agent_model, mode, roles, allow_cloud, project)


def setup(args: argparse.Namespace, ask: Ask | None = None) -> int:
    ask = ask or input
    project = str(Path(args.project).resolve())
    path = Path(args.config) if args.config else s.config_path(Path(args.project))
    config = s.load(path)
    saved = config.get("models") if config.get("project") == project else None
    allow_cloud = args.allow_cloud or (isinstance(saved, dict) and saved.get("allow_cloud") is True)
    found = s.find(named=args.host, cloud=allow_cloud)
    cards = s.scorecards()
    print(report(found, cards))
    if not allow_cloud:
        print("\nCloud models are not shown: this project does not allow them (see --allow-cloud).")
    if args.list:
        return 0
    here = s.machine()
    chosen = choose(found, cards, ask, allow_cloud=allow_cloud, here=here, project=project)
    if not args.no_check:
        picked = {c.model for c in chosen.roles.values()} | {chosen.agent_model} - {""}
        for model in (m for m in found.models if m.key in picked):
            print(f"Asking {model.name} for a word, to see that it runs...")
            if problem := s.answers(model):
                print(f"\nNothing was saved: {problem}")
                return 1
    s.save(chosen, path)
    print(f"\nSaved to {path}")
    shadow = sorted(role for role, c in chosen.roles.items() if c.shadow)
    if shadow:
        print(
            "Shadow mode only for: " + ", ".join(r.replace("_", " ") for r in shadow) + ". "
            "No scorecard on this machine shows the model passed, "
            "so its verdicts are recorded and change nothing."
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="facilitator")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser(
        "setup", help="find agents, model servers and hardware, and choose models"
    )
    one.add_argument("project", nargs="?", default=".", help="the project folder (default: here)")
    one.add_argument("--list", action="store_true", help="only show what was found")
    one.add_argument(
        "--host", action="append", default=[], metavar="HOST:PORT",
        help="also look for a model server there; no other machine is contacted",
    )  # fmt: skip
    one.add_argument(
        "--allow-cloud", action="store_true", help="allow cloud models for this project"
    )
    one.add_argument(
        "--no-check", action="store_true", help="save without asking the chosen models to answer"
    )
    one.add_argument("--config", help="where to save (default: the tool's folder for this project)")
    args = parser.parse_args(argv)
    try:
        return setup(args)
    except (KeyboardInterrupt, EOFError):
        print("\nNothing was saved.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
