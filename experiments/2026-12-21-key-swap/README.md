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

Not run yet.
