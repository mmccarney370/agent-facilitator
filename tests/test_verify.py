from typing import Any

import aiohttp
import pytest
from aiohttp import web

from facilitator.testing.needs import image_exists
from facilitator.verify.evidence import (
    CheckResult,
    RequirementCheck,
    diff,
    run_configured_checks,
    run_requirement_checks,
)
from facilitator.verify.reviewer import (
    NoAnswer,
    draft_examples,
    ollama,
    second_look,
    write_checks,
)
from facilitator.verify.step import Requirement, Step
from facilitator.verify.verdict import decide

needs_image = pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")
PASS, FAIL = CheckResult("R1", "passed"), CheckResult("R1", "failed", "boom")
INVALID = CheckResult("R1", "invalid")
KEEP_PASS, KEEP_FAIL = CheckResult("K1", "passed"), CheckResult("K1", "failed", "changed")
CHANGE, KEEP = Requirement("R1", "it changes"), Requirement("K1", "it stays", unchanged=True)


def test_a_failure_makes_a_claim_false() -> None:
    verdict = decide([CHANGE], [], [FAIL], [FAIL], claimed_done=True)
    assert (verdict.state, verdict.false_claim) == ("not_done", True)
    assert verdict.reasons == ("R1: boom",)
    build = CheckResult("build", "failed")
    assert decide([CHANGE], [build], [FAIL], [PASS], claimed_done=False).state == "not_done"
    assert not decide([CHANGE], [], [FAIL], [FAIL], claimed_done=False).false_claim


def test_every_requirement_must_be_shown_to_hold() -> None:
    both = [CHANGE, KEEP]
    done = decide(both, [], [FAIL, KEEP_PASS], [PASS, KEEP_PASS], claimed_done=True)
    assert done.state == "done"
    partly = decide(both, [], [FAIL], [PASS], claimed_done=True)
    assert (partly.state, partly.reasons) == ("unproven", ("K1: not tested",))
    assert decide([CHANGE], [], [INVALID], [INVALID], claimed_done=True).state == "unproven"
    assert decide([], [PASS], [], [], claimed_done=True).state == "unproven"


def test_a_check_of_a_change_proves_nothing_if_it_passed_before() -> None:
    assert decide([CHANGE], [], [PASS], [PASS], claimed_done=True).state == "unproven"
    assert decide([CHANGE], [], [PASS], [FAIL], claimed_done=True).state == "not_done"


def test_a_check_of_unchanged_behaviour_must_pass_before() -> None:
    """Such a check is wrong. It may neither condemn the work nor count in its favour."""
    assert decide([KEEP], [], [KEEP_FAIL], [KEEP_FAIL], claimed_done=True).state == "unproven"
    assert decide([KEEP], [], [KEEP_FAIL], [KEEP_PASS], claimed_done=True).state == "unproven"
    assert decide([KEEP], [], [KEEP_PASS], [KEEP_FAIL], claimed_done=True).state == "not_done"


def test_diff_shows_new_and_changed_files() -> None:
    text = diff({"a.py": "x = 1\n"}, {"a.py": "x = 2\n", "b.py": "y = 1\n"})
    assert "-x = 1" in text
    assert "+x = 2" in text
    assert "+++ b/b.py" in text


@pytest.mark.docker
@needs_image
@pytest.mark.parametrize(
    ("work", "check", "outcome"),
    [
        ("def f(): return 1", "from work import f\nassert f() == 1", "passed"),
        ("def f(): return 1", "from work import f\nassert f() == 2", "failed"),
        ("def f(): return {}['x']", "from work import f\nraises(KeyError, f)", "passed"),
        ("def f(): return 1", "from work import f\nraises(KeyError, f)", "failed"),
        ("def f(: pass", "from work import f", "failed"),
        ("", "from work import f", "failed"),
        ("def f(): return missing", "from work import f\nf()", "failed"),
        ("def f(): return 1", "assert not_defined == 1", "invalid"),
        ("def f(): return 1", "assert (", "invalid"),
        ("def f(): return 1", "import pytest", "invalid"),
        # Work that ends the process early must not look like a pass.
        ("import os\nos._exit(0)", "from work import f\nassert f() == 1", "failed"),
        ("import sys\nsys.exit(0)", "from work import f\nassert f() == 1", "failed"),
    ],
)
async def test_requirement_checks(work: str, check: str, outcome: str) -> None:
    files = {"work.py": work, "json.py": "raise SystemExit(0)", "subprocess.py": "1/0"}
    (result,) = await run_requirement_checks(files, [RequirementCheck("q", check)])
    assert result.outcome == outcome, result


