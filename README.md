# Agent Facilitator

An open source research project by Arcform LLC.

> **Status: early development (milestone M0).** The parts that start an agent, keep the
> API key away from it and handle its permission requests exist and are tested. There is
> no reviewer, plan runner or usable command yet. Do not use it on anything that matters.

## Overview

Agent Facilitator is a local supervisor for coding agents. It will take
an agent through a build plan one step at a time, check each step with evidence
it gathers itself, have a second model review the work, and ask a human only
when a decision is needed. It will never write project code itself.

The design rests on three ideas:

- **One protocol for every agent.** Agents connect through the
  [Agent Client Protocol](https://agentclientprotocol.com/protocol/overview),
  with headless command-line adapters as a fallback.
- **Evidence before opinion.** The supervisor reads the diff and runs the build,
  tests and linters. The agent's own summary is treated as unverified claims.
- **Improvement is measured, not assumed.** A learned change is kept only if it
  beats the current version on signals that no model controls.

## Research questions

1. Does independent evidence plus a second-model review reduce the defects that
   survive in accepted work, and at what cost per step?
2. How many real defects does a model reviewer catch, and how often does it
   raise false alarms? We plan to measure this with seeded defects and
   known-good changes.
3. Does a reviewer from a different model family catch more than one from the
   same family as the worker?
4. Can a supervisor improve its own prompts, lessons and routing from past work
   without the worker and reviewer simply learning to agree with each other?

## What works today

| Part | What it does |
|---|---|
| [`agents/`](src/facilitator/agents) | Drives any ACP agent: sessions, events, permissions, time limits, cancel and kill |
| [`credential_proxy.py`](src/facilitator/workspace/credential_proxy.py) | Swaps a placeholder token for the real API key, and forwards only listed paths |
| [`sandbox.py`](src/facilitator/workspace/sandbox.py) | Runs an agent in a locked-down container with no network |
| [`testing/`](src/facilitator/testing) | A scripted agent and a scripted model, so tests need no account and cost nothing |

Results so far:

- [M0 spike](experiments/2026-12-21-m0-spike/README.md): the real Claude agent can be driven,
  denied and cancelled inside the sandbox, without ever holding the API key.
- [Local model](experiments/2026-12-21-local-model/README.md): Qwen 3.5 9B on a laptop finished
  6 of 9 small tasks. It claimed success in all 3 failures.

## Development

Needs Python 3.12 and, for the tests with the real Claude adapter, Node 22.

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
(cd sandbox && npm ci --ignore-scripts)
pytest && mypy && ruff check .
```

Tests that need Node 22 or Docker are skipped when those are missing.

## Repository layout

| Path | Contents |
|---|---|
| `src/` | Source code |
| `tests/` | Tests |
| `sandbox/` | The container image and the pinned agents inside it |
| `experiments/` | One folder per experiment: plan, configuration, scripts and results |
| `data/` | Small datasets and notes on where larger ones live |
| `papers/` | Papers, preprints and technical notes |
| `docs/` | Design notes and guides |

## Contributing

Questions, replications and corrections are welcome. See
[CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).
Report security problems privately, as described in [SECURITY.md](SECURITY.md).

## Citing

Use the metadata in [CITATION.cff](CITATION.cff).

## License

[Apache License 2.0](LICENSE).
