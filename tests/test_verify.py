import shutil
import subprocess
from typing import Any

import aiohttp
import pytest
from aiohttp import web

from facilitator.verify.evidence import (
    CheckResult,
    RequirementCheck,
    diff,
    run_configured_checks,
    run_requirement_checks,
)
from facilitator.verify.reviewer import NoAnswer, ollama, write_checks
from facilitator.verify.verdict import decide
from facilitator.workspace.sandbox import IMAGE


def _image_exists() -> bool:
    if shutil.which("docker") is None:
        return False
    return (
        subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0
    )


needs_image = pytest.mark.skipif(not _image_exists(), reason="needs Docker and the sandbox image")
PASS, FAIL = CheckResult("a", "passed"), CheckResult("b", "failed", "boom")
INVALID = CheckResult("c", "invalid")


def test_a_failure_makes_a_claim_false() -> None:
    verdict = decide([PASS], [PASS, FAIL], claimed_done=True)
    assert (verdict.state, verdict.false_claim, verdict.reasons) == ("not_done", True, ("b: boom",))
    assert not decide([FAIL], [], claimed_done=False).false_claim


def test_a_claim_is_never_enough() -> None:
    """Only a passing check of a requirement can prove a step done."""
    assert decide([PASS], [], claimed_done=True).state == "unproven"
    assert decide([PASS], [INVALID], claimed_done=True).state == "unproven"
    assert decide([PASS], [PASS, INVALID], claimed_done=False).state == "done"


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


async def test_proposed_checks_must_quote_the_brief_and_survive_a_second_look() -> None:
    prompts: list[str] = []

    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        prompts.append(prompt)
        if "checks" in schema["properties"]:
            return {
                "checks": [
                    {"quote": "returns  the largest", "code": "from top import top\nassert 1"},
                    {"quote": "runs in linear time", "code": "assert 1"},
                    {"quote": "the largest item", "code": "import project\nassert 1"},
                    {"quote": "the largest item", "code": "print(1)"},
                    {"quote": "the largest item", "code": "assert ("},
                    {"quote": "the largest item", "code": "assert doubtful"},
                ]
            }
        return {"answer": "no" if "doubtful" in prompt else "yes", "reason": "why"}

    kept, rejected = await write_checks(ask, "In top.py, top(xs) returns\nthe largest item.", {}, 1)
    assert [check.code for check in kept] == ["from top import top\nassert 1"]
    assert [reason for _, reason in rejected] == [
        "does not quote the brief",
        "imports project, which the task does not name",
        "asserts nothing",
        "is not valid Python",
        "why",
    ]
    assert len(prompts) == 3  # Plain code rejects the others without asking the model.


async def test_no_reply_means_no_checks() -> None:
    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        raise NoAnswer

    assert await write_checks(ask, "a brief", {}, 1) == ([], [])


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
