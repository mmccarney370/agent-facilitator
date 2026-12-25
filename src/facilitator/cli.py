"""The `facilitator` command."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import getpass
import json
import sys
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from textwrap import dedent, indent
from typing import Any, Literal

import aiohttp
from pydantic import SecretStr, ValidationError

from facilitator.agents.sandboxed import CodeWouldLeave, sandboxed_claude, sandboxed_codex
from facilitator.core import modes, notices, providers
from facilitator.core import paid as p
from facilitator.core import setup as s
from facilitator.core.build import JUDGEMENTS, Build, told
from facilitator.core.control import Halted
from facilitator.core.coordinator import Ended
from facilitator.core.session import SessionAdapter
from facilitator.policy.permissions import EditsWithinRoot
from facilitator.policy.proposal import Proposal
from facilitator.verify.judge import Judge
from facilitator.verify.probes import prover
from facilitator.verify.reviewer import ollama
from facilitator.verify.step import Step
from facilitator.verify.suite import Suite
from facilitator.workspace.credential_proxy import ANTHROPIC, NO_KEY, OPENAI
from facilitator.workspace.sandbox import WORKSPACE, Sandbox
from facilitator.workspace.spending import Spending
from facilitator.workspace.whereabouts import check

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
            f"{_about(model)}{_usable(s.why_not(model))}"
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
        models=tuple(m for m in found.models if not s.why_not(m)),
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
    ask = ask or input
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


def _readable(name: str, text: str) -> str:
    """What the owner approves, laid out to be read. Nothing in it is left out."""
    return f"\n--- {name} ---\n{json.dumps(json.loads(text), indent=2, ensure_ascii=False)}"


def approve(build: Build, ask: Ask) -> bool:
    """Ask the owner about each text that they have not approved in this version."""
    for name, text in build.unsigned():
        print(_readable(name, text) if text.startswith("{") else f"\n--- {name} ---\n{text}")
        if ask(f"Do you approve {name}? Type yes: ").strip().lower() != "yes":
            print(f"{name} is not approved, so nothing was started.")
            return False
        build.sign(name, text)
    return True


def _rules(step: Step) -> str:
    return "\n".join(f"  {step.id} {one.id}. {one.text}" for one in step.requirements)


def shown(build: Build, one: Proposal) -> str:
    """A proposal, laid out so that the owner can decide on it alone."""
    if one.about == "dependency":
        return (
            f"\n--- {one.step} wants to use something from outside: {one.name} ---\n"
            f"First named in {one.new}. If you allow it, that holds for the whole project.\n"
            "The tool cannot install it. It has to be in the container already, or be added there."
        )
    if one.about == "test settings":
        old, new = (indent(text.strip("\n"), "    ") for text in (one.old, one.new))
        return (
            f"\n--- {one.step} changes how the tests are run: {one.name} ---\n"
            f"As it was:\n{old or '    (there was none)'}\n\n"
            f"As it would be:\n{new or '    (it would be removed)'}\n\n"
            "Such a file can leave out tests or put something in their place. A yes covers this "
            "file only, exactly as shown. The old version stays in the project's history."
        )
    plan, origin = build.plan().named(), build.origin(one)
    before = _rules(origin) if origin else "  (the test was there before the build)"
    old, new = (indent(dedent(text).strip("\n"), "    ") for text in (one.old, one.new))
    return (
        f"\n--- {one.step} changes an older test: {one.name} ---\n"
        f"The old rule, one of these:\n{before}\nThe test as it was:\n{old}\n\n"
        f"The new rule, one of these:\n{_rules(plan[one.step])}\n"
        f"The test as it would be:\n{new or '    (it would be removed)'}\n\n"
        "A yes covers this test only. The old version stays in the project's history."
    )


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
    agent, models = config.get("agent"), s.find(cloud=True).models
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
    if paid:
        if agent["program"] != "claude":
            raise ValueError("a paid model can only be used with claude as the agent")
        return agent, roles, writer, None
    return agent, roles, writer, _local(str(agent["model"]), models)


async def _start(build: Build, project: Path, *, notify: bool = True) -> int:
    money = p.paid(build.folder)
    agent, roles, writer, worker = chosen(project, paid=money is not None)
    mode = modes.of(s.load(s.config_path(project)))
    free = mode == modes.FREE
    key, sum_ = SecretStr(NO_KEY), None
    if money:
        modes.refuse(mode, paid=True)  # Once more, where the key would be read.
        key, sum_ = p.key(), p.spending(build.folder)
    elif worker is not None:
        url = f"http://{worker.address}"

    @asynccontextmanager
    async def start_agent() -> AsyncIterator[SessionAdapter]:
        base = container(build)
        if money:
            started = sandboxed_claude(
                build.work, ANTHROPIC, key, money.model, cloud=True, base=base, spending=sum_,
                effort="medium",
            )  # fmt: skip
        elif worker is None:
            raise ValueError("no model builds: neither a local one nor a paid one")
        elif agent["program"] == "claude":
            upstream = replace(ANTHROPIC, base_url=url)
            started = sandboxed_claude(build.work, upstream, key, worker.name, base=base, free=free)
        else:
            upstream = replace(OPENAI, base_url=url)
            started = sandboxed_codex(build.work, upstream, key, worker.name, base=base, free=free)
        async with started as (adapter, _):
            yield adapter

    probes = build.plan().rules().probes()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        serving = roles["check_writer"].serving
        ask_writer = ollama(
            http, f"http://{writer.address}", writer.name,
            think=serving.thinking, context=serving.context,
        )  # fmt: skip

        async def write(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
            if why := await check(f"http://{writer.address}", writer.name):
                raise CodeWouldLeave(f"{writer.name} is not used: {why}")
            return await ask_writer(prompt, schema, seed)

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
        watch = asyncio.create_task(_until_spent(sum_, build)) if sum_ else None
        asked = asyncio.create_task(_until_asked(build)) if notify else None
        try:
            ended = await build.run(
                project, start_agent, judge, EditsWithinRoot(WORKSPACE),
                prover(probes) if probes else None,
            )  # fmt: skip
        finally:
            for task in (watch, asked):
                if task:
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
    if sum_ and sum_.stopped:
        # Never to be mistaken for something that the agent failed at.
        why = f"the money, and not the agent, ended it: {sum_.stopped}"
        build.ended_by(why)
        print(f"Stopped: {why}")
    else:
        print(f"Stopped: {ended.why}" if isinstance(ended, Halted) else f"It ended: {told(ended)}")
    if sum_:
        print(f"Spent so far, by our own count: ${sum_.spent:.2f} of ${sum_.dollars:.2f}")
    print(summary(build, mode))
    if notify and (kind := _notice(ended, bool(sum_ and sum_.stopped))):
        notices.send(kind)
    return 0


def summary(build: Build, mode: modes.Mode) -> str:
    """What a run leaves behind, in a few lines: built, proven, in doubt, waiting, and the cost."""
    now = build.status()
    lines = ["", "Summary", *(f"  {line}" for line in now.summary.told())]
    lines.append(f"  Time used: {now.minutes_today:.0f} minutes today, {now.minutes:.0f} in all")
    if p.paid(build.folder):
        money = p.spending(build.folder)
        lines.append(f"  Spent, by our own count: ${money.spent:.2f} of ${money.dollars:.2f}")
    else:
        lines.append("  Spent: nothing. No paid model was used.")
    if said := modes.unfinished(mode, now.summary.steps, now.summary.proven, now.summary.hidden):
        lines.append(f"  {said}")
    return "\n".join(lines)


def _notice(ended: Ended | Halted, money_ended: bool) -> notices.Kind | None:
    """Which notice the end of a run deserves. None if the owner ended it and knows."""
    if money_ended:
        return "stopped"
    if isinstance(ended, Halted):
        return None if ended.by == "owner" else "stopped"
    if ended.outcome == "needs_owner":
        return "needs you"
    return "stuck" if ended.outcome in ("stuck", "blocked") else "ended"


async def _until_asked(build: Build, every: float = 5) -> None:
    """A notice as soon as a question waits, and not only when the run is over."""
    known = len(build.questions())
    while True:
        await asyncio.sleep(every)
        now = len(build.questions())
        if now > known:
            notices.send("needs you")
        known = now


def judge(args: argparse.Namespace, ask: Ask | None = None) -> int:
    """The owner says whether each built step is right, and only then sees the verdict on it."""
    build, ask = _build(args.project), ask or input
    plan, waiting = build.plan().named(), build.to_judge()
    if not waiting:
        print("No step waits for your judgement.")
        return 0
    for id in waiting:
        rules = "\n".join(f"  - {one.text}" for one in plan[id].requirements)
        print(
            f"\n--- {id}: {plan[id].goal} ---\nIt has to hold:\n{rules}\n"
            f"The files: {build.work}\nWhat the step changed: {build.change(id)}"
        )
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


def start(args: argparse.Namespace, ask: Ask | None = None) -> int:
    build, project = _build(args.project), Path(args.project).resolve()
    if args.plan:
        build.take_plan(Path(args.plan).read_text())
    ask = ask or input
    build.no_secrets(project)  # Before any question, and once more when it is copied.
    # Also before any question: whatever would stop the build from starting.
    chosen(project, paid=p.wanted(build.folder, args.paid, args.limit) is not None)
    if not allow_paid(build, args, ask) or not approve(build, ask) or not answer(build, ask):
        return 1
    return asyncio.run(_start(build, project, notify=not args.no_notices))


def stop(args: argparse.Namespace) -> int:
    build = _build(args.project)
    if not build.running():
        print("Nothing is running for this project.")
        return 0
    build.button.press("now" if args.now else "after this step")
    if args.now:
        print("It is being cut off. The files go back to the last commit.")
    else:
        print("It stops after the step that it is on. To stop at once: facilitator stop --now")
    return 0


def status(args: argparse.Namespace) -> int:
    build = _build(args.project)
    now = build.status()
    print("Running" if now.running else "Not running")
    if now.running and now.pressed:
        print(f"You asked it to stop: {now.pressed}")
    for id, goal, how in now.steps:
        print(f"  {id}  {goal.splitlines()[0][:70]}\n      {how}")
    if now.last and not now.running:
        print(f"The last run ended: {now.last}")
    for one in now.questions:
        print(f"Waiting for your answer: {one.step}, {one.about} {one.name}")
    if now.questions:
        print("To see each and answer: facilitator start")
    print(summary(build, _mode(args.project)))
    print(f"The files: {build.work}")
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
                "--paid", metavar="MODEL", help="let this paid model build, for this build only"
            )
            more.add_argument(
                "--limit", type=float, metavar="DOLLARS", help="the most that it may cost in all"
            )
            more.add_argument(
                "--no-notices", action="store_true",
                help="send no desktop notice when the build needs you, ends or is stuck",
            )  # fmt: skip
        if name == "stop":
            more.add_argument(
                "--now", action="store_true", help="do not wait for the end of the step"
            )
    one = commands.add_parser(
        "judge", help="say whether each built step is right, and then see the verifier's verdict"
    )
    one.add_argument("project", nargs="?", default=".", help="the project folder")
    one = commands.add_parser("key", help="keep the API key for a paid model on this machine")
    one.add_argument("--remove", action="store_true", help="delete it from this machine")
    args = parser.parse_args(argv)
    if args.command == "setup":
        try:
            return setup(args)
        except (KeyboardInterrupt, EOFError):
            print("\nNothing was saved.", file=sys.stderr)
            return 1
    try:
        return {"start": start, "stop": stop, "status": status, "key": key, "judge": judge}[
            args.command
        ](args)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Start it again to go on from the last commit.", file=sys.stderr)
    except ValidationError as error:
        print(f"The plan cannot be used:\n{error}", file=sys.stderr)
    except (ValueError, RuntimeError, OSError) as error:
        print(error, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
