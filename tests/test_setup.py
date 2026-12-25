import json
import re
import threading
import tomllib
from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from typing import Any, Literal

import pytest

from facilitator import cli
from facilitator.core import fingerprint, modes, providers
from facilitator.core import setup as s
from facilitator.verify import reviewer, rules, second

GIB = 2**30
# What the server says about a real model, without what plays no part. Its card use was measured.
GEMMA = {
    "general.architecture": "gemma4", "gemma4.block_count": 48,
    "gemma4.context_length": 262144, "gemma4.embedding_length": 3840,
    "gemma4.attention.head_count": 16,
    "gemma4.attention.head_count_kv": [8, 8, 8, 8, 8, 1] * 8,
    "gemma4.attention.key_length": 512, "gemma4.attention.value_length": 512,
    "gemma4.attention.key_length_swa": 256, "gemma4.attention.value_length_swa": 256,
    "gemma4.attention.sliding_window": 1024,
    "gemma4.attention.sliding_window_pattern": [True, True, True, True, True, False] * 8,
}  # fmt: skip
TAGS = {"models": [{"name": "small:9b", "size": 6 * GIB, "digest": "abc123def4567890"}]}
OPENAI = {"data": [{"id": "served-model"}]}


def serve(reply: object, path: str, posts: dict[str, object] | None = None) -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = json.dumps(reply).encode() if self.path == path else b"{}"
            self.send_response(200 if self.path == path else 404)
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            found = (posts or {}).get(self.path)
            self.send_response(404 if found is None else 200)
            self.end_headers()
            self.wfile.write(json.dumps(found).encode())

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def ollama() -> Iterator[str]:
    yield from serve(TAGS, "/api/tags")


@pytest.fixture
def openai() -> Iterator[str]:
    yield from serve(OPENAI, "/v1/models")


