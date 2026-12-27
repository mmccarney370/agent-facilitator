"""The `facilitator` command."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import getpass
import sys
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Sequence
from contextlib import asynccontextmanager, suppress
from dataclasses import replace
from pathlib import Path
from typing import Any, Literal, cast

import aiohttp
from pydantic import SecretStr, ValidationError

from facilitator import pause
from facilitator.agents.sandboxed import CodeWouldLeave, sandboxed_claude, sandboxed_codex
from facilitator.core import modes, notices, password, providers, quiet, telling, trace, trying
from facilitator.core import paid as p
from facilitator.core import setup as s
from facilitator.core.build import JUDGEMENTS, Build, told
from facilitator.core.control import Halted
from facilitator.core.coordinator import Ended
from facilitator.core.history import Broken
from facilitator.core.plan import NEW, WHOLE, WhichStep, title
from facilitator.core.session import SessionAdapter
from facilitator.core.waiting import changed_before, let_go_on, shown, waits_for_the_owner
from facilitator.page import command as page
from facilitator.planner import command as planner
from facilitator.planner import desk, handover
from facilitator.policy.permissions import EditsWithinRoot
from facilitator.verify.judge import Judge
from facilitator.verify.probes import prover
from facilitator.verify.reviewer import ollama
from facilitator.verify.suite import Suite
from facilitator.workspace.credential_proxy import ANTHROPIC, NO_KEY, OPENAI
from facilitator.workspace.sandbox import WORKSPACE, Sandbox
from facilitator.workspace.spending import Spending
from facilitator.workspace.whereabouts import Elsewhere, Local, cloud_off, still

Ask = Callable[[str], str]


def _gib(mib: int) -> str:
    return f"{mib / 1024:.1f} GiB"


def _usable(why: str) -> str:
    return f"\n      A build cannot use it: {why}." if why else "\n      A build can use it."


def _about(model: s.Model) -> str:
    """What the server said about a model. Nothing is guessed."""
    said = [f"made for up to {model.context:,} tokens of context"] if model.context else []
    said += [model.made] if model.made else []
    said += [f"can: {', '.join(model.can)}"] if model.can else []
    return f"\n      {'; '.join(said)}" if said else ""


def _dollars(price: tuple[float, float] | None) -> str:
    if price is None:
        return "price not known"
    return f"${price[0]:g} and ${price[1]:g} for a million tokens read and written"


def cloud_report(listings: Sequence[providers.Listing]) -> str:
    """What each provider said that it has. Only for a project that allows cloud models."""
    lines = ["Cloud models"]
    for listing in listings:
        asked = f"asked {listing.asked[:10]}" if listing.asked else "never answered"
        lines.append(f"  {listing.provider} ({asked})")
        if listing.problem:
            lines.append(f"    {listing.problem}. Nothing of it can be used until it answers.")
        for offer in listing.offers:
            size = f", {offer.context:,} tokens of context" if offer.context else ""
            ends = f", ends {offer.ends}" if offer.ends else ""
            lines.append(f"    {offer.name}: {_dollars(offer.price)}{size}{ends}")
            if why := providers.why_not(offer, listing):
                lines.append(f"      A build cannot use it: {why}.")
            else:
                lines.append(
                    "      A build can use it as its one paid model, with Claude as the agent: "
                    f"facilitator start --paid {offer.name} --limit DOLLARS"
                )
    if not listings:
        lines.append("  No key of a provider was found on this machine, so none was asked.")
    return "\n".join(lines)


def cloud_setting(found: s.Found) -> list[str]:
    """Says of each Ollama on this machine whether its own cloud is turned off. Changes nothing."""
    servers = sorted({m.address for m in found.models if m.api == "ollama" and not s.why_not(m)})
    lines = []
    for address in servers:
        off = asyncio.run(cloud_off(f"http://{address}"))
        if off is False:
            lines.append(
                f"\nOllama at {address} can pass requests on to its own cloud: its setting to "
                "disable the cloud is off.\n  The tool refuses the ways that it knows, before and "
                "during a build. To close this at the source, turn\n  the cloud off in Ollama "
                "yourself. The tool never changes that setting."
            )
        elif off is None:
            lines.append(
                f"\nOllama at {address} does not say whether its own cloud is turned off. "
                "The tool refuses the ways that it knows."
            )
    return lines


def at_a_terminal() -> bool:
    return sys.stdin.isatty() and sys.stderr.isatty()


def typed(prompt: str) -> str:
    """An answer that a person typed. A pipe, a file or a program that feeds the input is refused.

    This stops accidents, such as a script that answers "yes" for the owner. It does not stop a
    program that pretends to be a terminal.
    """
    if not at_a_terminal():
        raise ValueError(
            "Run this yourself in a terminal. An approval, a judgement or a choice of yours "
            "must not come from a pipe or from another program."
        )
    return input(prompt)


def cost_mode(ask: Ask, *, allow_cloud: bool, saved: modes.Mode = modes.FREE) -> modes.Mode:
    """All three modes side by side, with what each costs and what is known of its quality.

    Free only is the one that Enter gives, the first time. Another one can only be chosen for a
    project that allows cloud models, so that nothing is sent or spent by an unread question.
    """
    print("\nWhat a build may use")
    for number, mode in enumerate(modes.MODES, 1):
        print(f"  {number}. {mode}\n      {modes.TOLD[mode][0]}\n      {modes.TOLD[mode][1]}")
    if not allow_cloud:
        print(
            "  This project is free only. The other two need cloud models, which it does not "
            "allow (see --allow-cloud)."
        )
        return modes.FREE
    default = modes.MODES.index(saved) + 1
    while True:
        answer = ask(f"Choose 1-{len(modes.MODES)} [{default}]: ").strip() or str(default)
        if answer.isdigit() and 1 <= int(answer) <= len(modes.MODES):
            return modes.MODES[int(answer) - 1]
        print("  Please give one of the numbers.")


def report(found: s.Found, cards: Sequence[s.Scorecard]) -> str:
    """What was found, as the owner sees it before choosing, and whether a build can use it."""
    hw = found.hardware
    inside = s.pinned()
    lines = ["Hardware"]
    lines += [f"  GPU: {name}, {_gib(total)}, {_gib(free)} free" for name, total, free in hw.gpus]
    lines += ["  GPU: none found"] if not hw.gpus else []
    lines += [f"  RAM: {_gib(hw.ram)}, {_gib(hw.ram_free)} free", "", "Coding agents"]
    for a in found.agents:
        lines.append(f"  {a.name} ({a.program}): {a.version}{_usable(s.why_not(a))}")
        if a.program in inside:
            lines.append(
                f"      Our container runs its own copy ({inside[a.program]}). "
                "The one found here is not used."
            )
    lines += [] if found.agents else ["  none found"]
    lines += ["", "Model servers"]
    lines += [f"  {address}" for address in found.servers] or ["  none answered"]
    lines += ["", "Models"]
    for model in found.models:
        fit = found.hardware.fit(model)
        lines.append(
            f"  {model.name}  [{model.where}]{'  ' + fit if fit else ''}"
            f"{_about(model)}{_usable(s.why_not(model) or found.hardware.too_much((model, 0)))}"
        )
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
    saved: modes.Mode = modes.FREE,
) -> s.Setup:
    if not found.agents:
        raise SystemExit(
            "No coding agent was found on the PATH. Install one, then run setup again."
        )
    # Only what a build can use is offered. The list above says why the rest is left out.
    found = replace(
        found,
        agents=tuple(a for a in found.agents if not s.why_not(a)),
        models=tuple(
            m for m in found.models if not s.why_not(m) and not found.hardware.too_much((m, 0))
        ),
    )
    if not found.agents:
        raise SystemExit(
            "None of the coding agents found here can run in our container yet. "
            f"It can run: {', '.join(s.AGENTS[one] for one in s.RUNS)}."
        )
    agent = found.agents[
        _menu("Coding agent", [f"{a.name} ({a.version})" for a in found.agents], ask)
    ]
    worker_options = [
        "no local model. A build then needs a paid one: start --paid MODEL --limit DOLLARS"
    ] + [
        f"{m.name}  [{m.where}]  {s.standing(m, 'worker', cards, s.Serving(), here)}"
        for m in found.models
    ]
    picked = _menu(f"Model for {agent.name}", worker_options, ask)
    agent_model = "" if picked == 0 else found.models[picked - 1].key
    cost = cost_mode(ask, allow_cloud=allow_cloud, saved=saved)
    if not found.models:
        print(
            "\nNo model that a build can use was found for the reviewing roles. "
            "Start Ollama on this machine, then run setup again."
        )
        return s.Setup(agent.program, agent_model, "simple", {}, allow_cloud, project, cost)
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
    return s.Setup(agent.program, agent_model, mode, roles, allow_cloud, project, cost)


def setup(args: argparse.Namespace, ask: Ask | None = None) -> int:
    ask = ask or typed
    project = str(Path(args.project).resolve())
    path = Path(args.config) if args.config else s.config_path(Path(args.project))
    config = s.load(path)
    saved = config.get("models") if config.get("project") == project else None
    allow_cloud = args.allow_cloud or (isinstance(saved, dict) and saved.get("allow_cloud") is True)
    found = s.find(named=args.host, cloud=allow_cloud)
    cards = s.scorecards()
    print(report(found, cards))
    if allow_cloud:
        # Each provider is asked for its list. That sends its key and nothing of the project.
        print("\n" + cloud_report(providers.ask_all(s.home() / "providers")))
    else:
        print(
            "\nCloud models are not shown, and no provider was asked: "
            "this project does not allow them (see --allow-cloud)."
        )
    for line in cloud_setting(found):
        print(line)
    if args.list:
        return 0
    here = s.machine()
    before = modes.of(config) if config.get("project") == project else modes.FREE
    chosen = choose(
        found, cards, ask, allow_cloud=allow_cloud, here=here, project=project, saved=before
    )
    if not args.no_check:
        picked = {c.model for c in chosen.roles.values()} | {chosen.agent_model} - {""}
        for model in (m for m in found.models if m.key in picked):
            print(f"Asking {model.name} for a word, to see that it runs...")
            if problem := s.answers(model):
                print(f"\nNothing was saved: {problem}")
                return 1
    s.save(chosen, path)
    Build(path.parent).record_mode(chosen.cost, by_setup=True)
    print(f"\nSaved to {path}\nWhat a build may use: {chosen.cost}.")
    shadow = sorted(role for role, c in chosen.roles.items() if c.shadow)
    if shadow:
        print(
            "Shadow mode only for: " + ", ".join(r.replace("_", " ") for r in shadow) + ". "
            "No scorecard on this machine shows the model passed, "
            "so its verdicts are recorded and change nothing."
        )
    return 0


def _mode(project: str) -> modes.Mode:
    return modes.of(s.load(s.config_path(Path(project))))


def _build(project: str) -> Build:
    return Build(s.config_path(Path(project)).parent)


def _some(names: Sequence[str], what: str) -> str:
    return f"{what}{'s' * (len(names) > 1)} {', '.join(names)}"


def approve(build: Build, ask: Ask) -> bool:
    """Ask the owner about each part that they have not signed in this version. Of a part that they
    signed before, they only see what is different."""
    signed = False
    try:
        for name, text in build.unsigned():
            heading, lines = build.to_sign(name, text)
            print("\n".join([f"\n--- {heading} ---", *lines]))
            if ask(f"Do you approve {title(name)}? Type yes: ").strip().lower() != "yes":
                print(f"{title(name)} is not approved, so nothing was started.")
                return False
            if name == WHOLE and password.on():
                print("Now your system asks for your password, in a window of its own.")
            build.sign(name, text, trace.TERMINAL)
            signed = True
    finally:
        if signed:
            notices.send("signed")  # Once for all of them. A program could have typed the yes.
    return True


def which(build: Build, text: str, ask: Ask) -> bool:
    """Take a plan, and ask the owner which of its steps are old ones wherever that isn't clear."""
    said = dict[int, str]()
    while True:
        try:
            build.take_plan(text, said)
        except WhichStep as error:
            one = error.unclear[0]
        else:
            return True
        print(f"\n--- step {one.place} of the plan: {one.goal} ---")
        print("It isn't the same as any step that you had. Is it one of these, changed?")
        built = build.standing().committed
        for id in one.may_be:
            old = build.version(id)
            goal = old.goal.splitlines()[0] if old else "its words weren't kept"
            print(f"  {id}: {goal}{' (built)' if id in built else ''}")
        print("If so, it keeps that name, and is built again. If it is a new step, type new.")
        answer = ""
        while answer not in (*one.may_be, NEW):
            answer = ask(f"Type {', '.join(one.may_be)} or new, or nothing to decide later: ")
            answer = answer.strip()
            if not answer:
                print("The plan was not taken, and nothing was started.")
                return False
        said[one.place] = answer


