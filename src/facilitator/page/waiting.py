"""Everything that waits for the owner, from all projects and ideas, and what they said to it.

No item says anything about a verdict that the owner has not judged. It isn't left out of the
text here: it is never read into an item, and neither is a time, because that would say how long
the check took. `tests/test_page.py` looks for a marked verdict in every byte that is sent.
"""

from __future__ import annotations

import hashlib
import shlex
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, ValidationError

from facilitator.core import setup as s
from facilitator.core.build import JUDGEMENTS, Build, Judgement
from facilitator.core.history import Broken
from facilitator.core.plan import title as called
from facilitator.core.waiting import changed_before, let_go_on, shown, still_needed
from facilitator.planner import desk, examples
from facilitator.planner.command import PLAYED, can_play

UNREADABLE = (Broken, ValueError, OSError, RuntimeError, KeyError, subprocess.SubprocessError)


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Text(_Part):
    """One piece of what the owner reads. All of it is shown as plain text."""

    says: str
    head: str = ""
    how: Literal["words", "as it is", "command"] = "words"


class Say(_Part):
    """One thing that the owner can choose. None is ever chosen beforehand."""

    say: str
    label: str


class Item(_Part):
    kind: Literal["judge", "allow", "go on", "sign", "look"]
    project: str
    title: str
    texts: tuple[Text, ...] = ()
    choices: tuple[Say, ...] = ()
    before: str = ""  # What the owner has to know before they press the button.
    button: str = ""
    go: Literal["", "idea", "build"] = ""  # The screen where it is done. A button leads there.
    step: bool = False  # It is about a built step, which can be tried and whose change can be read.
    key: str = ""  # The fingerprint of all of this. An answer has to name it.

    def marked(self, *more: str) -> Item:
        """`more` is what the answer is about as well, and what the owner doesn't have to read."""
        text = "\0".join((self.model_dump_json(exclude={"key"}), *more))
        return self.model_copy(update={"key": hashlib.sha256(text.encode()).hexdigest()})


class Gone(Exception):
    """The owner answered something that is another one by now. Nothing was done."""


# What waits, with the time since when, and with what happens when the owner answers.
Act = Callable[[str], list[str]]
Found = tuple[float, Item, Act | None]


def command(*words: str) -> Text:
    return Text(head="In the terminal", says=shlex.join(["facilitator", *words]), how="command")


