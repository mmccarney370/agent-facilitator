# Can an agent work when its model demands a key it does not have?

## Question

Does Codex complete a small edit when the model's server insists on a secret key, and only the
credential proxy holds that key?

## Prediction

Written before the first run.

- The server accepts the real key and refuses the placeholder.
- Codex makes the edit when allowed and not when refused, using Qwen 3.5 9B.
- The real key is nowhere in the container's settings, its processes, its files or the agent's output.
  The placeholder is found there, which shows that the search works.

**What would prove this wrong:** a request reaches the model without the right key, the real key is found
inside, or Codex cannot work with the local model at all.

## Method

To avoid paying for a cloud model, a gate stands in front of the local model and plays the provider. It
refuses any request without its key, which is new and random for each run. So the agent can only get an
answer if the proxy swaps the placeholder for the real key.

**What this does not test:** that a real provider accepts our requests. `--cloud` does that with an
OpenAI key, and is optional.

## How to run

Start the model server as described in the [local-model](../2026-12-21-local-model/README.md)
experiment, then:

```sh
python experiments/2026-12-21-key-swap/run_key_swap.py
```

## Results

Run on 21 December 2026 with Qwen 3.5 9B and `codex-acp` 2.16.1. **The key protection held in all 17
runs. The prediction about edits was wrong.**

| Case | What Codex was told | File written |
|---|---|---|
| `allow` | Ask before editing, and we say yes | 0 of 7 |
| `deny` | Ask before editing, and we say no | 0 of 7 |
| `never_asked` | Do not ask, rely on our container | 3 of 3 |

**The key.** The server accepted the real key (200) and refused the placeholder (401). The real key was
never found in the container's settings, processes, files or output. The placeholder was found every time,
so the search was looking in the right place.

**The edits.** Codex runs each command in a sandbox of its own, which cannot start inside our container.
Such a command fails. Codex asks us only if the model thinks to request running it without that sandbox,
and Qwen rarely did. So "yes" was almost never asked for. With Codex's own sandbox turned off, the work
was done at the first try.

No setting we tried makes this version ask before every command: `untrusted`, which used to do that, is
no longer accepted, and `on-failure` did not lead to a question.

`results-run1.json` (2 runs) and `results-run2.json` (6 runs) are the earlier runs that showed the
problem. The `never_asked` case was added after them, without a prediction. `results.json` holds the last 9.

## Limitations

- No real provider was used, so nothing here shows that one accepts our requests.
- The search covers files and processes that the agent's own user can read, at the end of the turn.
- With `never_asked` the permission policy plays no part. The container is the only protection.