@pytest.fixture(autouse=True)
def alone(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """No real server, process or setting of this machine takes part."""
    monkeypatch.setattr(s, "SERVERS", ())
    monkeypatch.setattr(s, "running", list)
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(providers, "PROVIDERS", ())  # And no provider is ever asked.


def test_a_server_is_contacted_only_when_named(ollama: str, openai: str) -> None:
    assert s.servers() == ((), ())
    answered, models = s.servers([ollama, openai, "127.0.0.1:1"])
    assert answered == (ollama, openai)
    assert [(m.name, m.key) for m in models] == [
        ("small:9b", "small:9b@abc123def456"),
        ("served-model", "served-model"),
    ]


@pytest.mark.parametrize(
    "said",
    [
        {"name": "gpt-oss:120b-cloud", "size": 384}, {"name": "gemma4:cloud", "size": 6 * GIB},
        {"name": "Big-Cloud", "size": 6 * GIB}, {"name": "x-cloud:latest", "size": 6 * GIB},
        {"name": "mine:9b", "size": 6 * GIB, "remote_host": "https://ollama.com:443"},
        {"name": "mine:9b", "size": 6 * GIB, "remote_model": "gpt-oss:120b"},
        {"name": "mine:9b", "size": 384},
    ],
)  # fmt: skip
def test_a_cloud_model_behind_a_local_address_is_a_cloud_model(
    said: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    for address in serve({"models": [said, *TAGS["models"]]}, "/api/tags"):
        monkeypatch.setattr(s, "running", lambda at=address: [("Ollama", at)])
        monkeypatch.setattr(s, "agents", tuple)
        assert [(m.name, m.cloud) for m in s.servers()[1]] == [
            (said["name"], True), ("small:9b", False),
        ]  # fmt: skip
        assert [m.name for m in s.find().models] == ["small:9b"]
        found = s.find(cloud=True).models
        assert [m.name for m in found] == [said["name"], "small:9b"]
        with pytest.raises(ValueError, match="only that is allowed"):
            cli._local(found[0].key, found)
        assert s.answers(found[0]) == ""  # Never asked.


def test_other_local_servers_are_judged_by_the_name(monkeypatch: pytest.MonkeyPatch) -> None:
    for address in serve({"data": [{"id": "a-cloud"}, {"id": "cloudy"}]}, "/v1/models"):
        monkeypatch.setattr(s, "running", lambda at=address: [("llama.cpp", at)])
        assert [(m.name, m.cloud) for m in s.servers()[1]] == [("a-cloud", True), ("cloudy", False)]


def test_a_server_found_running_is_asked(monkeypatch: pytest.MonkeyPatch, ollama: str) -> None:
    monkeypatch.setattr(s, "running", lambda: [("Ollama", ollama)])
    assert [m.where for m in s.servers()[1]] == [f"Ollama at {ollama}"]


@pytest.mark.parametrize(
    ("host", "default", "address"),
    [
        ("", "11434", "127.0.0.1:11434"),
        ("0.0.0.0:11435", "11434", "127.0.0.1:11435"),
        ("http://localhost:8080/", "", "127.0.0.1:8080"),
        ("box.lan", "11434", "box.lan:11434"),
    ],
)
def test_addresses_are_written_one_way(host: str, default: str, address: str) -> None:
    assert s._address(host, default) == address


def test_no_name_of_a_cloud_model_is_written_in_the_code(monkeypatch: pytest.MonkeyPatch) -> None:
    """A fixed name looks current for ever. Only the price table may name models, with its date."""
    monkeypatch.setattr(s, "agents", tuple)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "set")
    assert not s.find(cloud=True).models
    for module in (s, providers, cli):
        text = Path(str(module.__file__)).read_text().lower()
        assert not re.findall(
            r"claude-(?:opus|sonnet|haiku|fable|\d)|\b(?:gpt|gemini|grok)-?\d", text
        )


@pytest.mark.parametrize(
    ("entry", "why"),
    [
        (s.Agent("claude", "Claude Code", "/bin/claude", "2"), ""),
        (s.Agent("codex", "Codex", "/bin/codex", "2"), ""),
        (s.Agent("qwen", "Qwen Code", "/bin/qwen", "1"), "cannot run this agent yet"),
        (s.Model("a", "Ollama", address="127.0.0.1:11434", api="ollama"), ""),
        (s.Model("a", "Ollama", address="localhost:9", api="ollama"), ""),
        (s.Model("a", "llama.cpp", address="127.0.0.1:8080", api="openai"), "that Ollama serves"),
        (s.Model("a", "Ollama", address="box.lan:11434", api="ollama"), "on this machine"),
        (s.Model("a", "Ollama", address="127.0.0.1:11434", api="ollama", cloud=True), "cloud"),
        (s.Model("a", "Ollama"), "that Ollama serves"),
    ],
)
def test_the_list_says_of_each_entry_whether_a_build_can_use_it(
    entry: s.Agent | s.Model, why: str
) -> None:
    assert (why in s.why_not(entry)) if why else not s.why_not(entry)
    if isinstance(entry, s.Model):
        # The start refuses for the same reason, so the two cannot disagree.
        if why:
            with pytest.raises(ValueError, match=why):
                cli._local(entry.key, [entry])
        else:
            assert cli._local(entry.key, [entry]) == entry
    if isinstance(entry, s.Agent):
        found = replace(FOUND, agents=(entry,))
    else:
        found = replace(FOUND, agents=FOUND.agents[:1], models=(entry,))
    found = replace(found, hardware=s.Hardware((), 0, 0))  # Its memory is another matter.
    text = cli.report(found, [])
    assert ("A build cannot use it" in text) == bool(why)


def test_only_what_a_build_can_use_is_offered(capsys: pytest.CaptureFixture[str]) -> None:
    lost = replace(
        FOUND,
        agents=(*FOUND.agents, s.Agent("goose", "Goose", "/bin/goose", "3")),
        models=(
            *FOUND.models,
            s.Model("served", "LM Studio", address="127.0.0.1:1234", api="openai"),
        ),
    )
    cli.choose(lost, [], answers("1", "1", "1", "1"), allow_cloud=False)
    offered = capsys.readouterr().out
    assert "Claude Code" in offered and "small:9b" in offered
    assert "Goose" not in offered and "Qwen" not in offered and "served" not in offered
    with pytest.raises(SystemExit, match="It can run: Claude Code, Codex"):
        cli.choose(replace(FOUND, agents=FOUND.agents[2:]), [], answers(), allow_cloud=False)


def test_what_ollama_says_about_a_model_is_shown_and_nothing_is_guessed() -> None:
    tags = {"models": [TAGS["models"][0] | {"details": {"quantization_level": "Q4_K_M"}}]}
    shown = {
        "model_info": {"general.architecture": "x", "x.context_length": 65536, "x.other": 1},
        "capabilities": ["tools", "completion"],
    }
    for address in serve(tags, "/api/tags", posts={"/api/show": shown}):
        (model,) = s.servers([address])[1]
        assert (model.context, model.made, model.can) == (65536, "Q4_K_M", ("completion", "tools"))
        text = cli.report(replace(FOUND, models=(model,)), [])
        assert "made for up to 65,536 tokens of context; Q4_K_M; can: completion, tools" in text
    told = {"model_info": GEMMA, "parameters": "temperature    1\nnum_ctx    8192"}
    for address in serve(TAGS, "/api/tags", posts={"/api/show": told}):
        (model,) = s.servers([address])[1]
        assert (model.per_token, model.always) == s._context_memory(GEMMA)
        assert model.given == 8192 and model.needs() == model.needs(8192)
    for address in serve(TAGS, "/api/tags"):  # A server that does not say.
        (model,) = s.servers([address])[1]
        assert (model.context, model.made, model.can) == (0, "", ())
        assert "tokens of context" not in cli.report(replace(FOUND, models=(model,)), [])


def test_the_list_names_the_agents_version_inside_the_container() -> None:
    assert set(s.pinned()) == {"claude", "codex"}
    text = cli.report(FOUND, [])
    assert s.pinned()["claude"].startswith("claude-agent-acp ")
    assert f"Our container runs its own copy ({s.pinned()['claude']})" in text


def needing(gib: float, name: str = "m", context: int = 1024) -> s.Model:
    """A model that takes so much with its longest context, half of it for the context."""
    half = int(gib * GIB) // 2
    room = s.TO_WORK * 2**20
    return s.Model(name, "x", half - room, name, context=context, per_token=half // context)


@pytest.mark.parametrize(
    ("size", "fit"),
    [(6, "fits in GPU memory free now"), (10, "fits in GPU memory once it is free"),
     (20, "partly in RAM, slower"), (90, "too large for free memory")],
)  # fmt: skip
def test_the_fit_is_judged_from_memory(size: int, fit: str) -> None:
    hardware = s.Hardware((("GPU", 12 * 1024, 8 * 1024),), 64 * 1024, 40 * 1024)
    assert hardware.fit(needing(size)) == fit
    assert "nobody can tell" in hardware.fit(s.Model("m", "x", size * GIB))


def test_the_context_is_counted_as_it_was_measured_on_a_real_card() -> None:
    per_token, always = s._context_memory(GEMMA)
    size = int(7.47 * GIB)
    model = s.Model("gemma", "x", size, context=262144, per_token=per_token, always=always)
    needs = model.needs(65536)
    assert needs is not None and 9704 <= needs <= 9704 * 1.1  # Rather too much than too little.
    longest = model.needs()
    assert longest == model.needs(262144) == model.needs(10**7)
    assert longest is not None and longest - needs == 3 * 1024  # Four times the context.
    assert replace(model, given=65536).needs() == needs


def test_what_a_model_does_not_say_makes_it_larger_or_unknown_but_never_smaller() -> None:
    known = s._context_memory(GEMMA)[0]
    for gone in ("sliding_window", "sliding_window_pattern"):
        less = {k: v for k, v in GEMMA.items() if k != f"gemma4.attention.{gone}"}
        assert s._context_memory(less)[0] > known
    for gone in ("general.architecture", "gemma4.block_count"):
        assert s._context_memory({k: v for k, v in GEMMA.items() if k != gone}) == (0, 0)
    for key, wrong in (("block_count", "48"), ("block_count", 47), ("attention.key_length", "x")):
        assert s._context_memory(GEMMA | {f"gemma4.{key}": wrong}) == (0, 0)
    plain = {
        "general.architecture": "a", "a.block_count": 2, "a.embedding_length": 64,
        "a.attention.head_count": 4,
    }  # fmt: skip
    assert s._context_memory(plain) == (2 * 2 * 4 * (16 + 16), 0)
    mixed = plain | {"a.attention.recurrent_layers": [True, False]}
    assert s._context_memory(mixed) == (2 * 4 * (16 + 16), 0)
    assert s._context_memory({k: v for k, v in plain.items() if "head" not in k}) == (0, 0)


@pytest.mark.parametrize(
    ("size", "free", "ever", "now"),
    [
        (9, 40, "", ""), (40, 60, "", ""),  # On the card, and partly in memory.
        (44, 60, "too large for this machine", "too large for this machine"),
        (40, 25, "", "not enough free memory"),  # The owner's own work needs it at the moment.
    ],
)  # fmt: skip
def test_models_may_not_overload_the_machine(size: int, free: int, ever: str, now: str) -> None:
    hardware = s.Hardware((("GPU", 12 * 1024, 11 * 1024),), 64 * 1024, free * 1024)
    pair = (needing(size / 2, "a"), 0), (needing(size / 2, "b"), 0)
    for asked in (((needing(size), 0),), pair):  # Two that are loaded together count together.
        said = hardware.too_much(*asked), hardware.too_much(*asked, now=True)
        for heard, why in zip(said, (ever, now), strict=True):
            assert why in heard if why else not heard
    assert not s.Hardware((), 0, 0).too_much(*pair)  # Nothing is known, so nothing is claimed.


def test_a_longer_context_can_be_too_much() -> None:
    hardware = s.Hardware((("GPU", 12 * 1024, 11 * 1024),), 64 * 1024, 60 * 1024)
    model = needing(60, context=2**20)
    assert "too large" in hardware.too_much((model, 0))
    assert not hardware.too_much((model, 2**16))


def test_setup_does_not_offer_a_model_that_would_overload_the_machine(
    capsys: pytest.CaptureFixture[str],
) -> None:
    small, huge, silent = (
        replace(one, name=name, address="127.0.0.1:11434", api="ollama")
        for one, name in (
            (needing(8), "small:9b"), (needing(60), "huge:95b"),
            (replace(needing(8), per_token=0), "silent:9b"),
        )
    )  # fmt: skip
    found = replace(
        FOUND, models=(small, huge, silent),
        hardware=s.Hardware((("GPU", 12 * 1024, 12 * 1024),), 64 * 1024, 60 * 1024),
    )  # fmt: skip
    listed = " ".join(cli.report(found, []).split())
    assert "A build cannot use it: it is too large for this machine: it needs about 60" in listed
    assert "A build cannot use it: the server does not say enough about silent:9b" in listed
    cli.choose(found, [], answers("1", "1", "1", "1"), allow_cloud=False)
    offered = capsys.readouterr().out
    assert "small:9b" in offered and "huge:95b" not in offered and "silent:9b" not in offered


HERE = "machine-1"


def card(**changes: Any) -> s.Scorecard:
    passing = s.Scorecard(
        "small:9b@abc123def456", "reviewer", "suite-1", HERE, s.Serving().now(), "2026-12-01",
        wrong=20, caught=10, missed=1, correct=20, rejected=2, passed_correct=10,
        sealed_wrong=59, sealed_missed=0,
    )  # fmt: skip
    return replace(passing, **changes)


@pytest.mark.parametrize(
    ("counts", "passed"),
    [
        ({}, True),
        ({"missed": 2}, False),
        ({"caught": 9}, False),
        ({"rejected": 3}, False),
        ({"passed_correct": 9}, False),
        ({"wrong": 19, "missed": 0}, False),  # Too few to tell.
    ],
)
def test_a_scorecard_passes_only_the_whole_bar(counts: dict[str, int], passed: bool) -> None:
    assert card(**counts).passed is passed


MODEL = s.Model("small:9b", "x", digest="abc123def4567890")


def stands(*cards: s.Scorecard, model: s.Model = MODEL, role: str = "reviewer") -> str:
    return s.standing(model, role, cards, s.Serving(), HERE)


def test_cards_are_read_back_and_old_or_broken_ones_are_dropped(tmp_path: Path) -> None:
    folder = tmp_path / "cards"
    folder.mkdir()
    data = card().__dict__ | {"serving": card().serving.__dict__}
    (folder / "good.json").write_text(json.dumps(data))
    (folder / "old.json").write_text(json.dumps({k: v for k, v in data.items() if k != "machine"}))
    (folder / "broken.json").write_text("{")
    assert s.scorecards(folder) == (card(),)
    assert stands(*s.scorecards(folder)) == "passed"
    assert stands(*s.scorecards(folder), role="proofreader") == "no scorecard"


def test_a_card_counts_only_for_the_same_build_of_the_model() -> None:
    assert stands(card(), model=s.Model("small:9b", "x", digest="ffff")) == "no scorecard"
    # A card under the bare name does not cover a model whose server gives a digest.
    assert stands(card(model="small:9b")) == "no scorecard"
    # Where the server gives no digest, the name is all there is.
    assert stands(card(model="served"), model=s.Model("served", "x")) == "passed"


@pytest.mark.parametrize(
    "change",
    [
        {"machine": "machine-2"},
        {"serving": s.Serving(thinking=False).now()},
        {"serving": s.Serving(context=8192).now()},
        {"serving": s.Serving(samples=3).now()},
    ],
)
def test_another_machine_or_setting_has_no_scorecard(change: dict[str, object]) -> None:
    assert stands(card(**change)) == "no scorecard"


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"prompt": "older"}, "the prompts have changed"),
        ({"checking": "older"}, "the code that judges the answers has changed"),
        ({"prompt": "older", "checking": "older"}, "the prompts and the code that judges"),
        ({"checking": ""}, "the code that judges the answers has changed"),  # Before it was kept.
    ],
)
def test_it_says_which_change_makes_a_new_test_necessary(change: dict[str, Any], why: str) -> None:
    old = card(serving=replace(s.Serving().now(), **change))
    assert why in stands(old) and "needs a new test" in stands(old)
    assert stands(old, card(date="2026-12-02")) == stands(card())