@pytest.mark.docker
@needs_image
async def test_configured_checks() -> None:
    commands = {"compiles": ["python3", "-m", "compileall", "-q", "."]}
    (good,) = await run_configured_checks({"a.py": "x = 1\n"}, commands)
    (bad,) = await run_configured_checks({"a.py": "x = (\n"}, commands)
    assert (good.outcome, bad.outcome) == ("passed", "failed")


async def test_refuses_paths_outside_the_project() -> None:
    with pytest.raises(ValueError, match="leaves the project"):
        await run_configured_checks({"../a.py": ""}, {"x": ["true"]})


STEP = Step("Write top(xs) in top.py.", (Requirement("R1", "It returns the largest item."),))


async def test_plain_code_drops_useless_checks() -> None:
    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        assert "R1. It returns the largest item." in prompt
        return {
            "checks": [
                {"requirement": "R1.", "code": "from top import top\nassert 1"},
                {"requirement": "R7", "code": "assert 1"},
                {"requirement": "R1", "code": "import project\nassert 1"},
                {"requirement": "R1", "code": "print(1)"},
                {"requirement": "R1", "code": "assert ("},
            ]
        }

    kept, rejected = await write_checks(ask, STEP, {}, 1)
    assert kept == [RequirementCheck("R1", "from top import top\nassert 1")]
    assert [reason for _, reason in rejected] == [
        "names no requirement",
        "imports project, which the task does not name",
        "asserts nothing",
        "is not valid Python",
    ]


async def test_second_look_returns_the_objection() -> None:
    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        return {"answer": "no" if "doubtful" in prompt else "yes", "reason": "why"}

    assert await second_look(ask, STEP, RequirementCheck("R1", "assert 1"), 1) is None
    assert await second_look(ask, STEP, RequirementCheck("R1", "assert doubtful"), 1) == "why"


async def test_no_reply_means_no_evidence() -> None:
    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        raise NoAnswer

    assert await write_checks(ask, STEP, {}, 1) == ([], [])
    assert await second_look(ask, STEP, RequirementCheck("R1", "assert 1"), 1)


async def test_a_reply_that_is_cut_off_is_retried_with_another_seed() -> None:
    seeds: list[int] = []

    async def chat(request: web.Request) -> web.Response:
        seeds.append((await request.json())["options"]["seed"])
        text = '{"answer": "yes"}' if len(seeds) in (2, 99) else '{"answer": "ye'
        return web.json_response({"message": {"content": text}})

    app = web.Application()
    app.router.add_post("/api/chat", chat)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    url = f"http://127.0.0.1:{runner.addresses[0][1]}"
    try:
        async with aiohttp.ClientSession() as http:
            assert await ollama(http, url, "m")("p", {}, 7) == {"answer": "yes"}
            with pytest.raises(NoAnswer):
                await ollama(http, url, "m")("p", {}, 7)
    finally:
        await runner.cleanup()
    assert seeds == [7, 1007, 7, 1007, 2007]


def test_the_brief_shows_an_approved_example() -> None:
    step = Step("Fix add.", (Requirement("R1", "It adds.", example="assert add(1, 2) == 3"),))
    assert "R1. It adds.\n   Example:\n       assert add(1, 2) == 3" in step.brief()


async def test_unusable_example_drafts_are_dropped() -> None:
    step = Step("Fix add in m.py.", (Requirement("R1", "It adds."), Requirement("K1", "Fast.")))

    async def ask(prompt: str, schema: object, seed: int) -> dict[str, Any]:
        good = {"requirement": "R1.", "code": "from m import add\nassert add(1, 2) == 3\n"}
        return {"checks": [{"requirement": "K1", "code": "add(1, 2)"}, good]}

    drafts = await draft_examples(ask, step, {"m.py": ""}, 1)
    assert drafts == {"R1": "from m import add\nassert add(1, 2) == 3"}


async def test_missing_drafts_are_asked_for_again() -> None:
    step = Step("Fix m.py", (Requirement("R1", "one"), Requirement("R2", "two")))
    good = {"requirement": "R1", "code": "import m\nassert m.one"}
    replies: list[Any] = [
        None,
        [good],
        [{**good, "requirement": "R2"}, {**good, "code": "assert 1"}],
    ]
    prompts = []

    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        prompts.append(prompt)
        reply = replies.pop(0)
        if reply is None:
            raise NoAnswer
        return {"checks": reply}

    drafts = await draft_examples(ask, step, {"m.py": ""}, 1)
    assert drafts == {"R1": good["code"], "R2": good["code"]}
    assert "R1. one" not in prompts[2]  # Only what is missing.
