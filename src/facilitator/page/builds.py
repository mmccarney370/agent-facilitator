"""The screen "The build": how each build stands, and the owner's clicks on it.

It shows what `facilitator status` says, in the same words. It has no rule of its own: signing,
stopping and starting are the functions and the program that the commands use.

**The button starts a build with free models only.** It takes nothing from the page but a click. The
program that it starts refuses by itself if the project may use a paid model.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from threading import Lock
from typing import Any

from pydantic import ValidationError

from facilitator.core import modes, password, telling, trace
from facilitator.core import paid as p
from facilitator.core import setup as s
from facilitator.core.build import Build
from facilitator.core.plan import WHOLE, title
from facilitator.page.idea import Act, Card, Fold, View, in_the_background, words
from facilitator.page.waiting import UNREADABLE, Gone, Text, command
from facilitator.planner.desk import Refused

SAID = "start-said.txt"  # Why a build that was started here did not go on.
MOST = 4000  # Characters of it that are shown.
NOTHING = (
    "There is no build yet. A new project begins in the terminal, because it asks which models to "
    "use. Make a new, empty folder for it."
)
FREE = (
    "It uses free models on this computer only, and can't spend money. It goes on if you close "
    "this page."
)
Do = Callable[[dict[str, str]], Sequence[str]]


class Started:
    """A build that the page has started. It is a program of its own, and outlives the page."""

    def __init__(self, folder: Path, project: Path) -> None:
        self.said, self.since = folder / SAID, time.monotonic()
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        with os.fdopen(os.open(self.said, flags, 0o600), "w") as said:
            self.program = subprocess.Popen(  # noqa: S603 - our own command, and no word of the page
                [sys.executable, "-m", "facilitator.cli", "start", str(project), "--free-only"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=said,
                start_new_session=True,
            )

    def begins(self) -> bool:
        return self.program.poll() is None

    def refused(self) -> str:
        """In the command's own words. Empty if nothing was wrong."""
        if not self.program.poll():
            return ""
        text = self.said.read_text(errors="replace").strip()
        if not text or "Traceback (most recent call last)" in text:
            # A fault of ours. What it holds is nothing that anybody has looked through.
            return f"It broke off, and that is a fault of the tool. The details: {self.said}"
        return text[-MOST:]


