"""The lists of cloud models come from the providers, and a key only ever goes to its own one."""

import json
import threading
from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from facilitator import cli
from facilitator.core import providers as p
from facilitator.core import setup as s
from facilitator.workspace.spending import PRICES

KEY = SecretStr("sk-made-up-0123456789")
PRICED = next(iter(PRICES))
SAID: dict[str, Any] = {
    "Anthropic": {
        "data": [
            {"id": PRICED, "max_input_tokens": 1_000_000, "max_tokens": 128_000},
            {"id": "newer-than-our-prices", "max_input_tokens": 1_000_000, "max_tokens": None},
        ]
    },
    "OpenAI": {"data": [{"id": "a", "owned_by": "x"}, {"id": "b", "shutdown_date": "2027-01-01"}]},
    "Google": {"models": [{"name": "models/g", "inputTokenLimit": 9, "outputTokenLimit": 3}]},
    "OpenRouter": {
        "data": [
            {
                "id": "x/y",
                "context_length": 7,
                "pricing": {"prompt": "0.000002", "completion": "0"},
            },
            {"id": "x/auto", "pricing": {"prompt": "-1", "completion": "-1"}},
            {"id": "x/odd", "pricing": None},
        ]
    },
}


class Server:
    def __init__(self, reply: object, status: int = 200, location: str = "") -> None:
        seen = self.seen = list[dict[str, str]]()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                seen.append({name.lower(): value for name, value in self.headers.items()})
                self.send_response(status)
                if location:
                    self.send_header("Location", location)
                self.end_headers()
                self.wfile.write(json.dumps(reply).encode())

            def log_message(self, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1/models"


@pytest.fixture
def serve() -> Iterator[Any]:
    started: list[Server] = []

    def start(*args: Any, **kwargs: Any) -> Server:
        started.append(Server(*args, **kwargs))
        return started[-1]

    yield start
    for one in started:
        one.server.shutdown()


def named(name: str) -> p.Provider:
    return next(one for one in p.PROVIDERS if one.name == name)


def test_each_provider_is_read_in_its_own_form(serve: Any, tmp_path: Path) -> None:
    found = {}
    for name, said in SAID.items():
        server = serve(said)
        listing = p.ask(replace(named(name), url=server.url), KEY, tmp_path)
        assert listing.fresh and not listing.problem
        found[name] = listing.offers
        header = named(name).header.lower()
        assert server.seen[0][header] == named(name).prefix + KEY.get_secret_value()
    price = PRICES[PRICED]
    assert found["Anthropic"] == (
        p.Offer("Anthropic", PRICED, 1_000_000, 128_000, (price[0], price[2])),
        p.Offer("Anthropic", "newer-than-our-prices", 1_000_000),
    )
    assert found["OpenAI"] == (p.Offer("OpenAI", "a"), p.Offer("OpenAI", "b", ends="2027-01-01"))
    assert found["Google"] == (p.Offer("Google", "g", 9, 3),)
    assert found["OpenRouter"] == (
        p.Offer("OpenRouter", "x/y", 7, 0, (2.0, 0.0)),
        p.Offer("OpenRouter", "x/auto"),
        p.Offer("OpenRouter", "x/odd"),
    )


def test_only_a_fresh_list_with_a_known_price_can_be_used(serve: Any, tmp_path: Path) -> None:
    one = replace(named("Anthropic"), url=serve(SAID["Anthropic"]).url)
    fresh = p.ask(one, KEY, tmp_path)
    assert [p.why_not(offer, fresh) for offer in fresh.offers] == [
        "",
        "its price is not known to the tool, so it is refused",
    ]
    text = cli.cloud_report([fresh])
    assert f"facilitator start --paid {PRICED} --limit DOLLARS" in text
    assert "newer-than-our-prices: price not known" in text
    # The provider stops answering. Its last list is shown with its date, and nothing can be used.
    old = p.ask(replace(one, url=serve({}, status=500).url), KEY, tmp_path)
    assert (old.fresh, old.offers, old.asked) == (False, fresh.offers, fresh.asked)
    assert old.problem == "Anthropic did not answer: HTTPError 500"
    assert all("did not answer" in p.why_not(offer, old) for offer in old.offers)
    assert "Nothing of it can be used until it answers" in cli.cloud_report([old])
    # One of another provider is priced by its own list, and still no agent of ours can use it.
    router = p.ask(replace(named("OpenRouter"), url=serve(SAID["OpenRouter"]).url), KEY, tmp_path)
    assert all(p.why_not(offer, router) for offer in router.offers)


def test_a_key_never_follows_a_redirect_and_is_in_no_message(serve: Any, tmp_path: Path) -> None:
    other = serve(SAID["OpenAI"])
    first = serve({}, status=302, location=other.url)
    listing = p.ask(replace(named("OpenAI"), url=first.url), KEY, tmp_path)
    assert not other.seen and not listing.offers
    assert listing.problem == "OpenAI did not answer: HTTPError 302"
    nobody = p.ask(replace(named("OpenAI"), url="http://127.0.0.1:1/v1/models"), KEY, tmp_path)
    for text in (repr(listing), repr(nobody), cli.cloud_report([listing, nobody])):
        assert KEY.get_secret_value() not in text
    assert not list(tmp_path.iterdir())  # Nothing is kept of a list that never came.


def test_a_provider_without_a_key_is_not_contacted(
    serve: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))  # No stored key either.
    servers = {one.name: serve(SAID[one.name]) for one in p.PROVIDERS}
    there = tuple(replace(one, url=servers[one.name].url) for one in p.PROVIDERS)
    monkeypatch.setattr(p, "PROVIDERS", there)
    for one in p.PROVIDERS:
        for name in one.keys:
            monkeypatch.delenv(name, raising=False)
    assert p.ask_all(tmp_path / "lists") == ()
    assert not any(server.seen for server in servers.values())
    monkeypatch.setenv("GOOGLE_API_KEY", KEY.get_secret_value())
    assert [one.provider for one in p.ask_all(tmp_path / "lists")] == ["Google"]
    assert [name for name, server in servers.items() if server.seen] == ["Google"]


def test_no_provider_is_asked_for_a_project_that_does_not_allow_cloud(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FACILITATOR_HOME", str(tmp_path / "home"))
    nothing = s.Found((), (), s.Hardware((), 1, 1))
    monkeypatch.setattr(s, "find", lambda **kw: nothing)
    asked: list[Path] = []

    def ask_all(folder: Path) -> tuple[p.Listing, ...]:
        asked.append(folder)
        return ()

    monkeypatch.setattr(p, "ask_all", ask_all)
    assert cli.main(["setup", str(tmp_path), "--list"]) == 0
    assert not asked and "no provider was asked" in capsys.readouterr().out
    assert cli.main(["setup", str(tmp_path), "--list", "--allow-cloud"]) == 0
    assert asked == [tmp_path / "home" / "providers"]
    assert "No key of a provider was found on this machine" in capsys.readouterr().out
