# Agent Facilitator

An open source research project by Arcform LLC.

> **Status: design stage.** There is no code and there are no results yet. This
> page describes what we plan to build and test.

## Overview

Agent Facilitator is a planned local supervisor for coding agents. It will take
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

## Repository layout

| Path | Contents |
|---|---|
| `src/` | Source code |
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