class Builds:
    def __init__(self, home: Path) -> None:
        self.home = home
        self.open = ""  # The name of the folder of the build that is shown.
        self._started: dict[str, Started] = {}
        self._acts: dict[str, Do] = {}
        self._steps: dict[str, tuple[Build, Path, str]] = {}
        self._known: dict[Path, tuple[object, list[Card], dict[str, Do], Any]] = {}
        self._looks, self._does = Lock(), Lock()

    # --- What the server asks for. ---

    async def view(self, told: Sequence[str] = ()) -> dict[str, Any]:
        return await asyncio.to_thread(self.look, told)

    async def do(self, key: str, said: dict[str, str]) -> tuple[bool, list[str]]:
        """Only for a click of the owner's. If something was done, and what to tell them."""

        def act() -> tuple[bool, list[str]]:
            with self._does:  # One after the other, so that nothing is started or signed twice.
                self._known.clear()  # Look again, whatever we think that we know.
                self.look()
                if (it := self._acts.get(key)) is None:
                    raise Gone
                try:
                    return True, [one for one in it(said) if one]
                except (Refused, *UNREADABLE) as error:
                    return False, [f"Nothing was done: {error}"]
                finally:
                    self._known.clear()

        return await asyncio.to_thread(act)

    def step(self, key: str) -> tuple[Build, Path, str] | None:
        """The step that a card on the page is about."""
        return self._steps.get(key)

    def look(self, told: Sequence[str] = ()) -> dict[str, Any]:
        with self._looks:
            self._acts, self._steps = {}, {}
            view, since = self._view(tuple(told))
            return view.model_dump() | {"seconds": since}

    # --- The pieces. ---

    def _act(self, label: str, about: object, do: Do, **more: Any) -> Act:
        """`about` is all that the owner reads there and that their click is about."""
        text = json.dumps(["build", label, about], ensure_ascii=False, default=str)
        key = hashlib.sha256(text.encode()).hexdigest()
        self._acts[key] = do
        return Act(label=label, key=key, **more)

    def _folders(self) -> list[Path]:
        found = [one for one in (self.home / "projects").glob("*") if (one / "plan.json").exists()]

        def order(folder: Path) -> tuple[bool, float, str]:
            """What runs comes first, then what was worked on last."""
            times = [
                (folder / name).stat().st_mtime
                for name in ("plan.json", "time.json")
                if (folder / name).exists()
            ]
            return not Build(folder).running(), -max(times, default=0.0), folder.name

        return sorted(found, key=order)

    def _view(self, told: tuple[str, ...]) -> tuple[View, int]:
        folders = self._folders()
        if not folders:
            text = Text(
                head="In the terminal",
                how="command",
                says="facilitator setup FOLDER\nfacilitator start FOLDER --plan FILE",
            )
            idea = Text(
                head="Or, with an idea that you have signed",
                how="command",
                says="facilitator setup FOLDER\nfacilitator start FOLDER --idea NAME",
            )
            card = Card(texts=(*words(NOTHING), text, idea))
            return View(place="none", title="The build", cards=(card,), told=told), 0
        by_name = {one.name: one for one in folders}
        if self.open not in by_name:
            self.open = ""
        folder = by_name.get(self.open) or (folders[0] if len(folders) == 1 else None)
        if folder is None:
            cards = [self._short(one) for one in folders]
            return View(place="all", title="The build", cards=tuple(cards), told=told), 0
        back = [self._all()] if len(folders) > 1 else []
        started, working, since = self._started.get(folder.name), "", 0
        refused = started.refused() if started else ""  # Asked once, or it may end in between.
        if started and not refused and started.begins() and not Build(folder).running():
            working = "It is starting. The models are looked at and loaded first."
            since = int(time.monotonic() - started.since)
        cards = [*self._cards(folder, bool(working), refused), *back]
        view = View(
            place=f"build {folder.name}",
            title="The build",
            cards=tuple(cards),
            told=told,
            working=working,
        )
        return view, since

    def _all(self) -> Card:
        def show(_: dict[str, str]) -> list[str]:
            self.open = ""
            return []

        return Card(acts=(self._act("Show all builds", "all", show),))

    def _short(self, folder: Path) -> Card:
        def show(_: dict[str, str]) -> list[str]:
            self.open = folder.name
            return []

        try:
            build, (_, name) = Build(folder), _project(folder)
            now = build.status()
            texts = words("Running." if now.running else "Not running.", now.summary.told()[0])
        except (*UNREADABLE, ValidationError):
            name, texts = folder.name, words(f"Something in {folder} can't be read.")
        return Card(head=name, texts=texts, acts=(self._act("Show it", folder.name, show),))

    def _cards(self, folder: Path, starts: bool, refused: str) -> list[Card]:
        """Worked out again only if something changed on the disk."""
        stamp = (_stamp(folder), Build(folder).running(), starts, refused)
        known = self._known.get(folder)
        if known is None or known[0] != stamp:
            acts, steps = self._acts, self._steps
            self._acts, self._steps = {}, {}
            try:
                cards = self._build(folder, starts, refused)
            except (*UNREADABLE, ValidationError):
                texts = words(f"Something in {folder} can't be read, so we don't know how it is.")
                cards, self._acts = [Card(head="This can't be read", texts=texts)], {}
            known = stamp, cards, self._acts, self._steps
            self._known[folder] = known
            self._acts, self._steps = acts, steps
        self._acts |= known[2]
        self._steps |= known[3]
        return known[1]

    def _build(self, folder: Path, starts: bool, refused: str) -> list[Card]:
        build, (project, name) = Build(folder), _project(folder)
        config = s.load(folder / "config.toml")
        now = telling.of(build, modes.of(config))
        free = modes.of(config) == modes.FREE and p.paid(folder) is None
        cards = []
        if refused:
            cards.append(
                Card(
                    head="It was not started, or it did not go on",
                    how="needs you",
                    texts=(Text(says=refused, how="as it is"),),
                )
            )
        cards.append(self._head(build, project, name, now, free=free, starts=starts))
        if free and not now.running and not starts:
            cards += self._to_sign(build)
        cards += self._each_step(build, project, now)
        some = [
            Card(
                head="Summary",
                texts=(
                    *words(*now.summary, *now.allowed),
                    Text(head="The files", says=now.files, how="command"),
                ),
            )
        ]
        if signed := trace.told(build.signed_list):
            fold = Fold(
                label="Signed so far",
                texts=words(
                    *signed, "You got a notice for these. If one isn't yours, stop the build."
                ),
            )
            some = [some[0].model_copy(update={"folds": (fold,)})]
        return cards + some

    def _head(
        self,
        build: Build,
        project: Path | None,
        name: str,
        now: telling.Told,
        *,
        free: bool,
        starts: bool,
    ) -> Card:
        """How it is, and the one thing that can be done about it."""
        texts, acts, go = [*words(*now.notes, now.last, *now.questions)], list[Act](), False
        terminal = command("start", *([str(project)] if project else []))
        stands = build.standing()
        left = [id for id, _, _ in now.steps if id not in stands.built or id in stands.again]
        if now.running:
            acts = self._stops(build)
        elif starts:
            pass
        elif project is None:
            texts += words("Its project folder isn't known, so it can't be started from here.")
        elif build.unclear():
            texts += [
                *words(
                    "Some steps of the plan may be old ones that were changed. Only you "
                    "can say which. You are asked in the terminal."
                ),
                terminal,
            ]
        elif not free:
            texts += [
                *words(
                    "This project may use a paid model. So you sign and start it in the "
                    "terminal, and there is no button for it here."
                ),
                terminal,
            ]
        elif now.questions:
            go = True
        elif unsigned := build.unsigned():
            many = len(unsigned)
            texts += words(
                f"{many} part{'s' * (many > 1)} of the plan still need{'s' * (many == 1)} "
                "your signature, below. Nothing starts before that."
            )
        elif left:
            acts = [self._start(build, project, now)]
        if not go and build.to_judge():
            go = True
        return Card(
            over=name,
            head=now.state,
            texts=tuple(texts),
            acts=tuple(acts),
            go="waiting" if go else "",
            how="needs you" if go else "",
        )

    def _start(self, build: Build, project: Path, now: telling.Told) -> Act:
        def start(_: dict[str, str]) -> list[str]:
            if self._started.get(build.folder.name) and self._started[build.folder.name].begins():
                raise Gone
            self._started[build.folder.name] = Started(build.folder, project)
            return []

        label = "Go on with free models" if build.begun() else "Start with free models"
        head = build.snapshots.head() if build.begun() else ""
        about = [str(build.folder), build.kept_text(), head, now.last]
        return self._act(label, about, start, before=FREE)

    def _stops(self, build: Build) -> list[Act]:
        def stop(how: Any, told: str) -> Do:
            def act(_: dict[str, str]) -> list[str]:
                build.button.press(how)
                return [told]

            return act

        name = str(build.folder)
        after = self._act(
            "Stop after this step",
            name,
            stop("after this step", "It stops after this step."),
            before="No work is lost.",
        )
        at_once = self._act(
            "Stop now",
            name,
            stop("now", "It is being cut off."),
            before="The files go back to the last finished step. Only finished work that waits "
            "for its check is kept.",
        )
        return {None: [after, at_once], "after this step": [at_once], "now": []}[
            build.button.pressed()
        ]

    def _to_sign(self, build: Build) -> list[Card]:
        """Each part by itself, and only what is different if it was signed before."""
        if build.unclear() or build.questions():
            return []
        cards = []
        for name, text in build.unsigned():
            heading, lines = build.to_sign(name, text)
            word = f"sign {name}"
            before = f'To sign it, type "{word}" and then press the button. Enter does nothing.'
            if name == WHOLE and password.on():
                before += (
                    " Then your computer asks for your password, in a window of its own. "
                    "Never type it into this page."
                )
            act = self._act(
                f"Sign {title(name)}",
                [str(build.folder), name, text, *lines],
                self._signs(build, name, text, word),
                word=word,
                before=before,
            )
            read = Text(says="\n".join(lines).strip("\n"), how="as it is")
            cards.append(
                Card(over="Not signed", head=heading, texts=(read,), acts=(act,), how="needs you")
            )
        return cards

    @staticmethod
    def _signs(build: Build, name: str, text: str, word: str) -> Do:
        def sign(said: dict[str, str]) -> list[str]:
            if said.get("word") != word:
                raise Refused(f'Nothing is signed. The word to type is "{word}".')
            build.sign(name, text, trace.PAGE)
            in_the_background("signed")
            return [f"Signed: {title(name)}."]

        return sign

    def _each_step(self, build: Build, project: Path | None, now: telling.Told) -> list[Card]:
        cards = [Card(head="The steps", how="title")]
        if now.names:
            cards.append(Card(texts=words(now.names)))
        built, waits = build.standing().built, build.to_judge()
        for id, goal, how in now.steps:
            key = ""
            if id in built and project:
                text = json.dumps(["step", str(build.folder), id, built[id].commit.name])
                key = hashlib.sha256(text.encode()).hexdigest()
                self._steps[key] = build, project, id
            says = (how[:1].upper() + how[1:]).replace("\n      ", "\n")
            cards.append(
                Card(
                    over=id,
                    head=goal,
                    texts=words(says),
                    step=key,
                    how="needs you" if id in waits else "",
                )
            )
        return cards


def _project(folder: Path) -> tuple[Path | None, str]:
    """The project that this folder of ours belongs to, and its name."""
    where = s.load(folder / "config.toml").get("project")
    if not isinstance(where, str) or not where:
        return None, folder.name
    project = Path(where)
    # The command works out the folder from the project. Both have to name each other.
    fits = project.is_dir() and s.config_path(project).parent.resolve() == folder.resolve()
    return project if fits else None, project.name


def _stamp(folder: Path) -> object:
    found: list[object] = []
    names = (
        "config.toml",
        "plan.json",
        "ended.txt",
        "waits",
        "paused",
        "stop",
        "time.json",
        "store/history.jsonl",
        "signed.jsonl",
        "record/record.git/packed-refs",
        "paid.json",
        "record/record.git/refs/heads/run",
    )
    for path in (*(folder / name for name in names), s.home() / "ask-for-my-password"):
        try:
            about = path.stat()
            # The time that was used is written every second. It is shown in minutes.
            when = int(about.st_mtime // 30) if path.name == "time.json" else about.st_mtime_ns
            found.append((when, 0 if path.name == "time.json" else about.st_size))
        except OSError:
            found.append(None)
    return tuple(found)