def answer(build: Build, ask: Ask) -> bool:
    """Ask the owner what the last stop needs them for. A no is an answer too."""
    for one in build.questions():
        print(shown(build, one))
        said = ""
        while said not in ("yes", "no"):
            said = ask("Do you allow this? Type yes or no, or nothing to decide later: ")
            said = said.strip().lower()
            if not said:
                print("Nothing was started.")
                return False
        build.answer(one, allow=said == "yes")
    return True


def _local(key: str, models: Sequence[s.Model]) -> s.Model:
    """A chosen model, on this machine. Nothing else may be used, so a build cannot cost money."""
    model = next((one for one in models if one.key == key), None)
    if model is None and not key:
        raise ValueError(
            "No model is chosen for this build. For a local one, run `facilitator setup`. "
            "For a paid one, add --paid MODEL --limit DOLLARS."
        )
    if model is None:
        raise ValueError(f"the model {key} is not on this machine")
    if why := s.why_not(model):
        raise ValueError(
            f"{model.name} is not on this machine's Ollama, and only that is allowed: {why}"
        )
    return model


def container(build: Build) -> Sandbox:
    """Where the agent works. What the charter blocks can only be read there."""
    return Sandbox(build.work, locked=build.plan().rules().locked(build.work))


def chosen(
    project: Path, *, paid: bool
) -> tuple[dict[str, Any], dict[str, s.Choice], s.Model, s.Model | None]:
    """The agent, the roles, the model that writes the checks, and the local model that builds.

    It refuses whatever would stop a build from starting. `start` asks this before its first
    question, so that the owner does not approve texts for a build that cannot begin.
    """
    config = s.load(s.config_path(project))
    modes.refuse(modes.of(config), paid=paid)  # Before anything else, and before any key is read.
    found = s.find(cloud=True)
    agent, models = config.get("agent"), found.models
    roles = s.recheck(config, models, s.scorecards(), s.machine())
    if not isinstance(agent, dict) or "check_writer" not in roles:
        raise ValueError("run `facilitator setup` for this project first")
    if agent.get("program") not in s.RUNS:
        raise ValueError(f"{agent.get('program')} cannot be run in the container yet")
    for role, picked in roles.items():
        # Also the roles that no build uses yet.
        if any(model.key == picked.model and model.cloud for model in models):
            raise ValueError(f"{picked.model} for the {role.replace('_', ' ')} runs in the cloud")
    writer = _local(roles["check_writer"].model, models)
    worker = None if paid else _local(str(agent["model"]), models)
    # The check writer gets the context that it was scored with. The worker gets what the server
    # gives by itself, because its agent asks for no number.
    context = roles["check_writer"].serving.context
    used = [(writer, context)]
    if worker and worker.key != writer.key:
        used.append((worker, 0))
    elif worker and (worker.needs() or 2**60) > (writer.needs(context) or 0):
        used = [(worker, 0)]
    if why := found.hardware.too_much(*used, now=True):
        raise ValueError(f"{' and '.join(one.name for one, _ in used)} can't be used: {why}.")
    if paid:
        if agent["program"] != "claude":
            raise ValueError("a paid model can only be used with claude as the agent")
        return agent, roles, writer, None
    return agent, roles, writer, worker


