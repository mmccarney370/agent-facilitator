"""What only the owner can move on in a build, in the same words for the terminal and the page."""

from __future__ import annotations

from textwrap import dedent, indent

from facilitator.core.build import Build, Verdict, told
from facilitator.core.coordinator import Ended, needs
from facilitator.policy.proposal import Proposal
from facilitator.verify.step import Step


def waits_for_the_owner(build: Build) -> bool:
    """Is there something that only the owner can move on?"""
    if build.questions() or (build.running() and (build.folder / "waits").exists()):
        return True
    return not build.running() and build.status().last == told(Ended("needs_owner"))


def still_needed(build: Build) -> list[str] | None:
    """What the last run stopped for and what is still open of it. None if it didn't stop for the
    owner. Empty if nothing of it is open."""
    last = build.status().last
    if not last.startswith(told(Ended("needs_owner"))) or build.running():
        return None
    answered = {needs(one) for one in build.answered()}
    return [line for line in last.splitlines()[1:] if line not in answered]


def let_go_on(build: Build) -> bool:
    """The owner lets a build go on that quiet mode keeps paused. False if none is waiting."""
    if not (build.folder / "waits").exists():
        return False
    (build.folder / "go-on").touch()
    return True


def changed_before(verdict: Verdict) -> str:
    """Why a step that was judged once comes up again. Empty if it doesn't."""
    if not verdict.again:
        return ""
    since = " and ".join(verdict.again)
    said = f"You said before that: {verdict.before}. " if verdict.before else ""
    return (
        f"{since} comes before this step in the plan, and changed after this step was built. {said}"
        "So its checks ran again, on the files as they are now. Please look once more."
    )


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
        f"The new rule, one of these:\n{_rules(plan[one.step]) if one.step in plan else ''}\n"
        f"The test as it would be:\n{new or '    (it would be removed)'}\n\n"
        "A yes covers this test only. The old version stays in the project's history."
    )