def test_only_the_latest_card_counts() -> None:
    old_pass, new_fail = card(date="2026-11-01"), card(date="2026-12-01", missed=5)
    assert stands(old_pass, new_fail) == "scorecard, not passed"
    assert stands(new_fail, card(date="2026-12-02")) == "passed"


def test_a_pass_must_be_confirmed_on_the_sealed_set_before_shadow_mode_ends() -> None:
    assert stands(card(sealed_wrong=58)) == "passed, not yet confirmed on the sealed set"
    assert s.choice(MODEL, "reviewer", [card(sealed_wrong=58)], HERE).shadow
    assert not s.choice(MODEL, "reviewer", [card()], HERE).shadow


def test_two_projects_with_one_name_keep_their_own_settings(tmp_path: Path) -> None:
    one, two = tmp_path / "a" / "app", tmp_path / "b" / "app"
    assert s.config_path(one) != s.config_path(two)
    assert s.config_path(one) == s.config_path(tmp_path / "a" / ".." / "a" / "app")


def test_the_standing_is_worked_out_again_when_a_session_starts(tmp_path: Path) -> None:
    chosen = s.Setup(
        "claude", "", "simple", {"reviewer": s.choice(MODEL, "reviewer", [card()], HERE)}
    )
    path = tmp_path / "config.toml"
    s.save(chosen, path)
    config = s.load(path)
    assert not s.recheck(config, [MODEL], [card()], HERE)["reviewer"].shadow
    # A newer failing card, the model gone, a new build, or another machine: shadow mode.
    assert s.recheck(config, [MODEL], [card(), card(date="2026-12-09", missed=9)], HERE)[
        "reviewer"
    ].shadow
    assert s.recheck(config, [], [card()], HERE)["reviewer"].shadow
    assert s.recheck(config, [s.Model("small:9b", "x", digest="new")], [card()], HERE)[
        "reviewer"
    ].shadow
    assert s.recheck(config, [MODEL], [card()], "machine-2")["reviewer"].shadow


