"""Starts, stops and goes on with the build of one project, and says where it is.

Everything is kept in the tool's own folder for the project: the plan, the record, the evidence and
the copy that the agent works on. The project's own folder is only read, once, at the start.

Every build is in shadow mode: the verdicts are recorded and change nothing. That stays so until a
verifier has passed its bar on this machine.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal, get_args

from facilitator.agents.turn import Decide
from facilitator.core import password, trace
from facilitator.core.control import Button, Clock, Halted, controlled
from facilitator.core.coordinator import Ended, run_project
from facilitator.core.history import Choice, ModeSet, Outcome, OwnerSaid
from facilitator.core.paid import paid
from facilitator.core.plan import (
    CHARTER,
    WHOLE,
    Plan,
    Unclear,
    WhichStep,
    name_steps,
    title,
    to_read,
    whole,
)
from facilitator.core.record import Decision, Row
from facilitator.core.session import Prove, StartAgent
from facilitator.core.standing import Standing, look_of, rows_of, stands
from facilitator.core.store import Store, charter_text
from facilitator.core.unchecked import Unchecked
from facilitator.policy.proposal import ABOUT_TESTS, Answered, Proposal, allowed, latest
from facilitator.verify.evidence import run_requirement_checks
from facilitator.verify.judge import Judge, Said
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.stop import OlderTests
from facilitator.verify.suite import Suite
from facilitator.workspace.fresh_copy import find_secrets
from facilitator.workspace.snapshots import Snapshots, all_files, replace_contents

Judgement = Literal["right", "wrong", "unsure"]
JUDGEMENTS: tuple[Judgement, ...] = get_args(Judgement)


@dataclass(frozen=True)
class Verdict:
    """What the verifier said about a step, and what the owner said without having seen that."""

    entry: int  # Where the history holds it.
    state: str
    older: str = ""
    owner: str = ""  # Empty until the owner has judged the step.
    time: str = ""
    # The steps before it that had changed, if the verifier looked at this one again because of it,
    # and what the owner had said about the step before that.
    again: tuple[str, ...] = ()
    before: str = ""


@dataclass(frozen=True)
class Summary:
    """A run in numbers. "The checks passed" and "proven" are two things, and stay apart.

    The verifier's verdicts count only for steps that the owner has judged. The others are hidden,
    here as well, because a sum would give them away.
    """

    steps: int
    built: int
    hidden: int  # Steps whose verdict waits for the owner's own judgement.
    passed: int  # Of the judged ones: the verifier's checks passed.
    proven: int  # Of those: the owner also said that the step is right.
    doubt: int  # Of the judged ones: the verifier or the owner did not say so.
    questions: int
    again: int = 0  # Built steps that have to be checked again. They count as neither.

    def told(self) -> list[str]:
        lines = [f"Built: {self.built} of {self.steps} steps"]
        if self.again:
            lines.append(
                f"To check again: {self.again}, because a step before changed after it was built"
            )
        judged = self.passed + self.doubt
        if judged:
            lines += [
                f"Judged by you: {judged}",
                f"  The verifier's checks passed: {self.passed}",
                f'  Proven, which needs the checks and your own "right": {self.proven}',
                f"  In doubt: {self.doubt}",
            ]
        if self.hidden:
            lines.append(
                f"Waiting for your judgement: {self.hidden}. The verifier's verdict on them is "
                "hidden until then: facilitator judge"
            )
        if self.questions:
            lines.append(f"Waiting for your answer: {self.questions}. To answer: facilitator start")
        return lines


@dataclass(frozen=True)
class Status:
    steps: tuple[tuple[str, str, str], ...]  # Id, goal, and how it stands.
    running: bool
    pressed: str | None
    minutes_today: float  # Of the agent's.
    minutes: float
    checks_today: float  # The same of our own checks.
    checks: float
    last: str  # How the last run ended.
    questions: tuple[Proposal, ...] = ()  # What waits for the owner's answer.
    summary: Summary = Summary(0, 0, 0, 0, 0, 0, 0)


class Build:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.work = folder / "work"
        self._plan, self._last, self._open = (
            folder / "plan.json", folder / "ended.txt", folder / "unfinished",
        )  # fmt: skip
        self.store = Store(folder / "store")
        self.snapshots = Snapshots(folder / "record")
        self.button = Button(folder)

    def kept_text(self) -> str:
        return self._plan.read_text() if self._plan.exists() else ""

    def _kept(self) -> Plan:
        if not self._plan.exists():
            raise ValueError("this project has no plan yet: give one with --plan")
        return Plan.model_validate_json(self._plan.read_text())

    def plan(self) -> Plan:
        """The plan, with a name for every step. It is "?2" if nobody has said yet which one the
        second step is. That can only be so in a build from before the names were kept."""
        plan = self._kept()
        if all(step.id for step in plan.steps):
            return plan
        plan, _ = self._older(plan)
        names = [step.id or f"?{place}" for place, step in enumerate(plan.steps, 1)]
        return plan.with_names(names)

    def unclear(self) -> list[Unclear]:
        """The steps of the kept plan for which only the owner can say which ones they are."""
        plan = self._kept() if self._plan.exists() else None
        return [] if plan is None or all(step.id for step in plan.steps) else self._older(plan)[1]

    def _versions(self) -> dict[str, set[str]]:
        """Every step that was ever built, with the digests of the versions that were."""
        found = dict[str, set[str]]()
        for row in self._rows():
            found.setdefault(row.result.step, set()).add(row.result.text)
        return dict(sorted(found.items(), key=lambda one: (len(one[0]), one[0])))

    def _older(self, plan: Plan) -> tuple[Plan, list[Unclear]]:
        """A plan from before the names were kept. Its steps were called by their places.

        That is only safe if every commit fits the step that now has its place. Otherwise the steps
        have moved or changed since, and each is looked for among what was built.
        """
        built, places = self._versions(), [f"S{n}" for n in range(1, len(plan.steps) + 1)]
        now = dict(zip(places, plan.steps, strict=True))
        if all(
            id in now and texts == {digest(now[id].called(id).text())}
            for id, texts in built.items()
        ):  # fmt: skip
            return plan.with_names(places), []
        return name_steps(plan, built, taken=self._ever())

    def _ever(self) -> set[str]:
        """Every name that a step of this project had, as far as anything was signed or built."""
        said = {one.about for one in self.store.history.decisions().decisions}
        return (said | {*self._versions()}) - {CHARTER, WHOLE}

    def take_plan(self, text: str, said: Mapping[int, str] | None = None) -> None:
        """Keep a plan. One that is not valid is refused, and the old one stays.

        So does it as long as it is not clear which of the steps are old ones. `said` is what the
        owner answered about that, for each place in the new plan.
        """
        new = Plan.model_validate_json(text)
        with self.store.only_run():
            built, before = self._versions(), dict[str, set[str]]()
            if self._plan.exists():
                old = self.plan()
                before = {id: {digest(step.text())} for id, step in old.named().items()}
                if self.unclear():
                    before = built
                self._keep_signed()
            gone = {id: texts for id, texts in built.items() if id not in before}
            plan, unclear = name_steps(new, before, gone=gone, taken=self._ever(), said=said)
            if unclear:
                raise WhichStep(unclear)
            self._write(plan)

    def _write(self, plan: Plan) -> None:
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        part = self._plan.with_suffix(".part")
        part.write_text(plan.model_dump_json(indent=1) + "\n")
        part.replace(self._plan)

    def says(self, id: str) -> list[tuple[str, ...]]:
        """For each requirement of a step, what the owner said that it rests on. Nothing if the plan
        didn't begin as an idea."""
        return [one.says if one else () for one in self.plan().sources(id)]

    def _left_out(self, plan: Plan) -> set[str]:
        """The steps that were signed or built once, and are no longer in the plan."""
        return self._ever() - {step.id for step in plan.steps}

    def _texts(self) -> dict[str, str]:
        """All that the owner signs, in the order in which they read it."""
        plan, money = self.plan(), paid(self.folder)
        return {
            CHARTER: charter_text(plan.rules()),
            **{id: step.text() for id, step in plan.named().items()},
            WHOLE: whole(plan, self._left_out(plan), money.model_dump() if money else None),
        }

    def _signatures(self) -> dict[str, Decision]:
        """The owner's last word on each part."""
        return {
            one.about: one
            for one in self.store.history.decisions().decisions
            if one.says in ("approve", "withdraw")
        }

    def _is_signed(self, name: str, text: str, last: Mapping[str, Decision]) -> bool:
        said = last.get(name)
        return said is not None and said.says == "approve" and said.digest == digest(text)

    def unsigned(self) -> list[tuple[str, str]]:
        """What the owner has not signed, or not in this version: its name and its text."""
        last = self._signatures()
        return [
            (name, text)
            for name, text in self._texts().items()
            if not self._is_signed(name, text, last)
        ]

    def _keep_signed(self) -> None:
        """Older builds kept only the digest of what was signed. While the text is still there, it
        is kept too, so that the owner can be shown what a later change changes."""
        last = self._signatures()
        for name, text in self._texts().items():
            if self._is_signed(name, text, last):
                self.store.keep_signed(text)

    def to_sign(self, name: str, text: str) -> tuple[str, list[str]]:
        """What the owner reads before they sign a part: a heading, and either all of it or only
        what is different from the version that they signed last."""
        said = self._signatures().get(name)
        before = self.store.signed(said.digest) if said else None
        goals = {step.id: step.goal.splitlines()[0] for step in self.plan().steps}
        if name == WHOLE:
            for id in self._left_out(self.plan()):
                old = self.version(id)
                goal = old.goal.splitlines()[0] if old else ""
                goals[id] = goal
        heading = title(name)
        if before is not None:
            heading += ": only what changed since you signed it (- before, + now)"
        elif said:
            heading += ": changed since you signed it. The old words weren't kept, so this is all"
        lines = to_read(name, text, before, goals)
        if name == WHOLE and (gone := sorted(self._left_out(self.plan()) & {*self._versions()})):
            lines.append(
                f"Built before, and no longer in the plan: {', '.join(gone)}. What was built stays "
                "in the files, unless you plan a step that takes it out."
            )
        return heading, lines

    def version(self, id: str, text: str = "") -> Step | None:
        """A step as it was signed with this digest, or as it was signed last. None if its words
        weren't kept."""
        now = self.plan().named().get(id)
        if now and text in ("", digest(now.text())):
            return now
        said = self._signatures().get(id)
        found = self.store.signed(text or (said.digest if said else ""))
        if found is None:
            return None
        row = json.loads(found)
        needs = tuple(Requirement(**one) for one in row["requirements"])
        return Step(row["goal"], needs, tuple(row["approved"]), row["id"])

    def sign(self, name: str, text: str, where: str = trace.TERMINAL) -> None:
        """Only for the owner's own command, after the owner has read this text."""
        self._as_read(name, text)
        if name == WHOLE:
            # Nothing is built or spent without this one, so the lock is here, whoever calls.
            password.confirm("money" if paid(self.folder) else "plan")
            self._as_read(name, text)  # The window may have been open for a while.
        self.store.keep_signed(text)
        said = Decision(about=name, digest=digest(text), says="approve")
        self.store.history.add(OwnerSaid(decision=said))
        trace.add(self.signed_list, title(name), where)

    @property
    def signed_list(self) -> Path:
        return self.folder / "signed.jsonl"

    def _as_read(self, name: str, text: str) -> None:
        if (name, text) not in self.unsigned():
            raise ValueError(f"{title(name)} has changed since you read it, so nothing is signed")
        if name.startswith("?"):
            raise ValueError("nobody has said yet which step this is")

    def _asked(self) -> tuple[list[Proposal], list[Answered]]:
        """What the last stop needed the owner for, and what they said since then.

        An older answer does not count: the session may have done again what was refused.
        """
        answers: list[Answered] = []
        for entry in reversed(self.store.history.read()):
            if isinstance(entry.body, Answered):
                answers.insert(0, entry.body)
            state = entry.body.state if isinstance(entry.body, Choice) else {}
            if "verdict" in state and "again" not in state:
                # What was asked about another version of the step, or about one that is gone, is no
                # question any more. That work goes back to the last commit, see `run`.
                asks = state.get("asks", ()) if self._is_now(state) else ()
                return [Proposal(**one) for one in asks], answers
        return [], answers

    def _is_now(self, state: Mapping[str, Any]) -> bool:
        """Is this stop about a step of the plan as it is now?"""
        plan = self.plan().named()
        if "id" in state:
            return state["id"] in plan and digest(plan[state["id"]].text()) == state["text"]
        return state["brief"] in {step.brief() for step in plan.values()}  # From an older build.

    def _overtaken(self) -> bool:
        """The last run left work that was not kept, on a step that has changed since."""
        for entry in reversed(self.store.history.read()):
            state = entry.body.state if isinstance(entry.body, Choice) else {}
            if "verdict" in state:
                return not state.get("commit") and not self._is_now(state)
        return False

    def questions(self) -> list[Proposal]:
        """What waits for the owner's answer."""
        asked, answers = self._asked()
        said = {one.proposal.digest() for one in answers}
        return [one for one in asked if one.digest() not in said]

    def answered(self) -> list[Proposal]:
        """What the last stop needed the owner for, and has an answer now."""
        waits = self.questions()
        return [one for one in self._asked()[0] if one not in waits]

    def answer(self, proposal: Proposal, *, allow: bool) -> None:
        """Only for the owner's own command, after the owner has read this very proposal."""
        if proposal not in self.questions():
            raise ValueError(f"nobody asked about this: {proposal.name}")
        self.store.history.add(Answered(proposal=proposal, says="allow" if allow else "refuse"))

    def origin(self, proposal: Proposal) -> Step | None:
        """The step that wrote an older test as it is now, in the version that did. None if it was
        there from the start."""
        path = proposal.name.partition("::")[0]
        rows = {row.commit.name: row.result for row in self._rows()}
        found = None
        with TemporaryDirectory(prefix="facilitator-origin-") as temp:
            for number, (name, tree, _) in enumerate(self.snapshots.commits()):
                folder = Path(temp, str(number))
                folder.mkdir()
                self.snapshots.write_tree(tree, folder)
                file = folder / path
                there = file.is_file() and proposal.old in file.read_text(errors="replace")
                if there and found is None:
                    found = rows.get(name)
                elif not there:
                    found = None
        if not found:
            return None
        unknown = Requirement("", "an earlier version, whose words weren't kept")
        return self.version(found.step, found.text) or Step("", (unknown,), id=found.step)

    def _rows(self) -> list[Row]:
        """The commits that hold work on a step."""
        return rows_of(self.snapshots.commits(), self.store.results()) if self.begun() else []

    def standing(self) -> Standing:
        looks = [
            look
            for entry in self.store.history.read()
            if isinstance(entry.body, Choice) and (look := look_of(entry.body.state))
        ]
        return stands(self.plan().named(), self._rows(), looks)

    def _said(self) -> Said:
        answered = self.store.history.decisions().answered
        # Also of steps that have changed since: what was allowed then is still in the files.
        return Said(allowed(answered, *ABOUT_TESTS), {row.result.step for row in self._rows()})

    def _answers_told(self) -> str:
        """For the session that goes on with the work: what the owner said about it."""
        lines = []
        for one in latest(self._asked()[1]):
            what = f"the {one.proposal.about} {one.proposal.name}"
            if one.says == "allow":
                lines.append(f"- Allowed: {what}, exactly as it is now.")
            elif one.proposal.about == "older test":
                lines.append(f"- Not allowed: changing {what}. Put it back, and make it pass.")
            elif one.proposal.about == "test settings":
                lines.append(f"- Not allowed: changing {what}. Put it back as it was.")
            else:
                lines.append(f"- Not allowed: {what}. Do without it.")
        if not lines:
            return ""
        return (
            "\n\nYou may find work on this step in the files already. "
            "The owner was asked about it and says:\n" + "\n".join(lines)
        )

    def begun(self) -> bool:
        """The project was copied. From then on, only that copy is used."""
        return (self.folder / "record" / "record.git").exists()

    def no_secrets(self, project: Path) -> None:
        """An agent can read all that it is given, and a model elsewhere may be told of it."""
        if found := [] if self.begun() else find_secrets(project, all_files(project)):
            raise ValueError(
                "Nothing was copied or started. This looks like a key or another secret:\n  "
                + "\n  ".join(found)
                + "\nMove it out of the project, and start again. If it is real and others could "
                "read it, make a new one."
            )

    async def run(
        self,
        project: Path,
        start_agent: StartAgent,
        judge: Callable[[Suite | None], Judge],
        decide: Decide,
        prove: Prove | None = None,
        *,
        every: float = 1,
        gate: Callable[[], Awaitable[None]] | None = None,
    ) -> Ended | Halted:
        """Start, or go on from the last commit. It ends when the owner is needed.

        `gate` is quiet mode's. Each run of checks waits there before it begins, as each request
        of the agent does at its proxy. What is under way is never cut off.
        """
        if self.unclear():
            raise WhichStep(self.unclear())
        plan = self.plan()
        if unsigned := self.unsigned():
            names = ", ".join(title(name) for name, _ in unsigned)
            raise ValueError(f"not approved yet: {names}")
        suite = Suite(**plan.tests.model_dump()) if plan.tests else None
        if open_ := self.questions():
            raise ValueError(f"not answered yet: {', '.join(one.name for one in open_)}")
        verify = judge(suite)
        verify.said = self._said
        with self.store.only_run():
            self._write(plan)  # With the names, so that they no longer rest on anything else.
            self._keep_signed()
        if not self.begun():
            self.no_secrets(project)
            self.snapshots.start(project)
            replace_contents(self.snapshots.verified, self.work)
        elif self._open.exists() or self._overtaken():
            # The last run was cut off in the middle of some work, or that work was for a version of
            # a step that is no longer signed.
            self.snapshots.recover()
            self.snapshots.restore(self.work)
        self._open.touch()
        self.button.release()
        clock = Clock(self.folder)

        async def checks(*args: Any, **more: Any) -> Any:
            if gate is not None:
                await gate()
            return await run_requirement_checks(*args, **more)

        ended = await controlled(
            run_project(
                plan.named(), self.work, self.snapshots, start_agent, verify, decide, self.store,
                checks, suite=verify.suite_passes if suite else None,
                again=verify.again, shadow=True, charter=plan.rules(), prove=prove,
                note=self._answers_told(), clock=clock,
                unchecked=Unchecked(self.folder / "unchecked"),
            ),
            self.button,
            clock,
            plan.minutes.limits(),
            self.snapshots.head,
            every=every,
        )  # fmt: skip
        self._last.write_text(ended.why if isinstance(ended, Halted) else told(ended))
        if isinstance(ended, Ended):
            self._open.unlink()
        return ended

    def ended_by(self, why: str) -> None:
        """What `status` says about the last run, if more is known than the run itself knew."""
        self._last.write_text(why)

    def running(self) -> bool:
        try:
            with self.store.only_run(patience=0):
                return False
        except RuntimeError:
            return True

    def mode_changes(self) -> list[tuple[str, ModeSet]]:
        """Every change of what a build may use, with its time, the oldest first."""
        return [
            (entry.time, entry.body)
            for entry in self.store.history.read()
            if isinstance(entry.body, ModeSet)
        ]

    def record_mode(self, new: str, *, by_setup: bool) -> ModeSet | None:
        """Write a change of the mode into the history. None if it is what was recorded last.

        `by_setup`: the owner's own command made it. Otherwise the saved choice was found changed,
        and nobody knows who did that.
        """
        changes = self.mode_changes()
        old = changes[-1][1].new if changes else ""
        if old == new:
            return None
        if by_setup:
            by = "the owner, with `facilitator setup`"
        elif old:
            by = "not known: the saved choice was changed outside `facilitator setup`"
        else:
            by = "not known: it was first seen when a build started"
        change = ModeSet(old=old, new=new, by=by)
        self.store.history.add(change)
        return change

    def verdicts(self) -> dict[str, Verdict]:
        """The last verdict on each step as it is built and signed now, with the owner's own
        judgement of it if there is one.

        A verdict belongs to a commit, and the commit names the step and its version. One about
        work that was never kept, or about an older version, says nothing about what is there now.
        """
        built, judged = self.standing().built, dict[int, str]()
        by_commit = {row.commit.name: id for id, row in built.items()}
        found = dict[str, Verdict]()
        for entry in self.store.history.read():
            body = entry.body
            if isinstance(body, Outcome) and body.confirmed_by == "owner":
                judged[body.of] = body.ended
            if not isinstance(body, Choice) or "verdict" not in body.state:
                continue
            look, before = look_of(body.state), ""
            if look:
                if look.step not in built or look.text != built[look.step].result.text:
                    continue
                id = look.step
                before = judged.get(found[id].entry, "") if id in found else ""
            elif (body.state.get("commit") or "") in by_commit:
                id = by_commit[body.state["commit"]]
            else:
                continue
            older = body.state["verdict"].get("evidence", {}).get("older")
            found[id] = Verdict(
                entry.number,
                str(body.state["verdict"]["state"]).replace("_", " "),
                OlderTests(**older).told() if older else "",
                time=entry.time,
                again=tuple(body.state.get("again", ())),
                before=before,
            )
        return {id: replace(one, owner=judged.get(one.entry, "")) for id, one in found.items()}

    def to_judge(self) -> list[str]:
        """The built steps whose verdict the owner has not judged yet, in the plan's order."""
        verdicts, again = self.verdicts(), self.standing().again
        return [
            id for id in self.plan().named()
            # What will be looked at again is judged after that, and not twice.
            if id in verdicts and not verdicts[id].owner and id not in again
        ]  # fmt: skip

    def judge(self, step: str, said: Judgement) -> Verdict:
        """Only for the owner's own command. Returns the verdict, which may be shown from now on."""
        if step not in self.to_judge():
            raise ValueError(f"{step} has no verdict that waits for you")
        if said not in JUDGEMENTS:
            raise ValueError(f"say one of: {', '.join(JUDGEMENTS)}")
        verdict = self.verdicts()[step]
        self.store.history.add(
            Outcome(of=verdict.entry, ended=said, failed=said == "wrong", confirmed_by="owner")
        )
        return self.verdicts()[step]

    def change(self, step: str) -> str:
        """The command that shows what a step changed. Empty if it is not built as it is now."""
        row = self.standing().built.get(step)
        where = self.folder / "record" / "record.git"
        return f"git --git-dir='{where}' show {row.commit.name}" if row else ""

    def status(self) -> Status:
        plan, clock = self.plan().named(), Clock(self.folder)
        unsigned = {name for name, _ in self.unsigned()}
        now, verdicts = self.standing(), self.verdicts()
        unclear = {f"?{one.place}": one.may_be for one in self.unclear()}
        steps = []
        for id, step in plan.items():
            how = "built" if id in now.built else "not built"
            said = verdicts.get(id)
            if id in now.older:
                how += " as it says now. An earlier version of it is built, so it is open again"
            if id in unclear:
                how = f"it may be {' or '.join(unclear[id])}, changed. Only you can say which"
            elif id in unsigned:
                how += ", waiting for you to approve it"
            elif id in now.again:
                how += f", check again: changed before it since then: {', '.join(now.again[id])}"
                if said and said.owner:
                    how += f". You said before that: {said.owner}"
            elif said and not said.owner:
                # The owner judges first. A verdict that is seen before can no longer be checked.
                how += ", waiting for you to judge it. The verifier's verdict is hidden until then"
            elif said:
                how += f", you said: {said.owner}. The verifier says: {said.state}"
                how += f"\n      Older tests: {said.older}" if said.older else ""
            steps.append((id, step.goal, how))
        judged = [one for id, one in verdicts.items() if one.owner and id not in now.again]
        passed = [one for one in judged if one.state == "done"]
        proven = sum(one.owner == "right" for one in passed)
        questions = tuple(self.questions())
        summary = Summary(
            len(plan), len(now.built), len(self.to_judge()),
            len(passed), proven, len(judged) - proven, len(questions), len(now.again),
        )  # fmt: skip
        return Status(
            tuple(steps),
            self.running(),
            self.button.pressed(),
            clock.today(clock.agent) / 60,
            clock.agent.whole / 60,
            clock.today(clock.checks) / 60,
            clock.checks.whole / 60,
            self._last.read_text() if self._last.exists() else "",
            questions,
            summary,
        )


def told(ended: Ended) -> str:
    """How a run ended, in plain words."""
    words: dict[str, str] = {
        "steps_done": "every step is built",
        "needs_owner": "it needs you",
        "stuck": "it is stuck on a step",
        "blocked": "a change was blocked by the charter",
        "finished": "finished",
        "no_better": "another try gave nothing better",
    }
    return words[ended.outcome] + (f":\n{ended.question}" if ended.question else "")