GRACE = 60  # Seconds that a question to the check writer may still take once a pause began.
STILL = 600  # Seconds that a command of the agent may still run once a pause began.


async def _held_still(agent: object, gate: pause.Gate, after: float | None = None) -> None:
    """Freeze the agent's container if it is still at work `after` seconds into a pause.

    A command that the agent started before the pause would otherwise run for as long as it
    likes. Freezing ends nothing: the command goes on where it was when the build goes on, and
    the clocks of the run stand still meanwhile. So it cannot count against the agent.
    """
    command = getattr(agent, "command", None)
    if command is None:
        return
    while True:
        await asyncio.sleep(0.05 if after is not None and after < 5 else 1)
        if gate.held() <= (STILL if after is None else after):
            continue
        try:
            async with command.frozen():
                await _while_closed(gate)
        except RuntimeError:
            # It is frozen already, for the checks of a step, or it is gone. Nothing to do.
            await _while_closed(gate)


async def _while_closed(gate: pause.Gate) -> None:
    while gate.why:  # noqa: ASYNC110 - the gate has no event for "closed"
        await asyncio.sleep(0.2)


async def _quietly(
    watch: quiet.Watch,
    gate: pause.Gate,
    folder: Path,
    awake: quiet.Awake | None = None,
    free: Callable[[], Coroutine[Any, Any, object]] | None = None,
    tell: Callable[[notices.Kind], object] = notices.send,
) -> None:
    """Close the gate while somebody else needs the computer, and open it after a calm stretch.

    After three pauses in a row soon after going on, it stays paused and waits for the owner: then
    it is most likely the tool's own load that it sees, and it cannot go on by itself.
    """
    rules, soon, went_on = watch.rules, 0, 0.0
    mark, waits, go_on = folder / "paused", folder / "waits", folder / "go-on"
    for old in (waits, go_on):
        old.unlink(missing_ok=True)
    freeing: asyncio.Task[object] | None = None
    gate.close("it waits for a calm stretch before it starts")
    print("Quiet mode (experimental): waiting for a calm stretch before it starts.")
    if blind := getattr(watch, "blind", lambda: "")():
        print(f"Quiet mode: {blind}.")
    shown = ""
    while True:
        await asyncio.to_thread(watch.look)
        if waits.exists():
            if go_on.exists():
                for old in (waits, go_on):
                    old.unlink(missing_ok=True)
                soon = 0
                watch.fresh()
                print("Quiet mode: you let it go on. It waits for a calm stretch first.")
        elif gate.why:
            waiting = await asyncio.to_thread(watch.waits_for)
            if waiting and waiting != shown:
                shown = waiting  # Always said, so that a wait is never a riddle.
                print(f"Quiet mode: it waits, because {waiting}.")
                mark.write_text(f"it waits, because {waiting}")
            if not waiting:
                shown = ""
                if freeing:
                    freeing.cancel()
                gate.open()
                watch.fresh()
                went_on = time.monotonic()
                mark.unlink(missing_ok=True)
                if awake:
                    awake.hold(True)
                print("Quiet mode: the computer is calm, so the build goes on.")
        elif why := await asyncio.to_thread(watch.must_stop):
            soon = soon + 1 if time.monotonic() - went_on < rules.soon * 60 else 1
            gate.close(why)
            watch.fresh()
            mark.write_text(why)
            if awake:
                awake.hold(False)
            print(
                f"Quiet mode: paused, {why}. What is under way ends first. Nothing is lost, "
                "and the pause counts against nobody."
            )
            if free:
                freeing = asyncio.create_task(free())
            if soon >= rules.in_a_row:
                said = (
                    f"it had to pause {rules.in_a_row} times in a row soon after going on, so it "
                    "may be its own load that it sees. It stays paused until you say: "
                    "facilitator resume"
                )
                mark.write_text(said)
                waits.touch()
                print(f"Quiet mode: {said}")
                tell("paused")
        await asyncio.sleep(rules.every)


