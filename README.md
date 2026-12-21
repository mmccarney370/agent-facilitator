# Agent Facilitator

**A supervisor for AI coding agents that checks their work instead of taking their word for it.**

An open source research project, published by Arcform LLC.

> **Status: early development.** The foundations work and are tested: running an agent in a
> locked-down container, keeping the API key away from it, and answering its permission
> requests. The supervisor itself, which plans, checks and reviews, is not built yet. You
> cannot use this on a project today. See [what works](#what-works-today) and the
> [roadmap](#roadmap).

## The problem

AI coding agents such as Claude Code and Codex can write a lot of code quickly. They also tell
you when they are finished, and that report is not always true.

We measured this on a small scale. In our [first test with a local
model](experiments/2026-12-21-local-model/README.md), an agent did nine small coding tasks. It
got three wrong, and **said it had succeeded in all three**. One brief said an empty list must
have exactly one page. The agent's code returned zero pages, and its report said the requirement
was met.

Someone has to catch that. Today it is usually a person reading every change, which is slow and
does not work for a build that runs overnight.

## The idea

Agent Facilitator will run your coding agent for you, in one long session inside a sealed container. You
give it a build plan, and it hands the session one step at a time. Whenever the session stops, it will:

1. **Freeze** the work and take a copy, from outside the container.
2. **Check** the copy itself, by reading the changes and running the build and tests.
3. **Review** the work with a second AI model, which must point to evidence for what it says.
4. **Decide**, using fixed rules in ordinary code: commit it and go on, send it back, or ask you.

```mermaid
flowchart LR
    plan[Your build plan] --> agent[Long coding session<br/>in a sealed container]
    agent -->|it stops, or is stopped| check[Facilitator checks<br/>a frozen copy]
    check -->|checks fail| agent
    check -->|checks pass| review[Second model reviews]
    review -->|problems found| agent
    review -->|needs a decision| you[You decide]
    you --> agent
    review -->|accepted| commit[Commit]
    commit -->|next step| agent
```

The session cannot skip, configure or end the check. If it works too long or changes too much without
stopping, the facilitator stops it. If it gets stuck, the facilitator starts a new session from the last
verified commit. [Why it works this way](docs/two-shapes.md).

This is the design. So far, the sealed container works, and the session loop and the checking step are
early prototypes that have not been joined up yet.

It will never write project code itself, and it will not merge, push or deploy without a person
agreeing.

### Four principles

- **Evidence before opinion.** What the agent says about its work is a claim to check, not a
  result.
- **Any agent.** Agents connect through a shared standard, the
  [Agent Client Protocol](https://agentclientprotocol.com/protocol/overview) (ACP), so the
  facilitator is not tied to one company's model.
- **Any model, but measured first.** Every role should be able to move to a new model, local or in the
  cloud, at any time. Trust does not move with it: the new model is tested on a fixed suite, and starts
  without a say. *This is planned. Today the agent's model can be changed, and the checks need Ollama.*
- **Improvement is measured.** The facilitator is meant to learn from past work, but a learned
  change is kept only if it beats the current version on measures that no AI model controls.

## What works today

| Part | What it does |
|---|---|
| [Agent control](src/facilitator/agents) | Starts an agent, gives it work, answers its permission requests, and stops it on a time limit |
| [Sandbox](src/facilitator/workspace/sandbox.py) | Runs the agent in a container with no network, a read-only system and access to one folder |
| [Credential proxy](src/facilitator/workspace/credential_proxy.py) | Gives the agent a placeholder key, and swaps in the real one outside the container |
| [Permission policy](src/facilitator/policy/permissions.py) | Allows file edits inside the project folder and refuses the other requests it receives |
| [Reading a vision document, early](src/facilitator/core/intake.py) | Drafts what a project commits to: rules that always hold, parts to build with an example each, and beliefs that only evidence can settle. The owner signs it, and later sees only what changed. Not yet tried with a real model |
| [Standing rules, early](src/facilitator/policy/charter.py) | Checks a project's own rules at every stop, blocks what the agent may never change, and stops for the owner where they must decide. Not yet used in a real session |
| [Long session, early](src/facilitator/core/session.py) | Takes one session through a plan. At each stop it freezes the container, checks a copy, and commits it or sends it back. It forces a stop at a limit and restarts a stuck session. Tested with a scripted agent only |
| [Snapshots](src/facilitator/workspace/snapshots.py) | Records each verified stop in a repository the agent cannot see, so any one can be undone |
| [Verification, early](src/facilitator/verify) | Tests finished work against its brief and decides in plain code. The checks a model writes for it are not reliable yet |
| [Test tools](src/facilitator/testing) | A scripted agent and scripted models, so the tests need no account and cost nothing |

It has been run with **Claude** and **Codex**, each using **Qwen 3.5 9B** on a laptop, at no cost.

### How the agent is contained

We treat the agent as untrusted: it may make mistakes, or be misled by something it reads.

```mermaid
flowchart LR
    subgraph container [Container with no network]
        agent[Coding agent<br/>placeholder key only]
    end
    subgraph host [Your computer]
        proxy[Credential proxy<br/>holds the real key]
        folder[One project folder]
    end
    agent <-->|private socket| proxy
    agent <--> folder
    proxy <-->|a few allowed paths| model[Model provider<br/>or local model]
```

The agent never holds the real key, and its only way out is the proxy, which talks to a single
model provider.

**Known limits:**

- The key protection has been tested with a local model that demands a key, and not yet with a paid
  provider.
- Codex does not reliably ask before running commands. Without its questions, the container is the only
  protection.
- Claude runs commands it considers read-only, such as `cat`, without asking. The permission
  policy never sees them, so anything placed in the container must be safe for the agent to read.
- There has been no independent security review.

## Results so far

| Experiment | What we asked | What we found |
|---|---|---|
| [M0 spike](experiments/2026-12-21-m0-spike/README.md) | Can we control a real agent safely? | Yes. It can be driven, refused and cancelled in the sandbox without holding the key |
| [Local model](experiments/2026-12-21-local-model/README.md) | Can a small local model do the work? | Sometimes. It passed 6 of 9 tasks and claimed success on all 3 failures |
| [Running code](experiments/2026-12-21-running-code/README.md) | Did it fail because it could not run code? | Not settled. It passed 7 of 10 without running code and 9 of 10 with it, too few runs to tell |
| [Key swap](experiments/2026-12-21-key-swap/README.md) | Can an agent work with a key it never holds? | Yes. The key stayed out of the container in all 17 runs. Codex did the work only when told to rely on our container instead of its own sandbox |
| [Verification](experiments/2026-12-21-verification/README.md) | Can the facilitator catch false claims of success? | Not reliably. Checks written by two small local models caught some false claims, but one wrong check often rejected many correct runs |
| [Unseen tasks](experiments/2026-12-21-unseen-tasks/README.md) | Do two plain-code rules make checking reliable? | No. They cut wrong work called "done" from 10 of 31 to almost none, but then nearly all correct work was "unproven" too. The small model writes too few good checks |
| [Check writers](experiments/2026-12-21-check-writers/README.md) | Does a stronger model, or a vote, make the checks good enough? | Not yet. A 30B model wrote far better checks. The best setup caught 21 of 25 wrong pieces of work and passed 24 of 35 correct ones, but rejected 5 correct ones, which is above our limit |

**Failed runs that claimed success: 38 of 39**, out of 77 recorded runs. This is the number the project
is about, and we record it for every run. It comes from one small model on fifteen small tasks that we wrote
ourselves, so it says nothing yet about larger models or real projects.

The runs with a local model are smoke tests on fifteen small tasks that we wrote by hand. They show that the parts work together. They do not
measure how good the model is. We write down our prediction before each experiment and keep the results that prove us
wrong.

## Try it

You need Linux, Python 3.12, Docker, and Node 22 for a few of the tests. No account or API key is
needed.

```sh
git clone https://github.com/mmccarney370/agent-facilitator.git
cd agent-facilitator
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
(cd sandbox && npm ci --ignore-scripts)
docker build -t agent-facilitator-sandbox:dev sandbox
```

**Run the checks.** Tests that need Docker or Node 22 are skipped if those are missing.

```sh
scripts/check.sh
```

**Watch the real Claude agent being controlled.** This runs it in the container with a scripted
model, nine times: three where its edit is allowed, three refused and three cancelled.

```sh
python experiments/2026-12-21-m0-spike/run.py docker
```

This overwrites the saved results file, so use `git restore experiments` afterwards.

To use a real local model instead, follow the [local model
experiment](experiments/2026-12-21-local-model/README.md).

## Roadmap

| Milestone | What it adds | State |
|---|---|---|
| M0 Spike | Control real agents inside the sandbox | Nearly done. A test with a real login remains |
| M1 Verified stops | One long session, checked at every stop, with a commit for each stop that passes | Next |
| M2 Review loop | A second model reviews, work is sent back with reasons, a stuck session is restarted, and new models are measured before they are trusted | Planned |
| M3 Safety | Command rules, protected files, budgets and stop controls | Planned |
| M4 Plan runner | Run a whole plan unattended, and message you when a decision is needed | Planned |
| M5 Breadth | More agents, remote machines and a dashboard | Planned |
| M6 to M8 Learning | Learn from past work, and prove that each change helps | Planned |

The first real project is a private one of ours, on a copy without its secrets and with someone
watching. Unattended runs come only after M3.

## Research questions

1. Do independent checks plus a second-model review reduce the mistakes that survive in accepted
   work, and what does that cost per step?
2. How many real defects does a model reviewer catch, and how often does it raise a false alarm?
3. Does a reviewer from a different model family catch more than one from the same family?
4. Can a supervisor improve from its own history, without the agent and the reviewer simply
   learning to agree with each other?

The first main experiment will test the claim the design depends on: that tests written by the
reviewer catch more wrong code than a reviewer giving its opinion.

## Finding your way around

| Path | Contents |
|---|---|
| `src/facilitator/` | The program |
| `tests/` | Its tests |
| `sandbox/` | The container image and the exact agent versions inside it |
| `experiments/` | One folder per experiment: question, prediction, method, results |
| `docs/incidents/` | [Incident reports](docs/incidents/README.md): what went wrong, why, and the test that guards against it |
| `docs/discoveries/` | [Discoveries](docs/discoveries/README.md): detailed write-ups of what we have learned |
| `docs/` | [Decisions](docs/decisions.md) made so far, and why |
| `data/`, `papers/` | Placeholders for datasets and write-ups |

## Contributing

Questions, replications and corrections are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Please report security problems privately, as described in
[SECURITY.md](SECURITY.md).

To cite this work, use [CITATION.cff](CITATION.cff).

Copyright 2026 Arcform LLC. Released under the [Apache License 2.0](LICENSE).
