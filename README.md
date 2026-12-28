# Agent Facilitator

[![CI](https://github.com/mmccarney370/agent-facilitator/actions/workflows/ci.yml/badge.svg)](https://github.com/mmccarney370/agent-facilitator/actions/workflows/ci.yml)
[![Licence: Apache 2.0](https://img.shields.io/badge/licence-Apache_2.0-blue.svg)](LICENSE)

**A supervisor for AI coding agents that checks their work instead of taking their word for it.**

An open source research project, published by Arcform LLC.

> **Status: early research prototype, not ready to use on a project.** Running an agent in a locked-down container
> works and is tested. The parts that plan, check and learn exist in an early form. **Whether the verifier meets its
> bar is in doubt:** our own answer key had [mistakes](docs/incidents/ANSWER-KEY-wrong-work-counted-as-right.md). A sealed exam is next. See [what exists](#what-exists-today) and the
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
3. **Test** each requirement, with an example that you approved and with checks that an AI model wrote without seeing
   the work.
4. **Decide**, using fixed rules in ordinary code: commit it and go on, send it back, or ask you.

![When the agent stops, its work is frozen and a copy is checked. If a charter rule was broken: hard-blocked work is
stopped and thrown away, and work that needs your approval goes to you. If something failed: the work is sent back with
the reasons at first, restarted from the last good commit when the agent is stuck, and brought to you when it is out of
restarts. If there is not enough proof: the agent is asked for tests the first time, and after that the work is
committed and marked unproven. If everything is proven: it is committed and the next step
starts.](docs/charts/decision.svg)

The charter is your project's list of standing rules. A broken rule that is neither hard-blocked nor yours to approve
counts as "something failed". In shadow mode, which every project starts in, only the charter's own branch acts. The rest
is written down and changes nothing. ([Chart source](docs/charts/decision.mmd))

A second AI model that reads the changes and reviews them is part of the design, and **is not built**.

The session cannot skip, configure or end the check. If it works too long or changes too much without
stopping, the facilitator stops it. If it gets stuck, the facilitator starts a new session from the last
verified commit. [Why it works this way](docs/two-shapes.md).

This is the [design](docs/design.md), and most of it is not built. The sealed container works. The session loop has
taken a real agent through a plan [once](experiments/2026-12-22-watched-build/README.md): Claude, on a small till in
four steps. All four came out right, and our verifier could confirm only one of them. Everything else that the loop does
has only been tried with scripted agents.

It will never write project code itself, and it will not merge, push or deploy without a person
agreeing.

### Principles

- **Evidence before opinion.** What the agent says about its work is a claim to check, not a
  result.
- **Any agent.** Agents connect through a shared standard, the
  [Agent Client Protocol](https://agentclientprotocol.com/protocol/overview) (ACP), so the
  facilitator is not tied to one company's model.
- **Any model, but measured first.** Every role should be able to move to a new model, local or in the
  cloud, at any time. Trust does not move with it: the new model is tested on a fixed suite, and starts
  without a say. *This is planned. Today the agent's model can be changed, and the checks need Ollama.*
- **Local models by default for verifying.** Checking should be free to run and keep code private. Cloud models are
  used only if a project allows them. If no local setup passes the bar, the tool should say so and not run on the
  best one that failed. *Finding and tuning local models automatically is planned.*
- **Helper models only advise.** They may suggest or rank. They never override a verdict or the fixed rules.
- **Improvement is measured.** The facilitator is meant to learn from past work, but a learned
  change is kept only if it beats the current version on measures that no AI model controls.

## What exists today

**Tested with real agents.** Claude and Codex, each running Qwen 3.5 9B on a laptop at no cost.

| Part | What it does |
|---|---|
| [Agent control](src/facilitator/agents) | Starts an agent, gives it work, answers its permission requests, and stops it on a time limit |
| [Sandbox](src/facilitator/workspace/sandbox.py) | Runs the agent in a container with no network, a read-only system and access to one folder |
| [Credential proxy](src/facilitator/workspace/credential_proxy.py) | Gives the agent a placeholder key, and swaps in the real one outside the container |
| [Permission policy](src/facilitator/policy/permissions.py) | Allows file edits inside the project folder and refuses the other requests it receives |

**In early form.** All of it has automated tests. The last column says what it has not been through.

| Part | What it does | State |
|---|---|---|
| [Verification](src/facilitator/verify) | Tests finished work against its brief and decides in plain code | **Early.** Measured with three local models. Whether the bar is met is [in doubt](#roadmap) |
| [Session loop](src/facilitator/core/session.py) | Takes one session through a plan. At each stop it freezes the container, checks a copy, and commits it or sends it back | **Early.** [One small build](experiments/2026-12-22-watched-build/README.md) with a real agent, in shadow mode. Sending work back was only tried with scripted agents |
| [Coordinator](src/facilitator/core/coordinator.py) | Follows the project's record: it picks the next step, has a step fixed that later work broke or tried again when you ask, runs a full check, and asks you for the rest | **Early.** The same small build. In shadow mode it only notes what it would have chosen, so its own choices were only tried with scripted agents |
| [Snapshots](src/facilitator/workspace/snapshots.py) | Records each verified stop in a repository the agent cannot see, so any one can be undone | **Early.** Used by the session loop |
| [Charter and standing rules](src/facilitator/policy/charter.py) | Checks a project's own rules at every stop, blocks what the agent may never change, and stops for the owner where they must decide | **Early.** The checks have run on a private project of ours, and in the same small build |
| [Intake](src/facilitator/core/intake.py) | Drafts what a project commits to from its vision document. The owner signs it, and later sees only what changed | **Untested with real models** |
| [Lessons](lessons/README.md) | Stores mistakes by how they happen, and spreads a lesson only after it has helped two projects | **Early.** Five lessons on trial. None has been through the test, and the session loop does not use them yet |
| [Detectors](src/facilitator/verify/detectors.py) | Find four common mistakes in plain code | **Early.** Tried on five code bases. One of the four is useful often enough to show by default |
| [Calling card](src/facilitator/verify/calling_card.py) | Shows the model that writes checks how the code is called | **Untested with real models.** Switched off |
| [Predict, then run](src/facilitator/verify/reviewer.py) | Has that model predict what the code does, then shows it what really happens | **Tested and not kept.** It let one more wrong piece through. Switched off |

The [test tools](src/facilitator/testing) include a scripted agent and scripted models, so the tests need no account
and cost nothing.

### How the agent is contained

We treat the agent as untrusted: it may make mistakes, or be misled by something it reads.

![The coding agent sits in a container with no network and holds only a placeholder key. It reaches two things on your
computer: one project folder, and a credential proxy, through a private socket. The proxy holds the real key and reaches
the model provider or a local model, on a few allowed paths only.](docs/charts/sandbox.svg)

([Chart source](docs/charts/sandbox.mmd))

The agent never holds the real key, and its only way out is the proxy, which talks to a single
model provider.

**Known limits:**

- **Not every project plugs in yet.** A build runs the project's own tests only if they are in Python: unittest, pytest or one script. Any other test command is refused at the start,
  because the tool could not tell which tests ran. Reading a standard test report, so that other languages can join, is [planned](https://github.com/mmccarney370/agent-facilitator/issues/37).
- **A new file that hides one of Python's own modules is not always noticed.** If a script inside a package is run directly and has no line `if __name__ == "__main__":`, Python looks in its folder
  first, and the tool does not know that.
- **The tool cannot always see whether a local model really runs here.** Ollama says so for its own cloud models, and those are refused. Another server on your machine can pass requests on
  without saying so. A build uses only Ollama.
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
| [Second look](experiments/2026-12-21-check-writers/README.md#a-fair-retry-of-the-second-look) | Should a model go over its own checks before they count? | It depends on the model. It helped Qwen 3.5 9B, which rejected 13 of 20 wrong checks and 2 of 41 fair ones. It is ruled out for Nemotron 30B only, on a narrow miss: 3 of 20 fair checks rejected, against a limit of 2 |
| [Detector trial](lessons/README.md#trial-of-the-detectors) | Do plain-code detectors find real mistakes? | One of four does often enough. All 10 of its findings that we read were useful, but all came from one project, the one it was written for |
| [Approved examples](experiments/2026-12-21-examples/README.md) | Does one approved example for each requirement make the checks good enough? | **No, by one count.** It caught 31 of 39 wrong pieces and passed all 49 correct ones, but called 4 wrong pieces "done", against a limit of about 2. All four were faults that no check looked for |
| [Predict, then run](experiments/2026-12-21-predict-then-run/README.md) | Do models write better checks after predicting what the code does? | **Not shown to help, so we do not keep it.** Wrong checks fell from 15 to 7, all in one task, but 5 of 39 wrong pieces were called "done" instead of 4 |
| [Second solution](experiments/2026-12-21-second-solution/README.md) | Does a second solution, written without seeing the work, find the faults that no check tried? | **It helps, but whether the bar is met is in doubt.** As published, it left 1 of 81 wrong pieces called "done", where the checks alone left 6. With our answer key corrected it is 8 of 89, or 2 of 83 without numbers that nobody would enter |
| [Project record](experiments/2026-12-21-project-record/README.md) | Does plain code notice a wrong project record, and a project that is called finished too early? | **The first version did, on cases we made ourselves.** It found all 2,099 wrong records and all 392 false "finished", with no false alarm in 116 clean stops. Not used on a real project yet. **Three later versions missed their bar** on new projects, each on a rare order of events. The latest found every error, but raised 5 false alarms in 177 clean stops and was wrong on 14 of 33,533 orders. None was a false "finished" |
| [Qwen alone](experiments/2026-12-22-agent-alone/README.md) | Is the free local agent good enough for the study of whether supervision helps? | **No, too weak.** On three large projects, 11.4% of the hidden tests passed at the end. The limit, set before, was 20% |

**Failed runs that claimed success: 38 of 39**, out of 77 recorded runs. This is the number the project
is about, and we record it for every run. It comes from one small model on fifteen small tasks that we wrote
ourselves, so it says nothing yet about larger models or real projects. On eight more tasks, in the [approved
examples](experiments/2026-12-21-examples/README.md) experiment, the same model got 15 of 32 runs wrong and claimed
success in 14 of them.

We wrote all of the tasks behind these results. They are small, and the runs mostly show that the parts work together.
They do not measure how good a model is. We write down our prediction before each experiment and keep the results that
prove us wrong.

## Using Codex

**How it runs.** Codex is one of the two agents the tool drives. It works through the same client, proxy and container
as Claude, using [`codex-acp`](sandbox/package.json). The container has no network, holds only a placeholder key, and
reaches one model provider through the proxy.

**What we have measured,** all with a scripted model or with Qwen 3.5 9B and `codex-acp` 2.16.1:

| Question | Result |
|---|---|
| Does the real key stay out of the container? | Yes, in [all 17 runs](experiments/2026-12-21-key-swap/README.md) |
| Can Codex work while it asks us before each edit? | No. It made 0 of 7 edits that we would have allowed. Its own command sandbox cannot start inside our container, and the model rarely asked to go without it |
| Can it work when told to rely on our container instead? | Yes, 3 of 3. It then asks for nothing, so the container is the only protection |
| What happens when a request is refused? | Codex [ends its whole turn](docs/discoveries/REFUSAL-DIFFERS-agents-react-differently-to-a-refusal.md), where Claude carries on. The tool tells this apart from a person stopping the work |

**What we have not measured:** Codex with an OpenAI model, on real work, or in the session loop.

**What API credits would fund.** Codex as the worker on a public benchmark of long chains of requests, to learn whether
checking its work helps and whether a free local verifier comes close to a cloud one. There would be three arms: Codex
alone, Codex with a local verifier, and Codex with a cloud verifier.

- **Benchmark.** [BOBA](https://arxiv.org/pdf/2611.02207), with 280 chains from 140 Python repositories. Its public
  repository could not be found on 21 December 2026, so access has to be confirmed first. The fallback is SlopCodeBench.
- **Cost.** About $2,500 for one pass of one arm, so $7,500 for three, before the cost of the cloud verifier. **This is
  optimistic.** It uses the benchmark's published price for its cheapest worker, and we have not priced Codex.
- **Pilot first.** 40 chains, about $360 an arm on the same estimate. It would show how much runs vary, and so how small
  an effect the full test could detect. That may be larger than the effect we hope for.
- **Order.** It waits for the verifier gate below. Until a verifier passes, there is nothing worth comparing.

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

**Choose an agent and models for a project.** `facilitator setup` lists the coding agents on your
PATH, the model servers running on this machine (Ollama, llama.cpp, LM Studio, vLLM) with their
models, and your GPU and memory. Then it asks you to pick the coding agent and its model, and the
model for the reviewing roles: one for all three in simple mode, or one per role in advanced mode.

```sh
facilitator setup path/to/project            # add --list to only look
facilitator setup . --host 192.168.1.20:11434   # also ask a server on another machine
```

It contacts another machine only if you name it with `--host`. Under each agent and model it says whether a build
can use it today, and why not if it cannot: our container runs only Claude and Codex so far, and a build uses only
models that Ollama serves on this machine. For a project that allows cloud models (`--allow-cloud`), it asks each
provider whose key is on this machine for its current list. That sends the key and nothing of the project.

Setup also shows three cost modes side by side. **Free only** is preselected: only models on this machine, no
key is read, and a paid model is never used, not even after a failure. The tool then says which steps are not
proven and asks you. The other two modes need `--allow-cloud`, and today both mean that the one paid model you
name does every step.

A build tells you with a desktop notice when it needs you, and reminds you until you answer. `facilitator start
--quiet` pauses its own work while somebody else needs the computer. It is experimental: it has been tested with
stand-ins only, and not yet in a real build. `facilitator judge` asks you whether each
built step is right before it shows the verifier's verdict. `facilitator try S3` lets you try a step first, in a container
without a network and without your files. `facilitator open` shows all of this in your browser, on this computer
only. In the terminal, approvals and judgements have to be typed by a person.

Beside each model it shows whether this machine has a
scorecard for it and whether the model passed. A scorecard counts only for the same build of the
model, the same settings (context, thinking, samples, prompts and the code that judges the answers) and this machine, and only
the latest one counts. To count as good in general, a model must also show on the sealed
confirmation set, with 95% confidence, that it calls fewer than 1 in 20 wrong pieces "done": no miss
in 59, 1 in 93 or 2 in 124. To act on a project it must then
[earn trust there](docs/two-shapes.md#shadow-mode-comes-first) as well. You may choose a model that has not passed, but it then works in shadow mode only.
Nothing has passed yet, so for now every choice is in shadow mode. Each chosen local model is asked
for a word before anything is saved (`--no-check` skips this). The choices are saved in the tool's
own folder, under the project's full path, never inside the project. A session works out the
standing again when it starts. Automatic tuning
comes after the [verifier gate](#roadmap).

## Roadmap

**The current blocker is the verifier gate.** We had written that the four limits are met on our own small tasks. **Since 27 December 2026 that is in doubt.** Until a sealed set confirms them, the verifier has no say in what gets committed,
and the later milestones wait.

| To pass, one setup must | Limit | Best so far |
|---|---|---|
| Call little wrong work "done" | at most 1 in 20 | **8 of 89, too many.** Published: 1 of 81 |
| Catch wrong work | at least 1 in 2 | 65 of 89. Published: 65 of 81 |
| Reject little correct work | at most 1 in 10 | 0 of 87. Published: 0 of 95 |
| Pass correct work | at least 1 in 2 | 69 of 87. Published: 76 of 95 |

*"Best so far" is the setup of the [second solution](experiments/2026-12-21-second-solution/README.md) experiment, on
sixteen small tasks that we wrote.*

**Why it is in doubt:** eight pieces that our answer key called right are wrong for at least one input that the task allows. Two have a mistake that
can really happen. Six go wrong only with numbers that nobody would enter, such as 100 quadrillion points. We count strictly, so all eight are wrong.

| Wrong work called "done" | "Two agree" | "Strict", the rule in the exam |
|---|---|---|
| As published | 1 of 81 | 0 of 81 |
| The two real mistakes corrected | 2 of 83 (2.4%) | 1 of 83 (1.2%) |
| **All eight corrected** | **8 of 89 (9.0%)** | **7 of 89 (7.9%)** |

**A known blind spot:** on our tasks, the rule in the exam called all 6 pieces "done" that fail only with extreme numbers, beyond 1 billion. Of the 83 that fail
with ordinary inputs, it called 1 "done". The exam will show both groups beside its score.

The verifier, the limits and our prediction for the exam stay as they are. [What happened](docs/incidents/ANSWER-KEY-wrong-work-counted-as-right.md).

Verifying is one of five reasoning jobs. Of the others, only the first question on tracking a project is measured so far. The [research plan](docs/research-plan.md)
sets a question, a prediction and a bar for each. Leaving shadow mode takes two things:

- **The setup is good in general:** on a sealed set across many projects, it calls fewer than 1 in 20 wrong pieces "done",
  with 95% confidence.
- **It can be trusted on your project:** it shows the same on faults planted in copies of your own verified work, and
  also does well on at least 20 correct and 17 wrong real stops. The [full rule](docs/two-shapes.md#shadow-mode-comes-first)
  is in the code. Planting the faults is built and tested, and has not been used on a real project.

| Milestone | What it adds | State |
|---|---|---|
| **Verifier gate** | A setup that meets the four limits, confirmed on tasks it has never seen | **In progress.** On our own small tasks it is in doubt. The [sealed set](experiments/2026-12-22-sealed-set/README.md) is next |
| M0 Spike | Control real agents inside the sandbox | Nearly done. A test with a real login remains |
| M1 Verified stops | One long session, checked at every stop, with a commit for each stop that passes | Early version built. Next, a real agent in shadow mode |
| M2 Review loop | A second model reviews, work is sent back with reasons, a stuck session is restarted, and new models are measured before they are trusted | Partly built. The second reviewer is not |
| M3 Safety | Command rules, protected files, budgets and stop controls | Partly built, in the charter |
| M4 Plan runner | Run a whole plan unattended, and message you when a decision is needed | Planned |
| M5 Breadth | More agents, remote machines, a dashboard, and local models found and tuned automatically | Planned |
| M6 to M8 Learning | Learn from past work, and prove that each change helps | Planned |

The [open issues](https://github.com/mmccarney370/agent-facilitator/issues) break this down.

The first real project is a private one of ours, on a copy without its secrets and with someone
watching. Unattended runs come only after M3.

## What is new here, and what is not

Most parts of this project exist elsewhere. That is also true of the idea we plan to test next, a
[doubt tree](docs/research-plan.md): it lists the ways in which a step could be wrong and spends a fixed amount of
computing on the likeliest ones. It is not built. The closest work we know:

- [Eliminative argumentation](https://kilthub.cmu.edu/articles/report/Eliminative_Argumentation_A_Basis_for_Arguing_Confidence_in_System_Properties/6573413)
  (2015) is the tree itself: a claim, the doubts about it and the evidence. People build it for safety-critical systems.
- [Agent-as-a-Verifier](https://arxiv.org/abs/2611.34132) (2026) lets models propose checks while code works out the
  verdict, and gives the result to a working agent.

**We found no system that combines these parts** at every stop of a coding agent, within a fixed budget, and measures what
its small trees miss. Our search was limited, so there may be one.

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
| `docs/design.md` | [The design](docs/design.md): the full plan, most of it not built |
| `lessons/` | [Lessons](lessons/README.md), and the trial of the detectors |
| `docs/` | [Decisions](docs/decisions.md) made so far, and why |
| `data/`, `papers/` | Placeholders for datasets and write-ups |

## Contributing

Questions, replications and corrections are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). Please report security problems privately, as described in
[SECURITY.md](SECURITY.md).

To cite this work, use [CITATION.cff](CITATION.cff).

Copyright 2026 Arcform LLC. Released under the [Apache License 2.0](LICENSE).