async def _start(
    build: Build,
    project: Path,
    *,
    notify: bool = True,
    watch: quiet.Watch | bool | None = None,
    card_percent: int = quiet.GRAPHICS,
    free_only: bool = False,
) -> int:
    if free_only:
        only_free(build, project)  # Once more: the owner may have read questions meanwhile.
    money = None if free_only else p.paid(build.folder)
    agent, roles, writer, worker = chosen(project, paid=money is not None)
    mode = modes.of(s.load(s.config_path(project)))
    free = mode == modes.FREE
    key, sum_ = SecretStr(NO_KEY), None
    if money:
        modes.refuse(mode, paid=True)  # Once more, where the key would be read.
        key, sum_ = p.key(), p.spending(build.folder)
    elif worker is not None:
        url = f"http://{worker.address}"
    halted: list[str] = []  # Why the tool itself ended the run. The first reason counts.
    gate = pause.Gate() if watch else None
    if gate:
        # Closed before anything can ask it. Quiet mode opens it after the first calm stretch.
        gate.close("it waits for a calm stretch before it starts")
    hold = gate.wait if gate else None
    held = gate.held if gate else None
    awake = quiet.Awake() if watch else None
    proxies: list[Any] = []  # Of the agents that were started, to see whether a request is out.
    writing = [0]  # Questions that are with the check writer now.

    def asking() -> bool:
        return bool(writing[0] or any(getattr(one, "active", 0) for one in proxies))

    if watch is True:  # The real machine. Its own work is told apart from other work.
        used = {one.address for one in (writer, worker) if one is not None}
        rules = quiet.Rules(graphics=card_percent)
        watch = quiet.Watch(rules, quiet.for_servers(used, asking, card_percent))
    ours = {(one.address, one.name) for one in (writer, worker) if one is not None}
    loaded = [quiet.Loaded(address, name) for address, name in sorted(ours)] if watch else []
    for one in loaded:
        await asyncio.to_thread(one.before)  # Before our first request: what is there is not ours.

    async def free_the_card() -> None:
        for one in loaded:
            print(f"Quiet mode: {await asyncio.to_thread(one.free, lambda: not asking())}.")

    def halt(why: str) -> None:
        halted.append(why)
        build.button.press("now")

    def now_free() -> bool:
        """Read again before each request. Stricter holds at once, looser from the next start."""
        return modes.of(s.load(s.config_path(project))) == modes.FREE

    async def same_model() -> str:
        """Asked again and again during the build: is the local model still the one we started?"""
        why = await still(url, worker.name, worker.digest) if worker else ""
        if why:
            halt(f"{worker.name if worker else 'the model'} is no longer used: {why}")
        return why

    @asynccontextmanager
    async def start_agent() -> AsyncIterator[SessionAdapter]:
        base = container(build)
        if money:
            started = sandboxed_claude(
                build.work, ANTHROPIC, key, money.model, cloud=True, base=base, spending=sum_,
                effort="medium", now_free=now_free, gate=hold, paused_for=held,
            )  # fmt: skip
        elif worker is None:
            raise ValueError("no model builds: neither a local one nor a paid one")
        elif agent["program"] == "claude":
            upstream = replace(ANTHROPIC, base_url=url)
            started = sandboxed_claude(
                build.work, upstream, key, worker.name,
                base=base, free=free, now_free=now_free, recheck=same_model,
                gate=hold, paused_for=held,
            )  # fmt: skip
        else:
            upstream = replace(OPENAI, base_url=url)
            started = sandboxed_codex(
                build.work, upstream, key, worker.name,
                base=base, free=free, now_free=now_free, recheck=same_model,
                gate=hold, paused_for=held,
            )  # fmt: skip
        async with started as (adapter, proxy):
            proxies.append(proxy)
            if proxy is not None:
                proxy.unreadable = halt  # The server's fault ends the build, and not the agent's.
            still = asyncio.create_task(_held_still(adapter, gate)) if gate else None
            try:
                yield adapter
            finally:
                if still:
                    still.cancel()

    probes = build.plan().rules().probes()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        serving = roles["check_writer"].serving
        # The check writer is asked by our own code, and not through the agent's proxy. So it gets
        # a guard of its own that holds the same: this machine, one model, no redirect, and no
        # reply that names a remote host or model.
        guard = Local(http, f"http://{writer.address}", writer.name, gate=hold)
        ask_writer = ollama(
            cast(aiohttp.ClientSession, guard), f"http://{writer.address}", writer.name,
            think=serving.thinking, context=serving.context,
        )  # fmt: skip

        async def write(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
            if why := await still(f"http://{writer.address}", writer.name, writer.digest):
                halt(f"{writer.name} is no longer used: {why}")
                raise CodeWouldLeave(f"{writer.name} is not used: {why}")
            try:
                return await patiently(lambda: ask_writer(prompt, schema, seed), gate, writing)
            except Elsewhere as far:
                halt(f"{writer.name} is no longer used: {far}")
                raise CodeWouldLeave(f"{writer.name} is not used: {far}") from far

        def judge(suite: Suite | None) -> Judge:
            return Judge(write, suite)

        print("Shadow mode: the verdicts are recorded and change nothing.")
        if free:
            print("Free only: models on this machine build and check. No paid model is used.")
        elif money and mode == "balanced":
            print(
                "Balanced: no free model is proven close enough to the best one, "
                "so the paid model does every step."
            )
        print("To stop it from another terminal: facilitator stop, or facilitator stop --now")
        spent = asyncio.create_task(_until_spent(sum_, build)) if sum_ else None
        asked = asyncio.create_task(_until_asked(build, project)) if notify else None
        stricter = asyncio.create_task(_until_stricter(now_free, halt)) if money else None
        calm = (
            asyncio.create_task(_quietly(watch, gate, build.folder, awake, free_the_card))
            if watch and gate
            else None
        )
        try:
            ended = await build.run(
                project, start_agent, judge, EditsWithinRoot(WORKSPACE),
                prover(probes) if probes else None, gate=hold,
            )  # fmt: skip
        finally:
            for task in (spent, asked, stricter, calm):
                if task:
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
            if gate:
                gate.open()  # So that the clock of the next run does not stand still.
            if awake:
                awake.hold(False)
            for left in ("paused", "waits", "go-on"):
                (build.folder / left).unlink(missing_ok=True)
    if halted:
        # Never to be mistaken for something that the agent failed at, or that the owner did.
        build.ended_by(f"the tool ended it: {halted[0]}")
        print(f"Stopped: the tool ended it: {halted[0]}")
    elif sum_ and sum_.stopped:
        # Never to be mistaken for something that the agent failed at.
        why = f"the money, and not the agent, ended it: {sum_.stopped}"
        build.ended_by(why)
        print(f"Stopped: {why}")
    else:
        print(f"Stopped: {ended.why}" if isinstance(ended, Halted) else f"It ended: {told(ended)}")
    if sum_:
        print(f"Spent so far, by our own count: ${sum_.spent:.2f} of ${sum_.dollars:.2f}")
    print(summary(build, mode))
    if notify and (kind := _notice(ended, bool(halted or (sum_ and sum_.stopped)))):
        notices.send(kind)
    if notify and waits_for_the_owner(build):
        notices.remind_later(project, build.folder)
    return 0


def summary(build: Build, mode: modes.Mode) -> str:
    return "\n".join(["", "Summary", *(f"  {one}" for one in telling.summary(build, mode))])


def _notice(ended: Ended | Halted, money_ended: bool) -> notices.Kind | None:
    """Which notice the end of a run deserves. None if the owner ended it and knows."""
    if money_ended:
        return "stopped"
    if isinstance(ended, Halted):
        return None if ended.by == "owner" else "stopped"
    if ended.outcome == "needs_owner":
        return "needs you"
    return "stuck" if ended.outcome in ("stuck", "blocked") else "ended"


async def _until_stricter(
    now_free: Callable[[], bool], halt: Callable[[str], None], every: float = 5
) -> None:
    """A paid run ends as soon as the project is set to free only. The proxy refuses by then."""
    while not now_free():  # noqa: ASYNC110 - a file is read, and no event tells of it
        await asyncio.sleep(every)
    halt("the project was set to free only while a paid model was building")


async def patiently[T](
    ask: Callable[[], Awaitable[T]], gate: pause.Gate | None, under_way: list[int]
) -> T:
    """Ask a model of our own. In a pause, wait at the gate; a question that is still out after
    `GRACE` seconds of a pause is taken back and asked again later, with the same words."""
    while True:
        if gate:
            await gate.wait()
        under_way[0] += 1
        task = asyncio.ensure_future(ask())
        try:
            while not task.done():
                await asyncio.wait({task}, timeout=1)
                if gate and gate.held() > GRACE and not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    break
            else:
                return task.result()
        finally:
            under_way[0] -= 1
            if not task.done():
                task.cancel()


def resume(args: argparse.Namespace) -> int:
    """The owner lets a build go on that quiet mode keeps paused."""
    if let_go_on(_build(args.project)):
        print("It goes on after the next calm stretch.")
    else:
        print("No build of this project waits for you to let it go on.")
    return 0


def remind(args: argparse.Namespace) -> int:
    """Runs apart from a build, and reminds until the owner has answered. Not for typing in."""
    build = _build(args.project)
    file = build.folder / "no-reminders"
    quiet = notices.hours(file.read_text() if file.exists() else "")
    notices.remind(lambda: waits_for_the_owner(build), quiet)
    return 0


async def _until_asked(build: Build, project: Path, every: float = 5) -> None:
    """A notice as soon as a question waits, and not only when the run is over."""
    known = len(build.questions())
    while True:
        await asyncio.sleep(every)
        now = len(build.questions())
        if now > known:
            notices.send("needs you")
            notices.remind_later(project, build.folder)
        known = now


def judge(args: argparse.Namespace, ask: Ask | None = None) -> int:
    """The owner says whether each built step is right, and only then sees the verdict on it."""
    build, ask = _build(args.project), ask or typed
    plan, waiting, verdicts = build.plan().named(), build.to_judge(), build.verdicts()
    if not waiting:
        print("No step waits for your judgement.")
        return 0
    for id in waiting:
        rules = "\n".join(
            "\n".join([f"  - {one.text}", *(f"      {said}" for said in says)])
            for one, says in zip(plan[id].requirements, build.says(id), strict=True)
        )
        goal, _, more = plan[id].goal.partition("\n")
        print(
            f"\n--- {id}: {goal} ---{more}\nIt has to hold:\n{rules}\n"
            f"The files: {build.work}\nWhat the step changed: {build.change(id)}"
        )
        if again := changed_before(verdicts[id]):
            print(again)
        said = ""
        while said not in JUDGEMENTS:
            said = ask(
                "Is this step right? Type right, wrong or unsure, or nothing to decide later: "
            )
            said = said.strip().lower()
            if not said:
                print("Nothing was recorded for this step, and its verdict stays hidden.")
                return 0
        verdict = build.judge(id, said)
        print(f"Recorded. The verifier says: {verdict.state}")
        if verdict.older:
            print(f"  Older tests: {verdict.older}")
    return 0


async def _until_spent(money: Spending, build: Build) -> None:
    """Cut the run off once nothing more goes out. An agent without a model looks like a bad one."""
    while not money.stopped:  # noqa: ASYNC110 - it is set from code that knows no loop
        await asyncio.sleep(0.5)
    build.button.press("now")


def allow_paid(build: Build, args: argparse.Namespace, ask: Ask) -> bool:
    asked = p.wanted(build.folder, args.paid, args.limit)
    if asked is None or p.paid(build.folder):
        return True
    p.key()  # Before the question, so that a yes is not for nothing.
    print(
        f"\n--- a paid model for this build only ---\n{asked.model}, at medium effort, builds. "
        f"The project's files are sent to Anthropic.\nIt may cost ${asked.dollars:.2f} in all, and "
        "then the build stops. This sum cannot be raised later.\nIt uses only your API key, and "
        "never a login. We cannot see the account: the tool cannot tell whether it is\n"
        "credits or money that is spent, so leave auto-reload off there."
    )
    if ask("Do you allow this? Type yes: ").strip().lower() != "yes":
        print("Not allowed, so nothing was started.")
        return False
    p.allow(build.folder, asked)
    return True


def key(args: argparse.Namespace) -> int:
    """The owner types the key into their own terminal. It is not shown, and never printed."""
    if args.remove:
        p.key_path().unlink(missing_ok=True)
        print("There is no key on this machine any more. Delete it in the Console as well.")
        return 0
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        raise ValueError("run this yourself in a terminal: the key must not pass through a chat")
    path = p.keep_key(getpass.getpass("Paste the API key (it is not shown), then press Enter: "))
    print(f"Saved. Only your account can read it: {path}")
    return 0


def ask_for_password(args: argparse.Namespace) -> int:
    print(password.turn(to=args.to == "on") if args.to else password.told())
    return 0


def only_free(build: Build, project: Path) -> None:
    """For the page's button, which may not spend anything, whatever is saved."""
    if p.paid(build.folder) or modes.of(s.load(s.config_path(project))) != modes.FREE:
        raise ValueError(
            "This project may use a paid model, so it is only started in the terminal: "
            "facilitator start"
        )


def start(args: argparse.Namespace, ask: Ask | None = None) -> int:
    build, project = _build(args.project), Path(args.project).resolve()
    if args.free_only:
        if args.paid or args.limit is not None:
            raise ValueError("give either --free-only or a paid model")
        only_free(build, project)
    if args.plan and args.idea:
        raise ValueError("give either --plan or --idea: a project has one plan")
    new = handover.take(build, project, s.home(), args.idea) if args.idea else None
    pending = Path(args.plan).read_text() if args.plan else build.kept_text()
    pending = new.model_dump_json() if new else pending
    if args.plan or new or build.unclear():
        with suppress(WhichStep):  # The questions about it come after what could stop the start.
            build.take_plan(pending)
            pending = ""
    else:
        pending = ""
    ask = ask or typed
    if args.no_reminders_between is not None:
        notices.hours(args.no_reminders_between)  # Refused here if it cannot be read.
        build.folder.mkdir(parents=True, exist_ok=True)
        (build.folder / "no-reminders").write_text(args.no_reminders_between)
    build.no_secrets(project)  # Before any question, and once more when it is copied.
    # Also before any question: whatever would stop the build from starting.
    chosen(project, paid=p.wanted(build.folder, args.paid, args.limit) is not None)
    if (change := build.record_mode(_mode(args.project), by_setup=False)) and change.old:
        print(
            f"What a build may use was changed outside `facilitator setup`, from {change.old} "
            f"to {change.new}. That is now in the project's history."
        )
    if pending and not which(build, pending, ask):
        return 1
    if new and (names := handover.carry(build, new)):
        print(
            f"You signed {_some(names, 'step')} with your idea, in exactly these words. That "
            "counts here too. What an idea doesn't say comes now."
        )
        if when := desk.signed_when(s.home() / "ideas" / f"{args.idea}.json"):
            print(when)
    if not allow_paid(build, args, ask) or not approve(build, ask) or not answer(build, ask):
        return 1
    return asyncio.run(
        _start(
            build,
            project,
            notify=not args.no_notices,
            watch=bool(args.quiet),
            card_percent=args.quiet_card_percent,
            free_only=args.free_only,
        )
    )


def stop(args: argparse.Namespace) -> int:
    build = _build(args.project)
    if not build.running():
        print("Nothing is running for this project.")
        return 0
    build.button.press("now" if args.now else "after this step")
    if args.now:
        print(
            "It is being cut off. The files go back to the last commit. Only finished work that "
            "waits for its check is kept."
        )
    else:
        print("It stops after the step that it is on. To stop at once: facilitator stop --now")
    return 0


def status(args: argparse.Namespace) -> int:
    build = _build(args.project)
    now = telling.of(build, _mode(args.project))
    print("\n".join([now.state, *now.notes, *([now.names] if now.names else [])]))
    for id, goal, how in now.steps:
        print(f"  {id}  {goal[:70]}\n      {how}")
    for line in ([now.last] if now.last else []) + list(now.questions):
        print(line)
    if now.questions:
        print("To see each and answer: facilitator start")
    print("\n".join(["", "Summary", *(f"  {one}" for one in now.summary)]))
    for line in now.allowed:
        print(line)
    print(f"The files: {now.files}")
    return 0


def try_step(args: argparse.Namespace) -> int:
    """The owner tries what a step built, locked in. Their judgement is asked for elsewhere."""
    if not at_a_terminal():
        raise ValueError("Run this in a terminal: the program needs one to show itself in.")
    build = _build(args.project)
    try:
        return trying.try_step(build, container(build), args.step)
    except (ValueError, RuntimeError, OSError) as error:
        if not args.wait:
            raise
        print(error, file=sys.stderr)
        return 1
    finally:
        if args.wait:  # In a window of its own, which would be gone before it is read.
            with suppress(EOFError):
                input("Press Enter to close this window. ")


def idea(args: argparse.Namespace) -> int:
    """From an idea in plain words to a charter that the owner signs. Scripted replies for now."""
    return planner.run(Path(args.scripted), s.home(), typed, args.again)


def open_page(args: argparse.Namespace) -> int:
    """The page in the browser, for as long as this command runs."""
    return page.run(s.home())


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="facilitator")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "open", help="show in your browser what waits for you, for as long as this command runs"
    )
    plain = commands.add_parser(
        "idea", help="turn an idea in plain words into a charter that you sign (scripted for now)"
    )
    plain.add_argument(
        "--scripted", required=True, metavar="FILE",
        help="an idea with replies written beforehand; no real model is asked yet",
    )  # fmt: skip
    plain.add_argument(
        "--again", action="store_true", help="begin this idea again, and put your answers aside"
    )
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
    for name, what in (
        ("start", "start a build, or go on with it"),
        ("stop", "stop a build that is running"),
        ("status", "say where a build is"),
    ):
        more = commands.add_parser(name, help=what)
        more.add_argument("project", nargs="?", default=".", help="the project folder")
        if name == "start":
            more.add_argument("--plan", help="a new plan for the project, as a file")
            more.add_argument(
                "--idea", metavar="NAME", help="the plan of an idea that you signed, by its name"
            )
            more.add_argument(
                "--paid", metavar="MODEL", help="let this paid model build, for this build only"
            )
            more.add_argument(
                "--limit", type=float, metavar="DOLLARS", help="the most that it may cost in all"
            )
            more.add_argument(
                "--free-only", action="store_true",
                help="refuse to start if this project may use a paid model",
            )  # fmt: skip
            more.add_argument(
                "--no-notices", action="store_true",
                help="send no desktop notice when the build needs you, ends or is stuck",
            )  # fmt: skip
            more.add_argument(
                "--quiet",
                action="store_true",
                help="experimental: pause while somebody else needs this computer, then go on",
            )
            more.add_argument(
                "--quiet-card-percent",
                type=int,
                default=quiet.GRAPHICS,
                metavar="PERCENT",
                help="with --quiet: how busy a program that draws must keep the graphics card "
                f"to count as other work. Default {quiet.GRAPHICS}",
            )
            more.add_argument(
                "--no-reminders-between", metavar="FROM-TO",
                help='hours without reminders, such as 22-7. It is kept. "" removes it',
            )  # fmt: skip
        if name == "stop":
            more.add_argument(
                "--now", action="store_true", help="do not wait for the end of the step"
            )
    one = commands.add_parser("resume", help="let a build go on that quiet mode keeps paused")
    one.add_argument("project", nargs="?", default=".", help="the project folder")
    one = commands.add_parser("remind", help=argparse.SUPPRESS)
    one.add_argument("project")
    one = commands.add_parser(
        "judge", help="say whether each built step is right, and then see the verifier's verdict"
    )
    one.add_argument("project", nargs="?", default=".", help="the project folder")
    one = commands.add_parser(
        "try", help="try what a step built, in a container without a network and your files"
    )
    one.add_argument("step", help="its name, such as S3")
    one.add_argument("project", nargs="?", default=".", help="the project folder")
    one.add_argument("--wait", action="store_true", help=argparse.SUPPRESS)
    one = commands.add_parser("key", help="keep the API key for a paid model on this machine")
    one.add_argument("--remove", action="store_true", help="delete it from this machine")
    one = commands.add_parser(
        "password", help="let your system ask for your password before a plan counts, or money"
    )
    one.add_argument("to", nargs="?", choices=("on", "off"), help="without it: how it stands")
    args = parser.parse_args(argv)
    if args.command == "setup":
        try:
            return setup(args)
        except (KeyboardInterrupt, EOFError):
            print("\nNothing was saved.", file=sys.stderr)
            return 1
    try:
        return {
            "start": start,
            "stop": stop,
            "status": status,
            "key": key,
            "judge": judge,
            "try": try_step,
            "remind": remind,
            "resume": resume,
            "idea": idea,
            "open": open_page,
            "password": ask_for_password,
        }[args.command](args)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Start it again to go on from the last commit.", file=sys.stderr)
    except ValidationError as error:
        print(f"The plan cannot be used:\n{error}", file=sys.stderr)
    except (Broken, ValueError, RuntimeError, OSError) as error:
        print(error, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
