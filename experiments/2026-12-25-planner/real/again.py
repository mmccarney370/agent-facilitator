"""Puts the saved replies through the same code once more, and counts what the code did with them.

    python again.py

No model is asked. With the code of the try, commit af6ead0, each finished page comes out the same
again. Later code asks for other things, and what was never asked then has no saved reply."""

import asyncio
import hashlib
import json
from collections import Counter
from typing import Any, ClassVar

from real import HERE, IDEAS, MODELS, idea

from facilitator.planner import questions
from facilitator.planner.idea import plain, quoted, sentences
from facilitator.verify.reviewer import NoAnswer


class NotSaved(Exception):
    pass


class Counted(questions.Looking):
    """Counts each question that was checked."""

    verdicts: ClassVar[Counter[str]] = Counter()

    def made(
        self, raw: Any, kind: questions.Kind, basic: str = "", reasoned: bool = True
    ) -> questions.Question | str:
        got = super().made(raw, kind, basic, reasoned)
        self.verdicts["thrown out" if isinstance(got, str) else "could be asked"] += 1
        return got


class Saved:
    def __init__(self, model: str, name: str) -> None:
        self.model, path = model, HERE / model.partition(":")[0] / f"{name}-calls.jsonl"
        rows = path.read_text().splitlines() if path.exists() else []
        self.rows: dict[str, dict[str, Any]] = {(one := json.loads(r))["key"]: one for r in rows}

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        for attempt in range(3):
            asked = json.dumps([self.model, prompt, schema, seed + 1000 * attempt], sort_keys=True)
            row = self.rows.get(hashlib.sha256(asked.encode()).hexdigest()[:16])
            if row is None:
                raise NotSaved(schema["title"])
            if row["reply"] is not None:
                reply: dict[str, Any] = row["reply"]
                return reply
        raise NoAnswer("no usable reply")


def quotes(saved: Saved, text: str) -> Counter[str]:
    said, found = sentences(text), Counter[str]()
    for row in saved.rows.values():
        for asked in (row["reply"] or {}).get("questions", []):
            for raw in asked.get("about") or []:
                quote = quoted(raw, said)
                if quote is None:
                    found["not in that sentence"] += 1
                elif quote.without:
                    found['leaves out a "not"'] += 1
                else:
                    whole = plain(quote.words) == plain(said[raw["number"] - 1].words)
                    found["the whole sentence" if whole else "a part of it"] += 1
    return found


async def main() -> None:
    questions.Looking = Counted  # type: ignore[misc]
    for model in MODELS:
        for name in IDEAS:
            saved = Saved(model, name)
            if not saved.rows:
                print(f"{model}, {name}: never begun")
                continue
            Counted.verdicts = Counter()
            page = HERE / model.partition(":")[0] / f"{name}.json"
            try:
                batch = await questions.ask_about(idea(name), saved, model)
                same = batch.model_dump_json(indent=1) + "\n" == page.read_text()
                end = "the same page again" if same else "ANOTHER PAGE"
            except NotSaved as missing:
                end = f'not finished: the time was up at "{missing}"'
            cut = sum(row["ended"] == "length" for row in saved.rows.values())
            print(f"{model}, {name}: {end}")
            print(f"    questions: {dict(Counted.verdicts)}")
            print(f"    quotes: {dict(quotes(saved, idea(name)))}")
            print(f"    replies: {len(saved.rows)}, and {cut} cut off at the limit")


if __name__ == "__main__":
    asyncio.run(main())
