# Can a cloud agent work with no real key in its container?

## Question

Does Codex complete a small edit using a real OpenAI key that only the credential proxy holds?

## Prediction

Written before the first run. Yes: the edit is made when allowed and not made when refused, every
model request goes through the proxy to `POST /v1/responses`, and the key is not in the container's
settings, its files or the agent's output.

**What would prove this wrong:** the provider rejects the proxied requests, Codex needs a path that
the proxy refuses, or the key is found anywhere inside.

## How to run

This uses a real account and costs a small amount. Put an API key with a low spending limit in
`~/.config/agent-facilitator/openai.key`, readable only by you (`chmod 600`). Then:

```sh
python experiments/2026-12-21-cloud-proxy/run_cloud.py
```

## Results

Not run yet.
