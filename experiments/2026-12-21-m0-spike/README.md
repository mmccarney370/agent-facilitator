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

Status on 21 December 2026: questions 1, 2 and 4 are answered. **Question 3 has not been
tested**, because Docker does not start on the development machine.

Adapter 0.118.1, Node 22.24.0, Python 3.12.3, ACP Python SDK 1.1.0, Linux x64.

| Run | Saved as | What happened |
|---|---|---|
| 1 | `results-host-run1.json` | `allow` wrote the file **without asking**, 3 of 3. `deny` asked, 3 of 3. `cancel` ended correctly but the run took 127 s |
| 2 | `results-host-run2.json` | With the fixes below, `allow` asked, 3 of 3. `cancel` came after the file was already written |
| 3 | `results-host.json` | All nine runs as expected. `cancel` runs took under 6 s, including the 3 s idle limit |

1. **Driving the agent: yes, with one condition.** Start, prompt, events, permissions and
   cancel all work.
2. **The credential proxy: yes.** Every request that reached the model carried the real key,
   and the agent was only ever given the placeholder. Against the prediction, the agent
   asked for nothing but `POST /v1/messages`, so the allow list refused nothing.
3. **In the container: not tested.** The image has never been built. Its entrypoint and the
   `docker run` flags have unit tests only.
4. **Python.** Its SDK covers all of question 1. The facilitator starts the process itself,
   because the SDK passes on the user's `HOME`, caps messages at 64 KiB by default, and
   stops only the direct child process.

### What the spec needs to change

- **Agents may approve their own actions by default.** This adapter starts in "auto" mode,
  where Claude decides. That is the outcome the prediction said would prove it wrong. The
  facilitator now names the mode it needs, and refuses a session that does not offer it.
- **A cancelled turn can still have changed files.** Claude runs a tool as soon as that part
  of the answer is complete, without waiting for the rest. The diff must be read after every
  turn, however it ended.
- **Two package names are out of date.** `@zed-industries/claude-agent-acp` and
  `@zed-industries/codex-acp` are deprecated and have moved to `@agentclientprotocol`.
- **The Claude adapter needs Node 22 or later.**

## Limitations

- The model is scripted. Nothing here says how the agent behaves on real work.
- Only file writes were tried. Shell commands and network requests by the agent were not.
- On the host, nothing stops the agent from bypassing the proxy. Only the container does.
- The agent's own settings files can also grant permissions, and that was not tested.
- Still open from the M0 checklist: a second agent, a local model, and whether a read-only
  login file breaks token refresh. The last one needs a real login.