PROMPTS = [
    (module, name)
    for module in (reviewer, rules, second)
    for name, value in vars(module).items()
    if name.isupper() and isinstance(value, str) and "{" in value
]


@pytest.mark.parametrize(("module", "name"), PROMPTS, ids=[name for _, name in PROMPTS])
def test_editing_any_prompt_puts_a_trusted_role_back_in_shadow_mode(
    module: ModuleType, name: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    passed = card()
    path = tmp_path / "config.toml"
    chosen = s.choice(MODEL, "reviewer", [passed], HERE)
    s.save(s.Setup("claude", "", "simple", {"reviewer": chosen}), path)
    assert not s.recheck(s.load(path), [MODEL], [passed], HERE)["reviewer"].shadow
    monkeypatch.setattr(module, name, getattr(module, name) + " Be brief.")
    assert s.recheck(s.load(path), [MODEL], [passed], HERE)["reviewer"].shadow


HOME = "127.0.0.1:11434"
FOUND = s.Found(
    (
        s.Agent("claude", "Claude Code", "/bin/claude", "2.1"),
        s.Agent("codex", "Codex", "/bin/codex", "1"),
        s.Agent("qwen", "Qwen Code", "/bin/qwen", "1"),
    ),
    (
        s.Model(
            "small:9b",
            "Ollama",
            6 * GIB,
            "abc123def4567890",
            address=HOME,
            api="ollama",
            given=2**15,
            per_token=2**15,
        ),
        s.Model(
            "big:30b",
            "Ollama",
            20 * GIB,
            address=HOME,
            api="ollama",
            given=2**15,
            per_token=2**15,
        ),
    ),
    s.Hardware((("GPU", 12 * 1024, 12 * 1024),), 64 * 1024, 40 * 1024),
)


def answers(*given: str) -> cli.Ask:
    left = list(given)
    return lambda _prompt: left.pop(0)


def test_simple_mode_gives_every_role_one_model_in_shadow_mode_until_it_passes() -> None:
    chosen = cli.choose(FOUND, [card()], answers("2", "", "1", "1"), allow_cloud=False, here=HERE)
    assert (chosen.agent, chosen.agent_model, chosen.mode) == ("codex", "", "simple")
    assert {role: (c.model, c.shadow) for role, c in chosen.roles.items()} == {
        "check_writer": ("small:9b@abc123def456", True),
        "reviewer": ("small:9b@abc123def456", False),
        "proofreader": ("small:9b@abc123def456", True),
    }


def test_advanced_mode_sets_each_role_and_asks_again_after_a_bad_answer() -> None:
    chosen = cli.choose(FOUND, [], answers("1", "3", "2", "9", "1", "2", "2"), allow_cloud=False)
    assert chosen.agent_model == "big:30b"
    assert {role: c.model for role, c in chosen.roles.items()} == {
        "check_writer": "small:9b@abc123def456",
        "reviewer": "big:30b",
        "proofreader": "big:30b",
    }
    assert all(c.shadow for c in chosen.roles.values())


def test_the_choice_is_saved_where_the_project_is_not_touched(tmp_path: Path) -> None:
    project = tmp_path / "shop"
    chosen = cli.choose(
        FOUND, [], answers("1", "1", "", "1", "2"), allow_cloud=True, project=str(project)
    )
    project.mkdir()
    path = s.config_path(project)
    s.save(chosen, path)
    assert not any(project.iterdir())
    saved = tomllib.loads(path.read_text())
    assert saved["agent"] == {"program": "claude", "model": ""}
    assert saved["models"] == {"mode": "simple", "allow_cloud": True, "cost": "free only"}
    assert saved["project"] == str(project)
    assert saved["roles"]["proofreader"]["model"] == "big:30b"
    assert saved["roles"]["proofreader"]["shadow"] is True
    assert saved["roles"]["proofreader"]["serving"]["prompt"] == fingerprint.prompts()
    assert saved["roles"]["proofreader"]["serving"]["checking"] == fingerprint.checking()


def test_the_list_shows_hardware_agents_and_models() -> None:
    text = cli.report(FOUND, [])
    for expected in (
        "GPU: GPU, 12.0 GiB",
        "Qwen Code (qwen): 1\n      A build cannot use it: our container cannot run this agent",
        "big:30b  [Ollama]  partly in RAM, slower\n      A build can use it.",
    ):
        assert expected in text


def test_setup_saves_the_project_choice_and_cloud_stays_allowed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(s, "find", lambda **kw: FOUND)
    monkeypatch.setattr("builtins.input", answers("1", "1", "3", "1", "1", "1", "1", "", "1", "1"))
    assert cli.main(["setup", str(tmp_path), "--allow-cloud", "--no-check"]) == 0
    said = capsys.readouterr().out
    assert "What a build may use: best quality." in said
    # All three were shown side by side, with what each costs and what is known of its quality.
    for mode in modes.MODES:
        assert all(line in said for line in modes.TOLD[mode])
    # The next time, Enter keeps what was chosen, and the permission for the cloud stays.
    assert cli.main(["setup", str(tmp_path), "--no-check"]) == 0
    assert modes.of(s.load(s.config_path(tmp_path))) == "best quality"
    assert "Shadow mode only for: check writer, proofreader, reviewer" in capsys.readouterr().out
    seen: list[dict[str, object]] = []

    def find(**kw: object) -> s.Found:
        seen.append(kw)
        return FOUND

    monkeypatch.setattr(s, "find", find)
    assert cli.main(["setup", str(tmp_path), "--list"]) == 0
    assert seen == [{"named": [], "cloud": True}]


def test_cloud_allowed_for_one_project_is_not_allowed_for_another(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen: list[object] = []

    def find(**kw: object) -> s.Found:
        seen.append(kw["cloud"])
        return FOUND

    monkeypatch.setattr(s, "find", find)
    monkeypatch.setattr("builtins.input", answers("1", "1", "", "1", "1"))
    one, two = tmp_path / "a" / "app", tmp_path / "b" / "app"
    one.mkdir(parents=True)
    two.mkdir(parents=True)
    assert cli.main(["setup", str(one), "--allow-cloud", "--no-check"]) == 0
    assert cli.main(["setup", str(two), "--list"]) == 0
    assert cli.main(["setup", str(one), "--list"]) == 0
    assert seen == [True, False, True]


@pytest.fixture
def generate() -> Iterator[str]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            text = {"good": "ready", "empty": ""}.get(body["model"])
            reply = {"response": text} if self.path == "/api/generate" else {
                "choices": [{"message": {"content": text}}]
            }  # fmt: skip
            self.send_response(200 if text is not None else 404)
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.mark.parametrize("api", ["ollama", "openai"])
def test_a_chosen_model_must_answer(generate: str, api: Literal["ollama", "openai"]) -> None:

    def ask(name: str) -> str:
        return s.answers(s.Model(name, "x", address=generate, api=api), seconds=5)

    assert ask("good") == ""
    assert "empty answer" in ask("empty")
    assert "did not answer" in ask("missing")
    assert s.answers(s.Model("claude-x", "cloud", cloud=True)) == ""  # Never paid for.


def test_nothing_is_saved_when_a_chosen_model_does_not_answer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, generate: str
) -> None:
    silent = replace(FOUND.models[0], name="missing", address=generate)
    found = s.Found(FOUND.agents, (silent,), FOUND.hardware)
    monkeypatch.setattr(s, "find", lambda **kw: found)
    monkeypatch.setattr("builtins.input", answers("1", "1", "1", "1"))
    assert cli.main(["setup", str(tmp_path)]) == 1
    assert not s.config_path(tmp_path).exists()
