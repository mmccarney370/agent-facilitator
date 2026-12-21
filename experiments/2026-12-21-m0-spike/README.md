# M0 spike: can the facilitator drive a real agent without giving it a key?

## Question

1. Can a Python client built on the official ACP SDK start the Claude agent, prompt it,
   stream its events, answer a permission request and cancel a turn?
2. Does the Claude agent work when it holds only a placeholder key and reaches its model
   through the credential proxy?
3. Does the same work inside a container with no network, where the proxy's socket is the
   only way out?
4. Python or TypeScript?

## Prediction

Written before the first run.

- Questions 1 and 2: yes. The agent will also try paths that the proxy refuses, and will
  carry on without them.
- Question 3: yes, but the read-only root filesystem will need at least one more writable
  directory than `/tmp` and the home directory.
- Question 4: Python, unless its SDK cannot handle something question 1 needs.

**What would prove this wrong:** the agent refuses a placeholder key, needs a host other
than the proxy, does not ask before writing a file, or does not stop when cancelled.

## Method

The agent is the real `@agentclientprotocol/claude-agent-acp`, pinned in `sandbox/`. The
model is `FakeModel`, a scripted server that asks for one file write. No account, key or
paid request is involved, so this tests the plumbing and says nothing about how well a
model does the work. Each case runs three times:

| Case | The model asks to write | Expected |
|---|---|---|
| `allow` | a file in the workspace | The agent asks, the policy allows, the file appears |
| `deny` | a file in `/etc` | The agent asks, the policy denies, nothing is written |
| `cancel` | a file, then goes silent mid-answer | The agent stops within 10 seconds of a cancel |

## How to run

Needs Node 22 or later, and Docker for the `docker` mode.

```sh
(cd sandbox && npm ci --ignore-scripts)
python experiments/2026-12-21-m0-spike/run.py host
docker build -t agent-facilitator-sandbox:dev sandbox
python experiments/2026-12-21-m0-spike/run.py docker
```

## Results

Not run yet.
