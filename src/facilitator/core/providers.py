"""Asks each cloud provider which models it has now, for a project that allows cloud models.

No name of a model is written in this code: a name that was current once looks current for ever. A
question sends the provider its own key and nothing of any project, and it uses no tokens. The key
goes to the provider's own address only, and a redirect is refused.

A list is kept with its date. If a provider does not answer, the kept list is shown, and nothing in
it can be used until the provider answers again.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from facilitator.core import paid
from facilitator.workspace.spending import PRICES

MILLION = 1_000_000


@dataclass(frozen=True)
class Offer:
    """One model that a provider has. 0, None and "" mean that the provider did not say."""

    provider: str
    name: str
    context: int = 0  # The longest input, in tokens.
    reply: int = 0  # The longest reply.
    price: tuple[float, float] | None = None  # Dollars for a million tokens, read and written.
    ends: str = ""  # When the provider takes it away.


@dataclass(frozen=True)
class Listing:
    provider: str
    asked: str  # When the provider gave this list, in ISO 8601. "" if it never did.
    fresh: bool  # It answered just now.
    offers: tuple[Offer, ...] = ()
    problem: str = ""  # Why it did not answer.


def _number(value: object) -> int:
    return value if type(value) is int and value > 0 else 0


def _rows(said: object, key: str) -> list[dict[str, Any]]:
    rows = said.get(key) if isinstance(said, dict) else None
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _anthropic(said: object) -> list[Offer]:
    found = []
    for row in _rows(said, "data"):
        name = str(row.get("id", ""))
        price = PRICES.get(name)  # Its list has no prices, so they come from our dated table.
        found.append(
            Offer(
                "Anthropic", name, _number(row.get("max_input_tokens")),
                _number(row.get("max_tokens")), (price[0], price[2]) if price else None,
            )
        )  # fmt: skip
    return found


def _openai(said: object) -> list[Offer]:
    return [
        Offer("OpenAI", str(row.get("id", "")), ends=str(row.get("shutdown_date") or ""))
        for row in _rows(said, "data")
    ]


def _google(said: object) -> list[Offer]:
    return [
        Offer(
            "Google", str(row.get("name", "")).removeprefix("models/"),
            _number(row.get("inputTokenLimit")), _number(row.get("outputTokenLimit")),
        )
        for row in _rows(said, "models")
    ]  # fmt: skip


def _openrouter(said: object) -> list[Offer]:
    found = []
    for row in _rows(said, "data"):
        price: tuple[float, float] | None
        try:
            cost = row["pricing"]
            price = (float(cost["prompt"]) * MILLION, float(cost["completion"]) * MILLION)
        except (KeyError, TypeError, ValueError):
            price = None
        if price and min(price) < 0:  # It writes -1 where the price depends on the request.
            price = None
        found.append(
            Offer(
                "OpenRouter", str(row.get("id", "")), _number(row.get("context_length")), 0, price
            )
        )
    return found


@dataclass(frozen=True)
class Provider:
    name: str
    keys: tuple[str, ...]  # The variables in which its key may be.
    url: str
    header: str  # The header that carries the key.
    read: Callable[[object], list[Offer]]
    prefix: str = ""  # What the header's value starts with.
    more: tuple[tuple[str, str], ...] = ()  # Other headers that it wants.
    stored: bool = False  # Its key may also be the one that `facilitator key` keeps.

    def key(self, env: Mapping[str, str] | None = None) -> SecretStr | None:
        env = os.environ if env is None else env
        for name in self.keys:
            if env.get(name):
                return SecretStr(env[name])
        if self.stored:
            try:
                return paid.key()
            except ValueError:
                return None
        return None


PROVIDERS = (
    Provider(
        "Anthropic", ("ANTHROPIC_API_KEY",), "https://api.anthropic.com/v1/models?limit=1000",
        "x-api-key", _anthropic, more=(("anthropic-version", "2023-06-01"),), stored=True,
    ),
    Provider(
        "OpenAI", ("OPENAI_API_KEY",), "https://api.openai.com/v1/models", "Authorization",
        _openai, "Bearer ",
    ),
    Provider(
        "Google", ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000", "x-goog-api-key",
        _google,
    ),
    Provider(
        "OpenRouter", ("OPENROUTER_API_KEY",), "https://openrouter.ai/api/v1/models",
        "Authorization", _openrouter, "Bearer ",
    ),
)  # fmt: skip


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key to another address."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _kept(folder: Path, provider: str) -> Listing | None:
    try:
        data = json.loads((folder / f"{provider}.json").read_text())
        offers = tuple(
            Offer(**{**one, "price": tuple(one["price"]) if one.get("price") else None})
            for one in data["offers"]
        )
        return Listing(provider, str(data["asked"]), False, offers)
    except (OSError, ValueError, TypeError, KeyError):
        return None


def ask(provider: Provider, key: SecretStr, folder: Path, seconds: float = 10) -> Listing:
    """The provider's list now. If it does not answer: the list that was kept, marked as old."""
    headers = {provider.header: provider.prefix + key.get_secret_value(), **dict(provider.more)}
    request = urllib.request.Request(provider.url, headers=headers)  # noqa: S310 - a fixed address
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=seconds) as reply:
            offers = tuple(one for one in provider.read(json.load(reply)) if one.name)
    except (OSError, ValueError, urllib.error.URLError) as error:
        # Never the request itself in a message: its headers hold the key.
        problem = f"{provider.name} did not answer: {type(error).__name__}"
        code = getattr(error, "code", None)
        problem += f" {code}" if code else ""
        old = _kept(folder, provider.name)
        return Listing(
            provider.name, old.asked if old else "", False, old.offers if old else (), problem
        )
    asked = datetime.now(UTC).isoformat(timespec="seconds")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    part = folder / f"{provider.name}.part"
    part.write_text(json.dumps({"asked": asked, "offers": [asdict(one) for one in offers]}))
    part.replace(folder / f"{provider.name}.json")
    return Listing(provider.name, asked, True, offers)


def ask_all(folder: Path) -> tuple[Listing, ...]:
    """Every provider whose key is on this machine. The others are not contacted."""
    return tuple(ask(one, key, folder) for one in PROVIDERS if (key := one.key()) is not None)


def why_not(offer: Offer, listing: Listing) -> str:
    """Why a build cannot use this model. Empty if it can, as its one paid model."""
    if not listing.fresh:
        return "its provider did not answer just now"
    if offer.price is None or offer.name not in PRICES:
        return "its price is not known to the tool, so it is refused"
    return ""