def _seconds(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


# --- A project ---


@dataclass(frozen=True)
class _Judged:
    build: Build
    step: str

    def __call__(self, said: str) -> list[str]:
        verdict = self.build.judge(self.step, cast(Judgement, said))
        older = [f"Older tests: {verdict.older}"] if verdict.older else []
        return [f"Recorded: you said {said}. The verifier says: {verdict.state}.", *older]


def _steps(build: Build, name: str) -> Iterator[Found]:
    """Built steps that the owner has not judged. The page says only that a verdict exists."""
    waiting = build.to_judge()
    if not waiting:
        return
    plan, verdicts = build.plan().named(), build.verdicts()
    for id in waiting:
        change, again = build.change(id), changed_before(verdicts[id])
        goal, _, more = plan[id].goal.partition("\n")
        own = list(dict.fromkeys(said for says in build.says(id) for said in says))
        item = Item(
            kind="judge", project=name, title=f"Is step {id} right? {goal}",
            texts=(
                *([Text(head="Look again", says=again)] if again else []),
                *([Text(says=more.strip())] if more.strip() else []),
                *(Text(head="" if n else "It has to hold", says=one.text)
                  for n, one in enumerate(plan[id].requirements)),
                *(Text(head="" if n else "It rests on this", says=said)
                  for n, said in enumerate(own)),
                Text(head="The files", says=str(build.work), how="command"),
            ),
            step=True,
            choices=tuple(Say(say=one, label=one.capitalize()) for one in JUDGEMENTS),
            before="The verifier has a verdict on this step. You see it after you have saved your "
            "own judgement. You can't change yours afterwards.",
            button="Save my judgement",
        )  # fmt: skip
        # When the verdict came, only to put them in order. It is never sent.
        when = datetime.fromisoformat(verdicts[id].time).timestamp()
        yield when, item.marked(change), _Judged(build, id)


def _allowed(build: Build, digest: str, again: Text) -> Act:
    def act(said: str) -> list[str]:
        one = next((one for one in build.questions() if one.digest() == digest), None)
        if one is None:
            raise Gone
        build.answer(one, allow=said == "allow")
        left = len(build.questions())
        then = f"{left} more to answer here." if left else f"To let the build go on: {again.says}"
        return [f"Recorded: {'allowed' if said == 'allow' else 'not allowed'}. {then}"]

    return act


def _project(folder: Path) -> Iterator[Found]:
    config = s.load(folder / "config.toml")
    where = config.get("project")
    where = where if isinstance(where, str) else ""
    name, build = Path(where).name if where else folder.name, Build(folder)
    if not (folder / "plan.json").exists():
        return
    start = command("start", *([where] if where else []))
    yield from _steps(build, name)
    ended = _seconds(folder / "ended.txt")
    questions = build.questions()
    for one in questions:
        about = {"dependency": "wants to use something from outside",
                 "test settings": "wants to change how the tests are run",
                 "older test": "wants to change an older test"}[one.about]  # fmt: skip
        item = Item(
            kind="allow", project=name, title=f"Step {one.step} {about}: {one.name}",
            texts=(Text(says=shown(build, one).strip("\n"), how="as it is"),),
            choices=(Say(say="allow", label="Allow it"), Say(say="refuse", label="Don't allow it")),
            before="The build has stopped until you decide.", button="Save my answer",
        )  # fmt: skip
        yield ended, item.marked(one.digest()), _allowed(build, one.digest(), start)
    if unclear := build.unclear():
        places = ", ".join(str(one.place) for one in unclear)
        yield _seconds(folder / "plan.json"), Item(
            kind="look", project=name, title="A plan has steps that only you can tell apart",
            texts=(Text(says=f"Step {places} of the plan may be an old one that was changed, or a "
                             "new one. You are asked in the terminal."), start),
        ).marked(), None  # fmt: skip
    elif unsigned := [called(id) for id, _ in build.unsigned()]:
        yield _seconds(folder / "plan.json"), Item(
            kind="sign", project=name, title="A plan isn't signed",
            texts=(Text(says=f"Not signed yet: {', '.join(unsigned)}."), start), go="build",
        ).marked(), None  # fmt: skip
    if (folder / "waits").exists() and build.running():
        paused = folder / "paused"
        why = paused.read_text() if paused.exists() else "other work on this computer"

        def go(_: str) -> list[str]:
            if not let_go_on(build):
                raise Gone
            return ["It goes on after the next calm stretch."]

        yield _seconds(folder / "waits"), Item(
            kind="go on", project=name, title="A build is paused, and waits for you",
            texts=(Text(head="Paused because of", says=why),),
            choices=(Say(say="go on", label="Let it go on"),),
            before="Nothing is lost while it waits.", button="Save my answer",
        ).marked(), go  # fmt: skip
    last = (folder / "ended.txt").read_text() if ended else ""
    left = None if questions else still_needed(build)
    if left is not None:
        if build.answered() and not left:
            title, text = "A build can go on", Text(says="You have answered all that it asked.")
        else:
            title = "A build has stopped because it needs you"
            text = Text(says="\n".join([last.splitlines()[0], *left]), how="as it is")
        yield ended, Item(
            kind="look", project=name, title=title, texts=(text, start), go="build",
        ).marked(), None  # fmt: skip


# --- An idea ---


def _idea(played: Path, path: Path) -> Iterator[Found]:
    at, name = desk.look(path), path.name.removesuffix("-draft.json")
    now = at.draft
    match at.stage:
        case "questions":
            title = "An idea has questions for you" if at.question else "An idea isn't finished"
            many = sum(len(one.questions) for one in now.batches) - len(at.said())
            says = f"{many} still to answer." if at.question else "The model has not read it yet."
        case "charter":
            title = "A charter isn't signed"
            says = f"It has {len(now.now.lines)} lines." if now.now else "It isn't written yet."
            if left := len(at.undecided()):
                says += f" {left} of them still need your decision."
        case "steps":
            title = "The steps of a plan aren't signed"
            steps = now.steps
            says = f"There are {len(steps.steps)}." if steps else "They aren't made yet."
        case "tests":
            title = "The tests in code aren't signed"
            left = len(examples.undecided(now.tests)) if now.tests else 0
            says = f"{left} are doubtful and need your decision." if left else "None is doubtful."
            says = says if now.tests else "They aren't written yet."
        case _:
            return
    here = can_play(path, now.source, played)
    yield _seconds(path), Item(
        kind="sign", project=name, title=title,
        texts=(Text(says=says if here else f"{says} Go on in the terminal, with the command that "
                         "you began with."),), go="idea" if here else "",
    ).marked(), None  # fmt: skip


# --- All of them ---


class Waiting:
    """`home` is the tool's own folder. What has not changed on the disk is not worked out again."""

    def __init__(self, home: Path, played: Path = PLAYED) -> None:
        self.home, self._idea = home, partial(_idea, played)
        self._known: dict[Path, tuple[object, list[Found]]] = {}

    def _stamp(self, path: Path) -> object:
        files = [path] if path.is_file() else [
            path / name for name in (
                "config.toml", "plan.json", "ended.txt", "waits", "paused", "store/history.jsonl",
                "record/record.git/packed-refs", "paid.json",
            )
        ] + sorted((path / "record/record.git/refs/heads").glob("**/*"))  # fmt: skip
        found: list[object] = []
        for one in files:
            try:
                about = one.stat()
                found.append((about.st_mtime_ns, about.st_size, about.st_ino))
            except OSError:
                found.append(None)
        # A build that waits, or that needs the owner, may start or end without touching a file.
        return None if path.is_dir() and found[3] else tuple(found)

    def _of(self, path: Path, read: Callable[[Path], Iterator[Found]]) -> list[Found]:
        stamp = self._stamp(path)
        if stamp is not None and (known := self._known.get(path)) and known[0] == stamp:
            return known[1]
        try:
            found = list(read(path))
        except (*UNREADABLE, ValidationError):
            name = path.name.removesuffix("-draft.json")
            text = Text(says=f"Something in {path} can't be read, so we don't know what waits.")
            unread = Item(kind="look", project=name, title="This can't be read", texts=(text,))
            found = [(_seconds(path), unread.marked(), None)]
        self._known[path] = (stamp, found)
        return found

    def _all(self) -> list[Found]:
        projects = [one for one in sorted((self.home / "projects").glob("*")) if one.is_dir()]
        ideas = sorted((self.home / "ideas").glob("*-draft.json"))
        found = [one for path in projects for one in self._of(path, _project)]
        found += [one for path in ideas for one in self._of(path, self._idea)]
        return sorted(found, key=lambda one: one[0])

    def items(self) -> list[Item]:
        """The oldest first."""
        return [item for _, item, _ in self._all()]

    def step(self, key: str) -> tuple[Build, Path, str] | None:
        """The built step that an item is about."""
        for path in sorted((self.home / "projects").glob("*")):
            for _, item, act in self._of(path, _project) if path.is_dir() else []:
                if item.key == key and item.step and isinstance(act, _Judged):
                    where = s.load(path / "config.toml").get("project")
                    return act.build, Path(str(where or "")), act.step
        return None

    def answer(self, key: str, said: str) -> list[str]:
        """Only for a click of the owner's. `key` is the fingerprint of the item that they read."""
        self._known.clear()  # Look again, whatever we think that we know.
        for _, item, act in self._all():
            if item.key == key and act and said in {one.say for one in item.choices}:
                return act(said)
        raise Gone


def as_json(items: list[Item]) -> list[dict[str, Any]]:
    return [one.model_dump(exclude_defaults=False) for one in items]
