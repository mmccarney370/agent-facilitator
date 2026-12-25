# Design

**This is the plan, not a description of what exists.** Most of it is not built. The
[README](../README.md) says what works today, and the [decisions](decisions.md) are newer where the two differ.
The [aggregator](aggregator.md) proposes changes to this plan, and lists which.
Exported from our working document on 21 December 2026, with the names of private projects and machines taken out.

## Summary

The facilitator is a local supervisor program that runs one long coding session inside a container, takes it through a build plan, verifies the work with its own evidence at every stop, has a second model review it, and involves the human only for decisions. It never writes project code itself.

The design rests on three ideas:

- **One protocol for every agent.** The Agent Client Protocol (ACP) is the primary integration, with headless command-line adapters as a fallback. Claude Code, Codex, Qwen Code, Kimi Code, Gemini CLI and OpenCode all plug in the same way.
- **Evidence before opinion.** The facilitator reads the git diff and runs the build, tests and linters itself. The coding agent’s own summary is treated as a set of unverified claims.
- **Improvement is measured, not assumed.** The system learns from its own history, and every learned change must beat the current version on signals that no model controls.

### Goals

1. Work with any coding agent, cloud or local, without agent-specific logic above the adapter layer.
2. Review every finished step against three questions: did it meet its goal, what more could be squeezed out of it (function, quality of life, reliability), and what holes or unbuilt features remain.
3. Run unattended for hours, and message the human first when a decision is needed.
4. Survive crashes, restarts and agent context resets without losing the plan or repeating accepted work.
5. Get better with use: fewer review rounds, fewer escaped defects and lower cost per accepted step, with proof.
6. Run entirely on the owner’s machines, with cloud models optional.

### Non-goals for version 1

- Editing project code directly. Only the worker agent changes files.
- Replacing an editor or IDE.
- Running several workers on the same step at once.
- Merging to the main branch, pushing or deploying without a human gate.
- Modifying its own source code.

## Concepts

These terms are used with one meaning throughout the spec and should become the names in the code.

| Term | Meaning |
| --- | --- |
| Project | One git repository under facilitation, with its own config, checks and playbook. |
| Plan | The ordered list of steps for a build, stored outside any agent’s context. |
| Step | One unit of work with a goal, acceptance criteria, allowed paths, dependencies and a risk level. |
| Worker | The coding agent that edits files. It keeps one session across steps, inside the container. Any ACP agent; headless agents only as a fallback. |
| Session | The worker’s one long conversation, which lasts across steps until the run ends or the facilitator restarts it. |
| Stop | Any point where the worker’s turn ends, by its own choice or because the facilitator forced it. Every stop is verified. |
| Reviewer | The model or agent that judges a step. Read-only. Whether it should be a different model family from the worker is tested, not assumed. |
| Attempt | One worker turn on a step, from the last message it was sent to the next stop: the first try or a revision after feedback. |
| Handoff | The worker’s structured end-of-attempt report. Treated as claims to audit. |
| Evidence bundle | Everything the facilitator gathered itself for an attempt: diff, check results, static signals, claim audit. |
| Finding | One specific issue or opportunity raised by the reviewer, with severity, evidence and a disposition. |
| Verdict | The reviewer’s structured decision on an attempt: accept, revise or escalate, plus findings. |
| Escalation | A question sent to the human with options, a recommendation and evidence. |
| Decision record | The human’s answer to an escalation, stored and reused when the same question recurs. |
| Backlog | Findings and ideas that were not fixed in their step, queued as candidate future steps. |
| Playbook | Versioned lessons learned from past steps, injected into future briefs and reviews. |
| Run | One execution of a plan, from first step to completion or stop. |

## Project charter and obligations ledger

Every build is judged against a written charter, and the charter is compiled into a ledger of obligations so that staying on track is a measured quantity.

### The charter

The tool writes the charter at intake by interviewing the owner, and no build starts until the owner signs it. Only the owner can change it afterwards, and every version is kept.

| Part | Holds |
| --- | --- |
| Thesis | Why the project exists and what it must show or deliver |
| Vision | What the finished product looks like in use |
| Goals and non-goals | What is in scope, and what is deliberately left out |
| Non-negotiables | Qualities that may never be traded away |
| Grounding | The published methods or prior work each major design choice rests on, with sources |
| Definition of fully built | The conditions under which the build stops |

### Obligations

An obligation is one checkable statement derived from the charter. Each step names the obligations it advances, and the reviewer’s goal pass rates the step against them.

| Field | Content |
| --- | --- |
| Text | One sentence that is either true or false of the build |
| Source | The charter passage it comes from |
| Status | Open, in progress, evidenced, unverified, violated, unprovable or waived |
| Evidence | The checks, proofs and reviews that support it |
| Covers | The code that evidence exercised, at function level |
| Verified at | The commit where the evidence last held |

### Ledger rules

- **Evidence expires.** When a later step changes code that an obligation’s evidence exercised, the obligation drops to unverified until its checks are rerun. Tracking is at function level because file level is too coarse: in the [EA-Graph study](https://arxiv.org/pdf/2608.04278), file-level tracking flagged about 88 of 96 behaviours when only about 17 were affected.
- **Unprovable is a real outcome.** When something an obligation depends on has changed and its new state cannot be checked, the obligation is reported as unprovable and never guessed. The three-way split of unaffected, affected and unprovable is EA-Graph’s.
- **Orphan work is flagged.** Code that advances no obligation is reported to the reviewer and the owner.
- **Only the owner waives.** No agent can close an obligation without evidence.

### Drift, as numbers

| Metric | Meaning |
| --- | --- |
| Evidenced share | Obligations currently evidenced, out of all obligations |
| Violations | Obligations a check has shown to be broken |
| Decay | Obligations that lost their evidence in the last ten steps |
| Orphan share | Changed code that traces to no obligation |

These four numbers are reported after every step and in the daily digest.

### Fully built

The build is finished when every obligation is evidenced or waived by the owner, and not when the plan runs out of steps.

### Owner sign-off on obligations

The owner signs the obligations file as well as the charter, because every drift number depends on how the charter was compiled.

- **Format.** One plain-text file in git, about 20 to 40 entries. Each entry has a stable id, the charter passage it derives from quoted word for word, a check type, and one concrete pass or fail example.
- **Invented requirements.** An entry with no charter passage is tagged inferred and cannot block until the owner approves it.
- **Ambiguities** are recorded as open questions, not guessed.
- **Coverage.** Every charter sentence maps to at least one obligation or is marked not checkable.
- **Changes.** The owner reviews only the diff, and every drift number records the hash of the signed file.
- **Catching inventions.** The charter is compiled twice independently and the disagreements are shown to the owner.

Through M4 the ledger is this signed list and nothing more. Function-level evidence tracking is deferred, as the roadmap sets out.

## Architecture

The facilitator is one long-running daemon with a command-line client, built as an event-driven core surrounded by replaceable parts. Every part talks to the core through typed events, so any of them can be swapped without touching the rest.

```mermaid
flowchart TB
    human[Human<br/>command line, dashboard, notifications]
    subgraph daemon [Facilitator daemon]
        core[Orchestrator<br/>step state machine, budgets, decisions]
        parts[Plan store, policy, verification,<br/>review, improvement]
        store[(Event store<br/>append-only log in SQLite)]
        gateway[Agent gateway<br/>ACP and headless adapters]
        space[Workspace<br/>clones, sandbox, executor]
        core <--> parts
        core --> store
        core <--> gateway
        core <--> space
    end
    human <-->|commands and answers,<br/>questions and digests| core
    gateway <--> worker[Worker agent]
    gateway <--> reviewer[Reviewer<br/>model or agent]
    space <--> repo[Git repository<br/>one clone per session]
    space <--> remote[Remote executor<br/>sandboxed checks over SSH]
```

The human and the agents never talk to each other directly. Everything passes through the orchestrator and is written to the event store.

| Component | Responsibility |
| --- | --- |
| Orchestrator | Runs the step state machine, owns all state transitions, enforces budgets. The only component that writes run state. |
| Plan store | Holds plans, steps, dependencies and the backlog. Validates plan edits. |
| Agent gateway | Starts and talks to worker and reviewer agents. ACP client plus headless adapters behind one interface. |
| Workspace manager | Creates one separate clone per session, takes a snapshot at every stop, imports verified work into the trusted repository as one commit per verified stop, rolls the clone back when asked, and deletes it when the session ends. |
| Sandbox | Runs agents and checks inside a container with a restricted filesystem and network. |
| Policy engine | Answers agent permission requests, applies retry and escalation rules, guards protected files. |
| Verification engine | Builds the evidence bundle: diff analysis, checks, static signals, test-integrity checks, claim audit. |
| Executor | Runs check commands inside the sandbox image, on this machine or on a remote one over SSH, with timeouts and log capture. |
| Reviewer service | Builds the review context, calls the reviewer, validates the verdict against its schema. |
| Notifier | Sends escalations, milestones and digests to the human, and receives answers. |
| Event store | Append-only log of everything that happened, plus the tables derived from it. SQLite. |
| Improvement engine | Retrospectives, playbook curation, replay benchmark, canary tests, routing statistics, experiments. |
| Interfaces | Command line, local web dashboard, and the notification channel. |

### Design rules

- **The orchestrator is deterministic.** Models produce proposals; plain code decides state transitions from validated, structured output.
- **Everything is an event.** State is rebuilt from the event log after a crash, and the same log feeds the improvement engine.
- **Agents are untrusted.** Agent output, repository content and tool results are data. Nothing an agent says is executed as a facilitator command.
- **Checks come from config only.** A worker cannot add, remove or redefine the commands that judge it. Only protected config can gate acceptance; reviewer-written checks stay quarantined and advisory until validated.
- **Every model is replaceable.** Any role can move to another model, cloud or local, at any time. Trust stays with the model that earned it.
- **Helper models only advise.** They may suggest, rank or speed things up. They never override a verifier verdict or the orchestrator’s decision.

## Agent integration layer

ACP is the primary integration because it gives one structured, two-way channel to every supported agent. Headless command-line mode is the fallback for agents or situations where ACP fails.

### ACP client

The facilitator acts as the ACP client and starts each agent as a subprocess. Messages are JSON-RPC 2.0, as described in the [ACP protocol overview](https://agentclientprotocol.com/protocol/overview).

| Direction | Method | Use in the facilitator |
| --- | --- | --- |
| To agent | `initialize` | Negotiate version, read the agent’s capabilities into its adapter profile. |
| To agent | `authenticate` | Only if the agent demands it. How credentials reach a sandboxed agent is set out under Safety and sandboxing. |
| To agent | `session/new` | Start the session, rooted in its clone. |
| To agent | `session/prompt` | Send the step brief or the revision feedback. |
| To agent | `session/load`, `session/resume` | Continue a session after a restart, when the agent advertises the capability. |
| To agent | `session/set_mode` | Put a reviewer agent in its read-only or plan mode, where one exists. |
| To agent | `session/cancel` | Stop a turn on timeout, budget breach or human stop. |
| From agent | `session/update` | Stream of message chunks, tool calls, plans and usage. Normalized into facilitator events. |
| From agent | `session/request_permission` | Routed to the policy engine, which allows, denies or escalates. |
| From agent | `fs/*`, `terminal/*` | Optional. See the decision below. |

**Decision: do not advertise the `fs` and `terminal` client capabilities in version 1.** Agents then use their own file and shell tools inside the sandbox. Several agents ignore these client capabilities anyway, so relying on them would give uneven coverage. The source of truth for what changed is always the git diff, never the event stream.

### Agent matrix

| Agent | ACP route | Headless fallback | Notes |
| --- | --- | --- | --- |
| Claude Code | `claude-agent-acp` adapter | `claude -p --output-format stream-json`, `--resume` | Adapter wraps the Claude Agent SDK. |
| Codex CLI | `codex-acp` adapter | `codex exec --json` (JSON Lines events) | Resume through the `resume` subcommand. |
| Qwen Code | `qwen --acp` | `qwen -p --output-format stream-json` | Route for local Qwen models through an OpenAI-compatible endpoint; confirm in the spike. |
| Kimi Code | `kimi acp` | To confirm in the spike | The older Kimi CLI is archived; target Kimi Code. |
| Gemini CLI | `gemini --acp` | `gemini -p --output-format stream-json` |  |
| OpenCode | `opencode acp` | `opencode -p` | Useful front end for arbitrary local models. |

Launch commands are from the [ACP agent directory](https://agentclientprotocol.com/overview/agents). Any other agent in the ACP registry is added with a config entry and no code.

### Adapter interface

Every agent, ACP or headless, sits behind the same interface. Nothing above this layer knows which agent is running.

```python
class AgentAdapter(Protocol):
    profile: AgentProfile  # name, version, capabilities, cost model

    async def start(self, workdir: Path, env: Mapping[str, str]) -> None: ...
    async def new_session(self, mode: SessionMode) -> SessionId: ...
    async def resume_session(self, session: SessionId) -> bool: ...  # False if unsupported
    def prompt(
        self, session: SessionId, content: list[ContentBlock]
    ) -> AsyncIterator[AgentEvent]: ...
    async def answer_permission(self, request_id: str, outcome: PermissionOutcome) -> None: ...
    async def cancel(self, session: SessionId) -> None: ...
    async def stop(self) -> None: ...
```

`AgentProfile.capabilities` records what the agent can do: session resume, operating modes, usage reporting, plan updates, permission requests, image input. The orchestrator degrades gracefully when a capability is missing. For example, no resume means a fresh session seeded with a state summary.

### Normalized events

| Event | Carries |
| --- | --- |
| `message_chunk`, `thought_chunk` | Agent text, kept for the trace and the handoff parser. |
| `tool_call_started`, `tool_call_updated` | Tool kind (read, edit, execute, search, fetch), target path or command, status, output excerpt. |
| `plan_updated` | The agent’s own to-do list, shown on the dashboard. |
| `permission_requested` | Tool call, options offered, and the policy engine’s answer. |
| `usage` | Tokens and cost, when the agent reports them. Otherwise estimated. |
| `turn_ended` | Stop reason: finished, cancelled, refused, token limit, error. |

### Headless adapters

A headless adapter starts the command once per attempt, parses its JSON stream into the same events, and resumes with the agent’s own session flag. It cannot answer permission requests mid-turn, so the permission policy is set up front through the agent’s flags and the sandbox does the enforcing.

### Conformance suite

Each adapter must pass the same scripted test before it is trusted: start, a trivial edit, a denied permission, a cancel mid-turn, a resume, and a forced crash. The suite runs on every agent version bump, because these command-line tools change often.

## Models and qualification

Every model can be replaced at any time, cloud or local, in every role. A replacement does not inherit the trust its predecessor earned: it is measured first.

### Roles

Each role names its model separately, and one model may fill several roles.

| Role | What it does | What a swap resets |
| --- | --- | --- |
| Worker | Writes the code | Its success rate and false-claim rate |
| Check writer | Turns requirements into checks | The verifier’s count of labelled stops |
| Reviewer | Judges the step. The second look at checks is switched on for a model only if it passes for that model | The verifier’s count of labelled stops |
| Proofreader | Looks for missing pieces, and for features that do less than the charter intends. Its findings are notes for the owner | The share of its notes that the owner acts on |
| Retrospective | Proposes lessons after each step | Nothing. Each lesson is tested on its own |

### Connections

- **OpenAI-compatible endpoint.** One layer reaches Ollama, llama.cpp, vLLM, LM Studio and most cloud providers.
- **Native Anthropic and OpenAI.** Used where the shared layer would lose features.
- **Coding agents.** Claude Code, Codex and others are workers, so they connect through the agent interface. The model behind an agent is configured separately where the agent allows it.

### Capability profile

When a model is added, the facilitator reads its limits where the server reports them and tests the rest. The profile holds context length, structured output, tool calling, thinking mode, speed and price. Prompts, time limits and context size are set from it. A model that lacks something a role needs is refused for that role, with the reason.

### Placement

- Each role is placed on this machine, another machine of the owner’s, or a cloud provider.
- Whether a cloud model may be used is a project setting. Verifying roles use local models by default, and a project that has not chosen is asked before its first run.
- A project that forbids cloud models refuses to start with one in any role.

### Qualification

A model added to a role, or swapped into one, first runs a qualification suite: fixed tasks, clean controls and seeded defects.

1. The suite runs outside any project, so no project code is needed or exposed.
2. The result is a stored scorecard for that model in that role. It covers catches, misses, false alarms, correct work passed, time and cost, each with its sample size. For a worker it covers success and false claims.
3. The owner sees the scorecard beside that of the current model and decides on the swap.
4. A new verifier model starts in shadow mode on every project, with its count at zero. A good scorecard does not shorten that, because the suite is not the project.

Rules that keep scorecards fair:

- **What counts as a new model.** Any change of version, quantization, thinking mode, sampling settings or prompt gets a new scorecard. Dated versions of cloud models are pinned where the provider offers them.
- **Same suite only.** Scorecards name the suite version and are compared only within it.
- **A public part and a hidden part.** The public part lets others repeat the method. The hidden part never enters the repository, and only its scores are published.
- **The hidden part wears out.** Running it on a cloud model shows it to that provider, and tuning on it spoils it. Its use is logged, and worn tasks are moved to the public part and replaced.
- **Mixed authorship.** The wrong work comes from several worker models, so that no verifier is judged only on the mistakes of one.

### Local models, found and tuned automatically

Local models are the default for every verifying role: check writer, reviewer and proofreader. That keeps the tool free to run, private, and usable with any coding agent. It gets built after the verifier gate is decided, because tuning needs a verifier that can pass.

- **Find.** At startup the tool looks for local model servers such as Ollama, llama.cpp and LM Studio, lists their models, and reads the GPU memory and RAM. It checks other machines only if the owner has named them, and never scans the network.
- **Tune.** For each role it tries the models and settings that fit the hardware: thinking on or off, number of samples, context size and compression. It tunes on one set of tasks and is judged on a separate set that tuning never sees. Any change starts a new scorecard.
- **Say so when nothing passes.** If no local setup clears the bar for a role, the tool says so plainly and offers the choices: a cloud model if the project allows one, shadow mode only, or what hardware would help. It never quietly runs on the best setup that failed.

## The session and its stops

One worker session runs inside the container for the whole build, and it must pass verification at every stop before it can go on. This was decided on 21 December 2026, in place of starting a new worker for each step. The session keeps its memory of the build, and the container keeps its protection.

### What happens at a stop

1. The worker’s turn ends, or the facilitator ends it.
2. The facilitator freezes the container, so nothing changes while it looks.
3. It copies the files out as a snapshot and verifies that copy in separate check containers.
4. Code decides the verdict: done, not done or unproven.
5. Done: the facilitator commits the snapshot to the run branch and sends the next step into the same session.
6. Not done: numbered feedback goes into the same session.
7. Unproven: the facilitator names each untested requirement and sends the step back once, asking for the missing tests. If it is still unproven, the work is committed with the mark \[unproven\], the build goes on, and the final report lists it for the owner. A test the session wrote does not clear the mark by itself.

### Four conditions

| Condition | Rule |
| --- | --- |
| The facilitator owns the stop | Verification is started from outside the container, on every stop. The session has no command to start, skip, configure or end it, and it gets no further prompt until there is a verdict. |
| Work between stops is capped | A stop is forced after 45 minutes or 400 changed lines, whichever comes first. The facilitator does the timing and counting itself, from outside the container, and never relies on what the session reports. These are starting values, to be tuned from the working, verifying and frozen times recorded at every stop. The turn is cancelled, because the protocol has no way to ask a working agent to wrap up. Unfinished files stay in place, and the session carries on from them after the check. |
| Every verified stop is a commit | Each is one commit on the run branch, marked if it is unproven, made by the facilitator in the trusted repository, so a bad stretch can be rolled back alone. Snapshots of unverified stops are kept apart, for evidence only. |
| A stuck session is restarted | When stuck detection fires, or the session drifts from the charter, the facilitator ends it and starts a new one from the last verified commit. The new session gets a summary built by code from the ledger, the open findings and the decision records, not from the old session’s own account. |

### Shadow mode comes first

On a new project the verifier starts in shadow mode: it judges and records every stop, but tells the session nothing and changes nothing. In its first test it rejected about 1 in 5 correct runs, so acting at once would send good work back repeatedly.

- The owner labels the stops. Older project tests that break settle a stop as wrong, and held-back tests the owner approved settle it either way. The owner judges the rest from a short summary, with the verdict hidden until the answer is saved.
- The verifier may act only when two separate claims hold:
  - **The setup is good in general.** It has passed the sealed set, across many projects: with 95% confidence it calls fewer than 1 in 20 wrong pieces done.
  - **It can be trusted on this project.** It has judged at least 20 correct stops and rejected no more than 1 in 20. On real wrong stops it shows with 95% confidence that it calls fewer than 1 in 5 done (17 with none, 29 with one, 40 with two, because the count is looked at after every stop), and it caught at least half. And on faults planted in copies of this project's own verified work, a test that holds however often one looks shows with 95% confidence that it calls fewer than 1 in 20 done (74 without a miss, 123 with one). Those that got past the project's own tests must also meet the bar for real wrong stops. The [full rule](two-shapes.md#shadow-mode-comes-first) says why, and how the owner settles the unclear ones.
- Planted and real faults are reported apart and never added up. Stops that broke the older tests do not count towards the real wrong ones, because the verifier runs those tests too.
- It returns to shadow mode, and starts the count again, if it rejects more than 3 of the last 30 correct stops, or calls done more than 1 of the last 20 real wrong ones or of the last 20 planted ones. Changing the verifier, including any model in it, also starts the count again.

### What this costs

The owner’s build session lives in the facilitator’s container and not in an ordinary terminal. A session started outside it cannot be stopped or isolated, so it is not supported in version 1.

### Limits found in M0

- A cancelled turn can still have changed files, so a forced stop is verified like any other.
- Claude Code continues after a refused permission. Codex ends its turn, which must not be read as a finished step.
- Codex cannot start its own command sandbox inside the container. It works with that sandbox off, and then asks no permission at all, so the container is the only protection.

## Step loop

Every step moves through the same state machine, and only an accepted verdict backed by passing hard checks lets the plan advance.

```mermaid
flowchart LR
    prepare[Prepare] --> brief[Brief] --> work[Worker turn] --> verify[Verify evidence]
    verify -->|gates pass| review[Reviewer verdict]
    verify -->|hard failure| brief
    review -->|accept| commit[Accept and commit] --> retro[Retrospective] --> next[Next step]
    review -->|revise| brief
    review -->|escalate| human[Human decides]
    human -->|answer| brief
```

A hard failure returns to the worker without a review. A revise verdict returns with numbered feedback. An escalation waits for the human, whose answer re-enters at the brief.

| State | What happens | Leaves to |
| --- | --- | --- |
| `pending` | Waiting for dependencies to be accepted. | `preparing` |
| `preparing` | Start from the last verified commit in the session’s clone, creating the clone if this is the first step. Run baseline checks on the base commit, cached by commit hash. | `briefing`, or `blocked` if the baseline is broken |
| `briefing` | Compose the message for this attempt and send it into the running session. | `working` |
| `working` | Worker turn, up to the next stop. Events stream in, permissions are answered, the cap on work between stops is watched. | `verifying`, `escalated` on a policy stop, `failed` on a crash past the retry limit |
| `verifying` | Build the evidence bundle. | `reviewing`, or straight back to `briefing` on a hard failure |
| `reviewing` | Reviewer produces a verdict. | `accepted`, `briefing` for a revision, or `escalated` |
| `escalated` | Waiting for the human. Other independent steps may continue. | Any state the answer selects |
| `accepted` | Commit the verified snapshot to the run branch, file backlog items, run the retrospective. | Next step |
| `blocked`, `failed` | Terminal for this run until a human acts. | Manual retry |

### The brief

The brief is assembled by code from structured parts, in a fixed order, so it can be versioned and tested:

1. Role and ground rules: stay in scope, do not edit protected files, do not weaken tests, ask rather than guess.
2. The step: goal, acceptance criteria, allowed paths, definition of done.
3. Plan context: where this step sits, summaries of accepted earlier steps it depends on.
4. Standing decisions: human answers from earlier escalations that apply here.
5. Playbook entries: the few most relevant lessons for this worker, language and step type.
6. For a revision: the consolidated feedback, numbered, with evidence.
7. The handoff format the worker must end with.

### The handoff

The worker ends each attempt with a short structured report: what changed and why, how it tested the change, what it did not do, known gaps, and questions. The verification engine audits each claim. A missing or malformed handoff is not a failure; the diff still speaks for itself.

Each claim in the handoff must carry its own evidence: a test that failed before and passes now, a command with its output, or a file and line. A claim with no evidence is recorded as unsupported.

The handoff also lists every intended change in behaviour. The verification engine then generates differential tests between the previous build and the new one, in the manner of [Testora](https://arxiv.org/html/2503.18597v3), and flags any observed change that was not claimed. In a [study of agent patches](https://arxiv.org/pdf/2611.34875), about 11% of code units were unneeded, and about 45% of the unneeded units probed were unrequested changes in behaviour.

### Hard-failure short circuit

If the build breaks, a previously passing test now fails, or a protected file was changed, the attempt returns to the worker without a review. This saves reviewer cost and gives the worker an unambiguous message.

### Parallelism

Steps with no dependency between them may later run at the same time, each in its own session with separate clones, up to a configured limit. Their branches merge into the run branch one at a time, and a merge conflict reopens the later step with the conflict as its feedback. Version 1 ships with the limit set to one.

## Verification engine

The verification engine produces the evidence bundle using only the repository and commands defined in config, so its output does not depend on anything the worker said.

| Evidence | How it is gathered | Hard gate |
| --- | --- | --- |
| Diff | `git diff` from the step’s base commit: files, line counts, renames, binary and large files. | Empty diff on a step that required changes |
| Scope | Changed paths compared with the step’s allowed paths. | Changes to protected files |
| Build and type check | Configured commands, with exit code and trimmed logs. | Failure |
| Tests | Configured suites, compared with the baseline run on the base commit. | A test that passed at baseline now fails |
| Lint and format | Configured commands, new violations only. | Configurable |
| Test integrity | Deleted, skipped or disabled tests; removed assertions; edits to test config; coverage change on touched files; the list of collected test ids compared with the baseline. | Deleted or skipped tests without a matching instruction in the step |
| Static signals | New `TODO`, `FIXME`, stubs, placeholder returns, hard-coded sample data, commented-out code, debug output. | No, passed to the reviewer |
| Dependencies | Added, removed or upgraded packages; lockfile drift. | Configurable; default asks the human for new dependencies |
| Secrets scan | Scanner over the diff. | Any hit |
| Acceptance probes | One probe per acceptance criterion: a command, a named test, or a marker that the reviewer must judge it. | A failing command or test probe |
| Runtime smoke | Optional script that starts the app and exercises it. | Configurable |
| Claim audit | Each handoff claim marked verified, unverified or contradicted by the evidence above. | No, passed to the reviewer |

### Baselines and flaky tests

Checks run on the base commit first, so pre-existing failures are never blamed on the worker. A test that fails once and passes on rerun is tagged flaky, recorded with its history, and excluded from hard gates until a human or a later step fixes it.

### Protected files

Files that define or influence how the work is judged are protected by default: the facilitator config, CI definitions, build scripts named in checks, and every test harness file. For Python that means `pytest.ini`, `conftest.py` at any depth, `pyproject.toml`, `setup.cfg` and `tox.ini`. For JavaScript it means `package.json`, the test runner config and `tsconfig`. `facilitator init` proposes the list for the detected stack.

Some of these files change in normal work, such as `package.json` when a dependency is added, so a step can unlock them by name. A change to an unlocked harness file is then classified from its diff. Dependency entries go to the dependency gate. Changes to scripts, test settings, plugins or collection rules stop for human approval. The collected test ids are compared with the baseline on every attempt, so tests that silently stop being collected are caught even when no protected file changed.

### Deep checks

High-risk steps add slower evidence: mutation testing on touched files, a wider integration suite, performance comparison against the baseline, and a security scanner. These run on the remote executor when one is configured, so a long suite does not tie up or get killed on the working machine.

### Output

The bundle is a JSON document plus log files on disk. Every item has a stable evidence id, and reviewer findings must cite those ids.

## Reviewer

The reviewer judges the evidence and the code, not the worker’s account of it, and returns a structured verdict that plain code can act on.

### Two reviewer modes

| Mode | How it works | Best for |
| --- | --- | --- |
| API mode | The facilitator calls a model directly and gives it read-only tools: read file, search, list, show diff hunk, read evidence item. | Lowest cost, tightest control over context. Default. |
| Agent mode | The reviewer is itself a coding agent over ACP, in a read-only checkout with edit and shell-write permissions denied. | Using any agent as reviewer, for example Codex reviewing Claude Code, or a deep investigation. |

Agent mode makes the reviewer side agent-agnostic for free, since it reuses the same gateway.

### What the reviewer sees

- The step: goal, acceptance criteria, allowed paths.
- The evidence bundle, with evidence ids.
- The diff, chunked by file when large, with the ability to open surrounding code.
- The handoff, labelled as unverified claims, with the claim audit beside it.
- Plan context and standing decisions.
- Reviewer playbook entries relevant to this language and step type.

The reviewer also receives the execution record: the commands the worker ran, their output and the files it touched. Reports alone lose too much. In the [CTXGAP study](https://arxiv.org/pdf/2610.20003), an observer recovered 52% of an agent’s task state from its reports, 74% when terminal output was added, and 93% from the agent’s full recorded context. The reviewer’s view sits between the last two, so it should not be expected to reach 93%.

What stays hidden by default is the worker’s own justification of its work, so the reviewer forms its view from what happened and not from the argument for it.

### The four passes

1. **Goal.** Each acceptance criterion is rated met, partly met or not met, with evidence. Anything rated from judgment alone says so.
2. **Correctness.** Bugs, regressions, unhandled errors, unsafe changes, security problems, mismatches between the diff and the handoff.
3. **Squeeze.** What more this step could give in function, quality of life and reliability. Each idea carries a value and effort estimate.
4. **Holes.** Stubs, missing cases, missing tests, unbuilt features the plan implies, drift from the plan.

### Verdict schema

```json
{
  "decision": "accept | revise | escalate",
  "confidence": 0.0,
  "criteria": [
    {"id": "AC-2", "status": "met | partial | unmet", "evidence": ["ev-test-014"], "note": ""}
  ],
  "findings": [
    {
      "id": "F-1",
      "pass": "goal | correctness | squeeze | holes",
      "severity": "blocker | major | minor | idea",
      "category": "bug | regression | security | missing-test | stub | scope | ux | reliability | performance | maintainability",
      "location": {"path": "", "start_line": 0, "end_line": 0},
      "evidence": ["ev-diff-003"],
      "problem": "",
      "required_action": "",
      "value": "high | medium | low",
      "effort": "S | M | L",
      "disposition": "fix-now | backlog | ask-human"
    }
  ],
  "escalation": {"question": "", "options": [], "recommendation": ""},
  "summary": ""
}
```

A verdict that fails schema validation, cites an unknown evidence id, or points at a file outside the repository is rejected and the reviewer is asked once to repair it. A second failure escalates.

### How code turns a verdict into a decision

| Step | Condition | Outcome |
| --- | --- | --- |
| Before the table | The step is high-risk, reviewer confidence is below the threshold, and no second review exists yet | Get one second review, once. Keep both verdicts’ findings, marking any finding only one reviewer raised as split. Confidence is not read again. |
| 1 | Either verdict is escalate, or any finding is marked `ask-human` | Escalate. Code never downgrades a reviewer’s escalation. Unrelated fixes may continue in parallel. |
| 2 | A blocker or major finding is still split between the two reviewers after one revision | Escalate |
| 3 | Any blocker or major finding, or any criterion rated unmet or partial by either reviewer | Revise if revision budget remains. Otherwise escalate with the open findings listed; never accept automatically. |
| 4 | The verdict is revise, but no finding or criterion supports it | Ask the reviewer once to name the blocking item, then apply rule 3 or escalate |
| 5 | Otherwise | Accept. Items marked `fix-now` with effort S may get one polish round if the policy allows; the rest go to the backlog. |

The table always terminates. Each attempt allows at most one second review and one clarification, each guarded by a flag that is set once and never cleared. Every rule ends in accept, escalate or revise, and each revise spends one unit of a finite budget. A partial criterion counts as unmet, and only the human can waive a criterion. There is no adjudicator model: where two reviewers cannot be reconciled, the owner and the executable checks decide. Studies of judge panels found that added judges contribute little beyond the best single one, so the stricter verdict is kept and reviewers are calibrated per model on a labelled audit set, since some models over-reject. An exhaustive test covers every combination of verdict, worst severity, criteria status, confidence and remaining budget.

### Review depth

| Tier | When | What runs |
| --- | --- | --- |
| Light | Small diff, low-risk paths, worker with a good record on this step type | One reviewer, passes 1 and 2, short squeeze pass |
| Standard | Default | One reviewer, all four passes |
| Deep | Step marked critical, sensitive paths (auth, payments, migrations, data deletion), large diff, low confidence | Two reviewers with the stricter verdict kept, deep checks |

The tier is chosen by a risk score computed from diff size, paths touched, the step’s risk level and the worker’s history. The weights are config, and tuning them is one job of the improvement engine.

### Keeping the reviewer honest

- Every finding must cite evidence, and every accept must rate every criterion.
- Whether the reviewer should come from a different model family than the worker is a question to test, not a rule. Shared blind spots argue for it, but the one direct comparison found, in Who Verifies the Builder?, had the other-provider verifier catching fewer faults.
- Reviewer accuracy is measured with seeded defects and tracked outcomes. See the self-improving loop.

### Manufactured checks

A finding that can be expressed as a check must be delivered as one, because model judgment alone is a weak correctness signal. In the [BOBA benchmark](https://arxiv.org/pdf/2611.02207), lenient model reviewers passed 77 to 95% of wrong implementations, while one real failure signal with a repair round lifted chain completion from 51% to 59%.

- The reviewer writes tests and properties from the step’s goal and its obligations, without reading the worker’s tests.
- A new check counts only once it is validated: it must pass the validation ladder set out below. [Meta’s ACH system](https://ar5iv.labs.arxiv.org/html/2501.12862) works in this order, generating undetected faults first and then the tests that catch them.
- A validated failing check goes to the worker as the feedback item, as a counterexample: the guarantee it violates and the input that triggers it, never the test code. BOBA found that saying what failed works better than a bare rejection.
- For each obligation, an adversary tries to build a variant that violates it while every current check still passes. A surviving variant shows the obligation is unguarded and demands a new check.
- Functions marked critical can require a machine-checked proof. Dafny is the first target: off-the-shelf models reached 82% success there in the [vericoding benchmark](https://arxiv.org/abs/2509.22908v1), against 44% in Verus and 27% in Lean.
- Tracked metric: the share of blocker and major findings delivered as validated checks.

### Quarantine and validation of reviewer-written checks

Reviewer-written checks keep both standing rules by a separate route: only protected config can gate acceptance, and the reviewer stays read-only on the workspace.

- The reviewer emits a check as data into a store the facilitator owns. The worker cannot read that store, and cannot invoke, configure or stop the reviewer.
- Facilitator code runs quarantined checks in their own no-network sandbox against a read-only snapshot of the step.
- A quarantined check is advisory. It can gate only after it passes the ladder below or the owner signs it, at which point facilitator code promotes it into the protected set.

The validation ladder, in order:

1. **It runs.** A check that cannot be collected or executed is rejected as evidence and never counted as a failure.
2. **It is deterministic** across repeated runs.
3. **It traces** to an owner-approved obligation or example.
4. **It discriminates:** it fails on at least one seeded broken variant.
5. **It passes on known-good behaviour** where a reference exists, which covers regressions. A new feature has no reference, so its checks are property or metamorphic checks written from the specification before the reviewer sees the code, not exact expected outputs.
6. **It survives the counterexample loop.** The worker receives the violated guarantee and the falsifying input, never the test code, for at most two rounds, and may dispute by citing the specification.

A disputed check goes to the owner when the worker disputes it citing the specification, when the specification is silent on the behaviour, when two independent checks disagree, or when it still fails after two revisions. The owner’s ruling becomes an approved example.

No published work was found that measures the false-alarm rate of such a ladder on new features, and the promotion step is this project’s own design, so both are things to measure.

## Feedback, retries and escalation

A revision goes back to the worker as one consolidated, numbered message, and the loop is bounded so two models can never argue indefinitely.

### Feedback format

Each item names the file and lines, states the problem, quotes the evidence, and says what done looks like. Vague requests such as “improve error handling” are rejected by a lint on the reviewer’s output. The worker must answer every item as fixed or disputed with a reason.

### Disputes

A worker may dispute a finding. The reviewer reconsiders once, with the worker’s reason and fresh evidence. If the reviewer withdraws, the finding is recorded as a false positive. If it holds, the item escalates to the human. Both outcomes feed reviewer calibration.

### Budgets

| Budget | Default | On breach |
| --- | --- | --- |
| Revision rounds per step | 3 | Escalate |
| Worker tokens per step | Set per risk level | Cancel the turn, escalate |
| Time between stops | 45 minutes | Force a stop and verify |
| Changed lines between stops | 400 | Force a stop and verify |
| Cost per run and per day | Set in config | Pause the run, notify |
| Agent crashes per step | 2 | Mark failed, notify |

### Stuck detection

The orchestrator declares a step stuck, without waiting for the budget, when any of these hold:

- The same finding survives two revisions.
- The set of failing checks is unchanged across two attempts.
- Successive diffs are nearly identical, or alternate between two states.
- The worker’s turn ends with no file changes twice in a row.

### Recovery ladder

A stuck step climbs this ladder one rung at a time before a human is asked:

1. **Fresh** session. End the session and start a new one from the last verified commit, with a clean summary built by code: the step, the open findings and the standing decisions. Long sessions degrade, and this alone often clears the problem.
2. **Different approach.** Ask the reviewer for a short alternative plan for the step and brief the worker with it.
3. **Stronger worker.** Hand the step to the next agent in the configured ladder, for example from a local Qwen model to Claude Code or Codex.
4. **Human.** Escalate with the full history.

The ladder also runs in the cheap direction: routine steps start on the least expensive worker that has a good record for that step type.

### Escalation triggers

- Budget or ladder exhausted.
- An unresolved dispute.
- An ambiguous or contradictory requirement.
- A permission request the policy marks as ask.
- A needed change outside the step’s allowed paths, or to a protected file.
- A proposed plan change: a new step, a reordering or a dropped step.
- A new dependency, a schema migration or a large deletion, where configured.
- Missing credentials or external access.

### Escalation packet

Every escalation contains one question, two to four options, the facilitator’s recommendation with its reason, the evidence, and what happens by default if no answer comes. Options are numbered so the human can answer with a single digit from a phone.

### Decision records

Each answer is stored with its scope: this step, this project or everywhere. Before escalating, the orchestrator checks for a matching record, so the human is not asked the same thing twice. Records are visible, editable and revocable.

## Data model and storage

State lives in one SQLite database in write-ahead mode plus a directory of files, both on the local machine. SQLite is enough for a single-user daemon and makes backup a file copy.

### Tables

| Table | Key fields |
| --- | --- |
| `projects` | id, repo path, config hash, default worker, default reviewer |
| `plans` | id, project, version, status, source file hash |
| `steps` | id, plan, order, title, goal, acceptance criteria, allowed paths, unlocked protected files, dependencies, risk, type tags, state |
| `runs` | id, plan, run branch, started, ended, status, totals |
| `attempts` | id, step, run, number, worker agent and version, session id, base commit, head commit, started, ended, stop reason, tokens, cost |
| `events` | id, run, step, attempt, timestamp, type, payload. Append-only. |
| `evidence` | id, attempt, kind, status, summary, file path, hard-gate flag |
| `verdicts` | id, attempt, reviewer and version, tier, decision, confidence, prompt version, playbook version, raw JSON |
| `findings` | id, verdict, pass, severity, category, location, disposition, outcome |
| `escalations` | id, step, trigger, packet, sent, answered, answer |
| `decisions` | id, scope, question fingerprint, answer, created, revoked |
| `backlog` | id, project, source finding, title, value, effort, status |
| `playbook_entries` | id, scope, audience, text, source events, measured effect, holdout sample size, status, version added |
| `prompt_versions` | id, kind, content hash, parent, created by, status |
| `experiments` | id, candidate, baseline, benchmark, metrics, result, promoted |
| `canaries` | id, attempt, defect class, injected patch, caught, finding id |
| `worker_stats` | agent, step type, language, attempts, first-pass accepts, rounds, cost, escaped defects |

`findings.outcome` is filled in later and is the most valuable column for self-improvement: fixed and valid, withdrawn as false positive, deferred, overridden by the human, or confirmed by a later escaped defect.

The charter and its ledger add three tables: `charters` (version, text, owner sign-off, date), `obligations` (id, charter version, text, source passage, status, last verified commit) and `obligation_evidence` (obligation, evidence id, the functions that evidence exercised, and their content hashes).

### Files

```text
<repo>/.facilitator/
  facilitator.yaml        # project config, committed
  plan.yaml               # the plan, committed
  playbook/               # project-scoped lessons, committed, human-readable
  checks/                 # optional custom check scripts, protected

~/.local/share/facilitator/
  state.db                # SQLite
  runs/<run>/<step>/<attempt>/
    brief.md              # exactly what the worker was sent
    events.jsonl          # raw agent event stream
    diff.patch
    evidence/             # logs and JSON per check
    verdict.json
    handoff.md
  playbook-global/        # cross-project lessons, its own git repo
  prompts/                # versioned prompt templates, its own git repo
  benchmark/              # replayable tasks built from history
```

### Plan file

```yaml
plan: stage-3-sync-engine
steps:
  - id: s3-04
    title: Conflict resolution for concurrent edits
    goal: Two clients editing the same record converge to the same state.
    type: [backend, concurrency]
    risk: high
    depends_on: [s3-02, s3-03]
    allowed_paths: [src/sync/**, tests/sync/**]
    acceptance:
      - id: AC-1
        text: Concurrent edits to different fields both survive.
        probe: {test: tests/sync/test_merge.py::test_disjoint_fields}
      - id: AC-2
        text: Concurrent edits to the same field resolve by last-writer-wins with a logged conflict.
        probe: {test: tests/sync/test_merge.py::test_same_field}
      - id: AC-3
        text: The merge function has no hidden global state.
        probe: {judge: reviewer}
```

Plans can be written by hand or drafted by `facilitator plan` from a written spec, with human approval before a run. Plan changes proposed during a run go to the backlog or to an escalation, never straight into the plan.

### Crash recovery

Every state transition is written to `events` before its side effects start. On restart the orchestrator replays the log, finds each step’s last durable state and resumes: a step in `working` resumes or restarts its attempt, a step in `verifying` reruns checks, a step in `reviewing` rereads a stored verdict or asks again.

## Configuration

One YAML file per project defines the agents, the checks, the policies and the budgets. Agent names and model ids below are placeholders to be set at install time.

```yaml
version: 1

agents:
  claude-code:
    transport: acp
    command: [npx, "@agentclientprotocol/claude-agent-acp"]
    fallback: {transport: headless, command: [claude, -p, --output-format, stream-json]}
    credentials: {mode: proxy, provider: anthropic}        # proxy | login_mount | none
  codex:
    transport: acp
    command: [npx, "@agentclientprotocol/codex-acp"]
    credentials: {mode: proxy, provider: openai}           # login_mount is for attended runs only
  qwen-local:
    transport: acp
    command: [qwen, --acp]
    credentials: {mode: none}
    # localhost inside the container is the container itself,
    # so the local model server is reached through the host gateway.
    env: {OPENAI_BASE_URL: "http://host.containers.internal:11434/v1"}

cloud_models: forbid                          # allow | forbid, no default

models:                                         # any number, each usable in any role
  local-large:
    api: openai_compatible                      # openai_compatible | anthropic | openai
    base_url: "http://127.0.0.1:11434/v1"
    model: <model-id>
    place: local                               # this machine | a named machine | cloud
    settings: {thinking: true}                  # part of the model’s identity

roles:
  worker_ladder: [qwen-local, claude-code]     # cheapest first, climb when stuck
  check_writer: {model: local-large}
  reviewer:
    mode: api                                   # api | agent
    model: <reviewer-model-id>
    second_reviewer: {mode: agent, agent: codex}   # used on the deep tier
  retrospective: {model: <small-model-id>}

checks:                                         # every check runs in a sandbox container
  build:      {run: [make, build],      timeout: 10m, gate: hard}
  typecheck:  {run: [make, typecheck],  timeout: 5m,  gate: hard}
  unit:       {run: [make, test],       timeout: 20m, gate: hard, baseline: true}
  lint:       {run: [make, lint],       timeout: 5m,  gate: soft, new_only: true}
  integration:
    run: [make, test-integration]
    timeout: 90m
    gate: hard
    tier: deep
    executor: remote

executors:
  local:
    kind: container
    image: facilitator-sandbox:latest
    network: none
  remote:
    kind: ssh
    host: build-server
    user: facilitator-ci                        # dedicated unprivileged account
    container: {image: facilitator-sandbox:latest, network: none}

protected_paths:
  - ".facilitator/**"
  - ".github/**"
  - "Makefile"
  - "pytest.ini"
  - "**/conftest.py"
  - "pyproject.toml"
  - "setup.cfg"
  - "tox.ini"
  - "package.json"
  - "jest.config.*"
  - "vitest.config.*"
  - "tsconfig*.json"

policy:
  permissions:
    read: allow
    edit: {allow_within: clone}
    execute:
      # Commands are parsed into an argument list before matching.
      # Chaining, pipes, substitution, redirection and shell wrappers are refused.
      allow:
        - {program: make,   first_arg_in: [build, test, lint, typecheck]}
        - {program: pytest}
        - {program: npm,    args_prefix: [test]}
        - {program: git,    first_arg_in: [status, diff, log, add, commit]}
      deny:
        - {program: git,    first_arg_in: [push, remote, config]}
        - {program: sudo}
      default: ask
    fetch: {default: deny}            # the agent container has no registry access
  network:
    agent_allow: [credential-proxy, "host.containers.internal:11434"]
    fetch_phase_allow: {methods: [GET, HEAD], hosts: [pypi.org, files.pythonhosted.org, registry.npmjs.org]}
    checks_allow: []
  revisions_per_step: 3
  polish_round: {enabled: true, max_effort: S}
  human_gates: [new_dependency, harness_change, schema_migration, delete_over_20_files, merge_to_main]
  parallel_steps: 1

budgets:
  per_step_usd: {low: 2, medium: 6, high: 15}
  per_day_usd: 40
  between_stops: {time: 45m, changed_lines: 400}

review:
  tiers:
    deep_when: {risk: high, paths: ["src/auth/**", "migrations/**"], diff_lines_over: 600}
    light_when: {risk: low, diff_lines_under: 60}

notify:
  channel: ntfy                # ntfy | telegram | slack | discord | email
  topic: <private-topic>
  quiet_hours: "23:00-07:00"
  digest: "08:00"

improvement:
  autonomy: L1                 # L0 observe | L1 suggest | L2 auto project scope | L3 auto with gates
  live_canary_rate: 0.1        # drift monitoring only
  bulk_canaries: {min_per_class: 50}
  playbook_holdout_rate: 0.2
  shadow_candidates: true
```

The config is validated against a schema at start, its hash is stored on every run, and the file itself is protected from the worker.

## Human interface

The human has three surfaces: a command line for control, a notification channel that works from a phone, and a local dashboard for looking closely.

### Command line

| Command | Purpose |
| --- | --- |
| `facilitator init` | Detect the stack, propose checks, write a starter config. |
| `facilitator doctor` | Verify agents are installed and logged in, run the adapter conformance suite, run baseline checks. |
| `facilitator plan <spec.md>` | Draft a plan from a written spec for approval. |
| `facilitator run [--from STEP] [--to STEP]` | Start or continue a run. |
| `facilitator status` | Current step, state, round, spend, what is waiting on the human. |
| `facilitator inbox` | List open escalations and answer them. |
| `facilitator show <step>` | Brief, diff, evidence, verdict and history for a step. |
| `facilitator pause`, `resume`, `stop` | Run control. `stop` cancels the agent turn at once. |
| `facilitator retry <step> [--worker AGENT]` | Reopen a step, optionally with another worker. |
| `facilitator backlog` | Review, promote to steps, or discard queued findings. |
| `facilitator playbook` | List, approve, edit, disable or roll back lessons. |
| `facilitator bench` | Run the replay benchmark against a candidate prompt, playbook or routing change. |
| `facilitator report` | Metrics over time: rounds, cost, escaped defects, reviewer accuracy. |

### Notifications

| Kind | When | Needs an answer |
| --- | --- | --- |
| Decision | Any escalation | Yes, numbered options, reply from the phone |
| Milestone | A stage of the plan is accepted | No |
| Trouble | Run paused on budget, agent crashing, baseline broken | Usually |
| Digest | Once a day | No: steps accepted, spend, backlog growth, lessons proposed |

The rule for interrupting is strict: a message is sent only when the run cannot make useful progress without the human, or at a milestone the human asked to hear about. Everything else waits for the digest. While one step waits on an answer, independent steps continue.

### Dashboard

A local web page served by the daemon, bound to localhost:

- **Run view:** the plan as a list, each step with its state, round count and cost.
- **Step view:** brief, live agent activity, diff with reviewer findings pinned to lines, evidence with logs, verdict history.
- **Inbox:** open escalations with options and evidence.
- **Backlog:** findings sorted by value over effort, one click to turn into a step.
- **Learning view:** playbook entries with their measured effect, experiments, reviewer accuracy and worker statistics.

### Human overrides

The human can accept over the reviewer’s objection, reject an accepted step, edit a finding, or rewrite the feedback before it is sent. Every override is recorded with a reason, because overrides are the strongest training signal the system gets.

## Safety and sandboxing

Unattended agents approve their own actions unless something else does, so the facilitator enforces limits at three independent layers: git, the sandbox and the permission policy.

### Layers

| Layer | What it guarantees |
| --- | --- |
| Session isolation | Each session works in its own full clone made from the trusted repository. The clone is the only repository the container can see. The trusted repository, its `.git` directory and its hooks are never mounted. |
| Import boundary | Verified work leaves the sandbox as plain files. The facilitator copies them out at each stop and commits them in the trusted repository itself, so the worker’s own git history is never imported. It never runs git inside a worker-touched clone on the host, so planted hooks and config cannot execute there. The clone is deleted when the session ends. |
| Run branch | Accepted work merges into a run branch. The main branch is never touched without a human gate. Every verified stop is one revertible commit. |
| Agent sandbox | The agent runs in a container that sees only its clone, a package cache and a scratch directory. No home directory, no SSH keys, no cloud credentials, no host container socket. |
| Check sandbox | Every check, on this machine or a remote one, runs in a fresh container from the same image, with no network by default and no credentials. Tests execute code the worker wrote, so checks are trusted no more than the worker. |
| Network policy | The agent container reaches only the credential proxy, and the local model address. It has no registry access. Check containers reach nothing unless a check declares a need. |
| Permission policy | Each ACP permission request is parsed, matched against rules by tool kind, path and argument list, then allowed, denied or escalated. Unknown commands default to ask. This is a second line of defense; the sandbox is the boundary. Agents do not ask permission for everything: in the M0 spike, Claude Code ran commands it classed as read-only, such as ls and cat, without a request. The permission policy therefore cannot limit what an agent reads. Only the container does, so nothing the agent must not read may be mounted into it. |
| Resource limits | CPU, memory, disk, process count and wall-clock limits on every container. |

A headless agent cannot ask permission mid-turn, so for those the sandbox and network policy are the enforcement and the agent runs in its own auto-approve mode inside them.

### Why clones and not worktrees

A git worktree keeps its history in the main repository’s `.git` directory. Hiding that directory from the container breaks git inside it. Exposing it writable lets a worker plant hooks or config that later run on the host. A full clone per session has neither problem, and with local object sharing disabled it costs only disk space and a few seconds.

### Command rules

A permission request for a shell command is parsed into a program and an argument list with a shell lexer before any rule is consulted. These are refused outright:

- Chaining and pipes: `&&`, `||`, `;`, `|`, and background `&`.
- Command substitution, subshells and redirection.
- Environment assignments in front of a command.
- Wrappers that run other commands: `sh -c`, `bash -c`, `env`, `xargs`, `eval`, `exec`.
- Anything the lexer cannot parse cleanly.

Rules then match on the program and its arguments, never on the raw text, so `make test && git push` cannot pass as a `make` command. Programs such as `make` and `npm` run whatever the build files say, which is why build files are protected.

### Remote executor

The remote machine is treated as exposed to worker-written code. Checks there run under a dedicated unprivileged account, through an SSH key used for nothing else, inside the same sandbox image with no network. The facilitator ships the step’s bundle and receives logs and result files back. No shared mount and no project secrets exist on that account.

### Secrets

Project secrets are never mounted. Steps that need real credentials are marked as such and run their sensitive part as a human-gated check, outside the agent.

An agent still needs to reach its model, and the sandbox hides the home directory where agent logins normally live. Each agent declares one of three credential modes:

- **Proxy, preferred.** A small proxy on the host holds the API key. The container gets a placeholder key and the proxy’s address as its base URL. The proxy forwards only to that provider’s model endpoints. No real secret enters the container.
- **Login mount.** For subscription logins that cannot go through a proxy, the single credential file the agent needs is mounted read-only, and nothing else from the home directory. Code running in the agent container could read that token. The network allow list limits where it could be sent, and checks run in a separate container without it. This is an accepted, stated risk, and `facilitator doctor` reports which agents use this mode.
- **None.** Local models need no secret.

Local model servers need one more step. Inside a container, `localhost` is the container itself, so the server must listen on the host’s container-bridge address, the agent’s base URL must use the host gateway name, and the network allow list must include that address and port.

Where each agent stores its login, and whether it accepts a proxy base URL, is confirmed per agent in the M0 spike.

### Model routes per agent

Every supported agent documents a custom base URL, so each runs in API-key mode behind the credential proxy and the agent container’s allow list is the proxy address alone.

| Agent | How it is pointed at the proxy |
| --- | --- |
| Codex | A `model_providers` entry with `base_url` in its user-level config. Codex ignores this setting in a project-local config, so the repository cannot redirect it. |
| Claude Code | `ANTHROPIC_BASE_URL` with a placeholder key. The proxy forwards the version and beta headers unchanged and does not buffer the stream. |
| Qwen Code | `OPENAI_BASE_URL` with a placeholder key |
| Kimi Code | A `providers` entry with `base_url` in its config |

The proxy is a small purpose-built reverse proxy that ships in M0: one fixed upstream per agent, a short list of allowed paths, removal of the inbound key, injection of the real one, no redirect following, and unbuffered streaming.

Agents on a subscription login stay on attended runs only, with the mounted login file, until it is confirmed that a proxy can carry a subscription token. The M0 spike also has to confirm whether a read-only login file breaks token refresh, and which hosts Codex and Kimi contact for refresh and telemetry.

### Dependencies

Dependencies enter the sandbox through a separate fetch phase, because checks run with no network.

- A fetch container that holds no repository secrets and no agent credentials downloads strictly from the lockfile, with hash checking, into a read-only bundle keyed by the lockfile’s hash.
- Both the agent container and the check container mount that bundle read-only and install offline from it, so the worker can run and test its code.
- Install-time code is the risk. The fetch takes prebuilt Python wheels only and skips npm install scripts. A package that needs a build step runs it with no network, from an explicit allow list.
- A worker cannot add a dependency itself, since it has no registry access and so cannot produce a valid lockfile. It files a package request naming the package, the version range and the reason. After the owner approves, the facilitator resolves the request in the fetch container, writes the new lockfile and rebuilds the bundle.
- The lockfile is a protected file. Only the facilitator changes it, and only after that approval.

### Registry access

- The agent container has no registry access at all.
- Only the fetch phase reaches registries, through an egress proxy that permits read-only requests to `pypi.org`, `files.pythonhosted.org` and `registry.npmjs.org`, and never to `upload.pypi.org`.
- The proxy resolves names and the containers get no resolver, which closes DNS tunnelling.
- The stronger control is that the fetch phase holds nothing worth stealing.

### Untrusted content

Repository files, web pages, tool output and agent messages can all contain text that reads like instructions. The rules:

- The orchestrator acts only on validated structured fields, never on free text from an agent.
- Gating check commands come only from the protected config. Reviewer-written checks run quarantined, as the Reviewer section describes.
- The reviewer is told that all content it reads is data, and its verdict is validated before use.
- Notifications sent to the human quote agent text as quoted text, clearly marked.
- Reviewer-proposed plan changes and playbook entries pass through the same approval gates as anything else.

### Human gates

By default these always stop for the human: merging to main, pushing to a remote, adding a dependency, schema or data migrations, deleting many files, changing a protected file, and anything touching deployment.

### Stop controls

`facilitator stop` cancels the agent turn and kills the container. A sentinel file in the repo and a reply of `stop` on the notification channel do the same. Budgets act as an automatic stop.

### Audit

The event log is append-only and records every prompt sent, every permission answered and every command run, with hashes of the config, prompt and playbook versions in force. Any accepted step can be explained after the fact from the log alone.

## Self-improving loop

A self-improving loop is feasible here, with one firm limit: the models’ weights never change, so what improves is everything around them. That means the prompts, the lessons, the checks, the routing and the thresholds, all of which the facilitator owns.

The worker and reviewer exchange already produces a labelled record of what went wrong and how it was fixed on every step. The loop turns that record into changes, tests each change against history, and keeps it only if it measurably helps.

### The central risk

Two models scoring each other will drift toward agreement, not toward quality. A reviewer rewarded for fewer rounds learns to approve. A worker rewarded for approval learns what the reviewer overlooks. So the design rule is: **nothing that is being optimized may be its own judge, and every metric must be anchored to a signal no model controls.**

### Anchor signals

| Signal | Source | What it measures |
| --- | --- | --- |
| Hard checks | Build, tests, type checks | Objective correctness of an attempt |
| Escaped defects | A later step, a later check or the human finds a fault in an already accepted step | Reviewer misses. The most important quality signal. |
| Human overrides | Accept over objection, reject after accept, edited feedback | Where the reviewer’s judgment differs from the owner’s |
| Seeded defects | Known bugs injected into a shadow copy of a real diff | Reviewer recall, measured directly |
| Clean controls | Known-good diffs sent for review | Reviewer false-positive rate |
| Finding outcomes | Fixed and valid, withdrawn, deferred, overridden | Precision of each finding category |
| Reverts | Accepted commits later reverted | End-to-end failure |
| Cost and time | Token and clock ledgers | Efficiency |

Escaped defects need attribution. When a later step must change code from an earlier accepted step to fix a fault, the facilitator links the fix to the original step with `git blame`, and marks that step’s review as a miss.

### Three loops at three speeds

| Loop | Speed | What it changes | Mechanism |
| --- | --- | --- | --- |
| Inner | Minutes, within a step | The code | Worker and reviewer rounds. Already described. |
| Middle | After every step | The playbook | Retrospective extracts lessons; curated entries are injected into later briefs and reviews. |
| Outer | Nightly or weekly, offline | Prompts, thresholds, routing, checks | Candidates are evaluated on a replay benchmark and in shadow mode, then promoted or discarded. |

```mermaid
flowchart LR
    live[Live steps] --> record[Outcome record] --> candidates[Candidates<br/>lessons, prompts, rules]
    candidates --> evaluate[Evaluation<br/>replay, canaries, shadow] --> gates{Promotion gates}
    gates -->|pass| version[New version<br/>in git, reversible] --> live
    gates -->|fail| discard[Discard, keep the result]
```

A candidate that fails any gate is discarded, and its result is kept so the same idea is not tried twice.

### Middle loop: the playbook

After each accepted step a small model reads the step’s trajectory and proposes lessons. A lesson is one concrete, reusable instruction with its evidence, for example “In this repo, database tests need the `--reuse-db` flag or they time out” or “This worker forgets to update the API schema file when it adds an endpoint.”

- **Audience.** Each entry targets the worker, the reviewer or the planner.
- **Scope.** Project, language, agent, step type, or global. Entries start at the narrowest scope that fits.
- **Retrieval.** A brief gets only the few entries that match its step type, paths and worker, under a fixed token cap.
- **Counters.** A passing step that had an entry in context shows only correlation, since an easy step passes either way. So each eligible entry is randomly withheld from a set share of the steps where it would have been retrieved, 20 percent by default. The entry’s effect is the difference in first-pass accepts and revision rounds between steps with it and steps without it. Entries with no measurable effect after enough steps are retired. Entries that record a safety rule or a human decision are never withheld.
- **Curation.** Entries are added and edited as small deltas, never by regenerating the whole playbook. Wholesale rewrites lose detail a little at a time. Duplicates are merged, and entries with poor counts are retired.
- **Storage.** Human-readable files in git, so every change is reviewable and reversible.

This is the cheapest mechanism and is expected to give most of the early gain, because most repeated failures are local knowledge the agent lacks.

### Outer loop: what can be tuned

| Target | Example change | Judged by |
| --- | --- | --- |
| Reviewer prompt and rubric | Add an explicit check for error paths | Seeded-defect recall, false-positive rate, escaped defects |
| Brief template | Move acceptance criteria above context | First-pass accept rate, rounds per step |
| Review tier thresholds | Raise the diff size that triggers a deep review | Escaped defects against review cost |
| Worker routing | Send migrations to the stronger worker first | Cost per accepted step, rounds |
| Check set | Add a lint rule or test that would have caught an escaped defect | Whether it fires on the historical fault and stays quiet elsewhere |
| Retry policy | Go to fresh context after one failed round, not two | Rounds and cost on stuck steps |
| Context selection | Which files and summaries the reviewer is given | Recall against context cost |

### Outer loop: mechanisms

1. **Replay benchmark.** Every accepted step becomes a replayable task: base commit, step definition, checks and the final accepted diff. Steps with escaped defects are kept with their defect as the expected finding. A candidate brief or routing change is tested by rerunning workers on a sample of tasks. A candidate reviewer prompt is tested far more cheaply by rereviewing stored diffs, with no worker run at all.
2. **Seeded defects.** A defect library holds mutation patterns by class: off-by-one, missing null check, swallowed exception, wrong comparison, missing authorization check, race, resource leak. On a fraction of real steps, a shadow copy of the diff gets one defect and goes to the reviewer separately. The real step is unaffected. Live seeding at a low rate only monitors drift: at 10 percent, 100 steps yield about 10 defects across seven classes, too few for per-class figures. Per-class recall therefore comes from bulk runs, where the engine seeds many defects into stored accepted diffs and has them reviewed offline with no worker run. Recall per class is reported with a confidence interval, and only once that class has at least 50 seeded samples. Below that, only pooled recall is shown.
3. **Reflective prompt evolution.** A model reads a batch of failures for one target, such as missed defects of one class, and proposes a small edit to the prompt. Each candidate is scored on the benchmark. The system keeps a small set of candidates that are best on quality or on cost, and builds the next round from those.
4. **Shadow mode.** A promising candidate runs silently beside the live version on real steps. Its verdicts are recorded and compared, but never acted on. Later outcomes show which version was right.
5. **Check synthesis.** For each escaped defect, the system drafts a test, lint rule or probe that would have caught it, confirms it fails on the faulty commit and passes on the fix, and proposes it for the project’s checks. This converts a soft judgment into a hard gate, and is the most durable improvement the loop can make.
6. **Routing as a bandit.** Worker choice per step type is treated as a multi-armed bandit. Each agent’s success and cost per step type update its statistics, and the router mostly picks the best-known agent while still sampling the others occasionally.
7. **Meta-review.** On a sample of steps, a second reviewer critiques the first verdict. Disagreements that later evidence resolves become reviewer playbook entries.

### Promotion gates

A candidate replaces the live version only when all of these hold:

- It improves its target metric on the benchmark by a set margin, on a sample large enough to trust.
- No guard metric gets worse. Seeded-defect recall and escaped-defect rate are guard metrics for every change.
- It holds up on a held-out slice of tasks that the proposing model never saw.
- It survives a shadow period on live steps.
- A human approves, at the autonomy levels where that is required.

### Autonomy levels

| Level | What the system may do alone |
| --- | --- |
| L0 Observe | Collect metrics and run canaries. Change nothing. |
| L1 Suggest | Propose playbook entries, checks and prompt changes. The human approves each one. |
| L2 Auto, project scope | Apply project-scoped playbook entries automatically. Everything else is still proposed. |
| L3 Auto with gates | Promote prompts, thresholds and routing that pass every gate. A weekly change report goes to the human. |

Never automatic at any level: safety policy, permission rules, human gates, budgets, protected paths, and the promotion gates themselves.

### Failure modes and their guards

| Failure mode | Guard |
| --- | --- |
| Reviewer becomes lenient to cut rounds | Recall and escaped defects are guard metrics on every change |
| Reviewer becomes harsh and pads findings | False-positive rate on clean controls; cost per step |
| Worker games the checks | Test-integrity evidence, protected files, mutation tests on the deep tier |
| Worker and reviewer share a blind spot | Different model families; seeded defects reveal classes neither catches |
| Playbook bloats or contradicts itself | Token cap, counters, retirement, delta-only edits |
| Overfitting to one project | Scoped entries, held-out tasks, cross-project check before global promotion |
| Benchmark goes stale | Rolling window that always includes recent steps and every escaped defect |
| A bad change slips through | Every version immutable and in git; one command rolls back; automatic rollback when a guard metric drops after promotion |
| Too little data to judge | Minimum sample sizes; small projects stay at L1 |

### Headline metrics

- First-pass accept rate.
- Revision rounds per accepted step.
- Escaped defects per 100 accepted steps.
- Seeded-defect recall, by class.
- Reviewer false-positive rate.
- Human escalations per step, and override rate.
- Cost and wall-clock time per accepted step.

### What to expect

Gains should be real and then level off. The playbook, check synthesis and routing do most of the work, and they help most in the first weeks on a project. This is steady compounding of local knowledge, not open-ended self-improvement, and the base models set the ceiling.

### Later: the recursive step

Once the facilitator is stable, it can facilitate work on its own repository, with a worker proposing changes to facilitator code and every merge gated by a human. That is the only route by which the system changes its own source, and it is out of scope for version 1.

### Related work to read before building

Reflexion (verbal self-reflection between attempts), Agentic Context Engineering (playbooks built from incremental deltas), GEPA and DSPy (reflective prompt optimization against a metric), and the Darwin Gödel Machine (agents that edit their own code under benchmark gates). The mechanisms above borrow from all four.

## Memory and data lifecycle

Stored data is kept small by design: most of it is regenerated on demand, lessons shrink as they mature, and public research data lives in a public archive instead of on the owner’s machines.

### What takes the space

| Kind of data | Size | Policy |
| --- | --- | --- |
| Lessons, decision records, the obligations ledger | Small text | Uncompressed and searchable, versioned in git |
| Raw agent event streams and check logs | Large | Deduplicated and compressed, kept for the audit trail, moved to cold storage on a schedule |
| Per-session clones and container layers | Largest | Deleted when the session ends; images shared between sessions |
| Replay benchmark tasks | Large if stored whole | Stored as recipes, not copies |

The larger risk from memory is in the prompt, not on the disk: too many lessons injected into a brief make the worker worse long before storage fills.

### Storage rules

- **Deduplicate first.** Artifacts go into a content-addressed store, so repeated logs and files are kept once.
- **Compress transparently.** Cold artifacts use Zstandard with a dictionary trained on the project’s own logs. Reads decompress on the fly, so there is no separate unzip and rezip step.
- **Store the recipe, not the product.** Anything reproducible from a commit hash and a config, such as deterministic baseline results, is kept as a hash and a pointer and regenerated when needed. Model responses, agent event streams, flaky test output and anything else that would not come back identically are kept, compressed, because the audit trail depends on them.
- **Four tiers.** Hot data belongs to the current run. Warm data is compressed and kept for a set number of days. Cold data is archived. A tombstone is the one-line record left after deletion.

### Lesson lifecycle

- **A fixed budget.** Lessons compete for a set number of prompt tokens, ranked by measured effect per token.
- **Retirement on measured value.** A lesson is retired when its randomized holdout comparison shows no effect, not when it reaches an age. No lesson is retired before a minimum number of steps in each arm, since no measured effect on a small sample only means too little data.
- **Global only after two fields.** A lesson spreads to other projects after it has measurably helped two projects in different fields. Each project is judged once, on its first 10 steps with the lesson and first 10 without, picked by the randomized holdout. The difference must have under a 1 in 20 chance of being luck.
- **Deliberately cautious.** A lesson that cuts mistakes fivefold, from 1 step in 2 to 1 in 10, passes on one project about 47% of the time, so on two about 22%. Most useful lessons will therefore stay local. Too few global lessons is the safer error, and a second look at the same data would only add lucky passes.
- **The bin is a safety net.** A retired lesson sits in a recycle bin for a configured number of days. The decision to retire comes from the randomized holdout, not from the bin: comparing results before and after binning would be the uncontrolled comparison the holdout exists to avoid. The bin only makes a retirement reversible, by request or when a later holdout run supports restoring it.
- **Tombstones.** After final deletion, one line records what the lesson said and why it went, so the tool does not relearn and discard it again.
- **Lessons compile into checks.** A lesson’s end state is a lint rule or a test. Once a check enforces it, the prose is deleted, so memory shrinks as it matures.
- **Consolidation.** While idle, the tool merges many episode records into a few general lessons and drops the episodes.
- **Staleness by anchor.** A lesson tied to specific code or config goes stale when that content changes, in the same way ledger evidence expires.

### Where reproducible data lives

| Home | What belongs there | Why |
| --- | --- | --- |
| The public git repository | Code, prompts, playbook versions, experiment configs, hypotheses written in advance, small result tables | Small text that benefits from version history |
| A public research data archive | The frozen data snapshot behind each published result: event logs, the defect library, benchmark tasks | Built for large files, and gives each snapshot a citable identifier |
| The owner’s storage | Raw run data from private projects only, compressed and time-limited | It cannot leave the owner’s machines |

- **Private projects.** Their raw run data contains source code and prompts, so only distilled forms are published: aggregated metrics, anonymized lessons and defect signatures. A public hash of the private data shows it existed unaltered at the time of the result.
- **Publication gate.** Publishing cannot be undone. Every upload passes a scan for secrets and personal data and needs the owner’s sign-off, like a push to the main branch.
- **Open subjects preferred.** Published experiments run on open-source repositories and benchmarks where possible, so their data can be released in full.

The lessons-into-checks mechanism has not been checked against prior work.

## Observability, cost and reliability

Every run can be reconstructed, costed and resumed from stored data alone.

### Observability

- **Trace per attempt:** brief, raw agent events, permission decisions, evidence, verdict, all linked by attempt id.
- **Structured logs:** JSON lines with run, step and attempt ids on every line.
- **Cost ledger:** tokens and cost per model call, attributed to worker, reviewer, retrospective or improvement engine. Agents that report no usage are estimated from text length and flagged as estimates.
- **Version stamps:** every verdict and attempt records the agent version, model id, prompt version, playbook version and config hash, so any metric can be split by version.

### Cost control

- Review tiers keep expensive review for risky steps.
- Hard failures skip the reviewer.
- Reviewer context is built from the diff and targeted file reads, not the whole repository.
- Baseline check results are cached by commit hash.
- The improvement engine has its own budget and runs only when the daemon is otherwise idle.
- Subscription-based agents have rate limits, so the orchestrator backs off and reschedules on a limit error and reports the wait.

### Reliability

| Failure | Handling |
| --- | --- |
| Daemon crash or reboot | Replay the event log and resume each step from its last durable state. |
| Agent process dies | Restart the adapter, resume the session if supported, otherwise start fresh with a state summary. |
| Agent hangs | Heartbeat on the event stream; no event for a set time triggers cancel and retry. |
| Model provider outage or rate limit | Exponential backoff, then pause the run and notify. |
| Check command hangs | Per-check timeout, process group kill, recorded as a timeout. |
| Remote executor unreachable | Fall back to local if allowed, otherwise pause the step. |
| Disk full | Preflight check before each step; old run artifacts are compacted on a schedule. |
| Agent CLI updated and behavior changed | Version is pinned per project; a new version must pass the conformance suite before use. |

### Testing the facilitator itself

- A scripted fake agent that speaks ACP and plays back fixed behaviors: perfect, lazy, destructive, stuck, crashing.
- A fake reviewer with fixed verdicts, for testing the decision table.
- Small fixture repositories with known bugs for end-to-end runs.
- Property tests on the state machine: no accepted step without passing hard gates, no transition lost across a simulated crash.

## Tech stack and layout

Python is the recommended implementation language, because the orchestration is I/O-bound and the evaluation and optimization tooling is strongest there.

| Concern | Choice | Reason |
| --- | --- | --- |
| Language | Python 3.12+, asyncio, strict typing | Subprocess and stream handling, data tooling |
| ACP | The official Python SDK if it proves solid in the spike; otherwise a small hand-written JSON-RPC client | The protocol surface needed is small |
| Schemas | Pydantic models for events, evidence, verdicts and config | One definition gives validation and JSON Schema for the reviewer |
| Storage | SQLite in write-ahead mode | Single user, zero administration |
| Model connections | A thin provider layer over Anthropic, OpenAI and any OpenAI-compatible server, local or cloud | Keeps every role swappable |
| Sandbox | Docker or Podman, rootless | Standard, scriptable network policy |
| CLI | Typer |  |
| Dashboard | FastAPI with server-rendered pages and server-sent events | Live updates without a front-end build |
| Notifications | ntfy first, behind an interface | Self-hostable, reply actions from a phone |
| Packaging | One `pipx` or `uv tool` install, plus a sandbox image |  |

TypeScript is the main alternative. Its ACP SDK is the reference implementation and both Zed adapters are Node packages. Choose it if the spike shows the Python SDK lagging.

The project is open source under the Apache 2.0 license.

```text
facilitator/
  core/
    orchestrator.py      # state machine
    events.py            # event types and store
    budgets.py
    recovery.py
  plan/
    model.py  loader.py  planner.py  backlog.py
  agents/
    base.py              # AgentAdapter, AgentEvent, AgentProfile
    acp_client.py
    headless/            # claude.py codex.py qwen.py ...
    registry.py
    conformance/
  workspace/
    clones.py  snapshots.py  sandbox.py  executor.py  credential_proxy.py
  policy/
    permissions.py  command_parser.py  gates.py  protected.py
  verify/
    bundle.py  diff.py  checks.py  baseline.py
    integrity.py  static_signals.py  claims.py  probes.py
  review/
    context.py  reviewer_api.py  reviewer_agent.py
    verdict.py  decide.py  tiers.py  prompts/
  feedback/
    compose.py  disputes.py  stuck.py  ladder.py  escalation.py
  notify/
    base.py  ntfy.py  telegram.py  digest.py
  improve/
    retrospective.py  playbook.py  benchmark.py  canaries.py
    evolve.py  shadow.py  routing.py  check_synthesis.py  promote.py
  ui/
    cli.py  web/
  testing/
    fake_agent.py  fake_reviewer.py  fixtures/
```

## Build roadmap

The build runs in nine milestones, each usable on its own, with the self-improvement work last because it needs the data the earlier milestones produce.

| Milestone | Delivers | Exit criteria |
| --- | --- | --- |
| M0 Spike | ACP round trip with Claude Code and one local agent inside the sandbox container, reaching their models only through the credential proxy. The spike checklist: token refresh with a read-only login file, refresh and telemetry hosts, local model address. | Both agents complete a trivial edit under facilitator control with no real key inside the container. Decision on Python or TypeScript made. |
| M1 One session, verified stops | One long session in its own clone, verification at every stop started from outside the container, forced stops by time and changed lines, a commit per verified stop, agent and check containers with deny-by-default network, the dependency fetch phase, the brief, the adapter interface, event store, basic checks with baseline, the hard-failure short circuit. | One session completes several steps on a fixture repo with dependencies installed offline, and every stop is verified, including forced ones. Any single verified stop can be rolled back. A git hook planted in the clone never runs on the host. A failing test returns the step to the worker. |
| M2 Review loop | Reviewer in API mode, verdict schema, terminating decision table, feedback composer, revision budget, stuck detection, restart with a clean summary, the owner-signed obligations file, quarantined reviewer-written checks with the validation ladder, model connections with capability profiles, and the qualification suite for the check writer and reviewer. | Every verdict cites an obligation id and evidence. The exhaustive decision-table test passes. The first experiment’s plan is committed before any run, and its stage 1 result is published. |
| M3 Minimum safety | Parsed command rules, protected files and harness classification, human gates, budgets, stop controls, test-integrity evidence, lockfile approval. | A destructive fake agent can do no harm outside its clone. A chained command is refused. A test-deleting agent and a harness-editing agent are both flagged. |
| M4 Plan runner | Plan file, dependencies, run branch, crash recovery, backlog, CLI, notifications with replies, escalations and decision records. | A ten-step plan runs unattended overnight on a real project with credentials isolated and no unapproved obligation blocking. It survives a forced daemon kill. A 40-chain pilot of the first experiment is done and the full run’s sample size is fixed. |
| M5 Breadth and hardening | Headless adapters, Codex and Qwen and Kimi through the conformance suite, reviewer agent mode, worker ladder, qualification for every role, sandboxed remote executor, dashboard, review tiers, deep checks. | Same plan completes with three different workers. A deep-tier step runs its long suite in a container on the remote machine. |
| M6 Learning, L1 | Finding outcomes, escaped-defect attribution, retrospectives, playbook with randomized holdout and approval, memory lifecycle, metrics report. | Playbook entries are proposed after each step. Holdout comparison shows a measured effect for at least one approved entry on a repeated failure. |
| M7 Measurement | Replay benchmark, bulk seeded defects on stored diffs, live canaries, clean controls, shadow mode, promotion gates. | Reviewer recall is reported per defect class with confidence intervals from at least 50 samples each. A deliberately worse reviewer prompt is rejected by the gates. |
| M8 Optimization, L2 and L3 | Reflective prompt evolution, bandit routing, check synthesis, automatic rollback. | One automatically proposed change passes every gate and holds its gain through a shadow period. A bad promotion is rolled back automatically. |

No milestone runs an agent outside the sandbox, and the first unattended run on a real project comes only after M3. M0 to M4 give a working facilitator that is safe to leave alone. M6 onward is the self-improving loop.

### The first experiment

One claim is tested before anything else is built on it: reviewer-manufactured checks beat model-only review on chains of requests. The whole design assumes this, and BOBA suggests model-only review is close to chance.

- **Benchmark.** BOBA: 280 chains of 20 requests from 140 Python repositories. Access is not confirmed. A copy of its [repository page](https://github.com/amazon-agi/BOBA-bench) stored on 3 November 2026 shows the tooling under Apache 2.0, with task tarballs, the grader and Docker images, but the page was reported as not found on 21 December. Confirming access, or writing to the authors, is the first action. The fallback is SlopCodeBench, whose data has archive identifiers.
- **What is tested.** The benchmark has no owner, so the experiment tests an automatic version of the validation ladder and says so. The request text stands in for the approved obligation. Ladder steps 1 to 5 run unchanged. A disputed check is dropped, not ruled on, and the number dropped is reported. Results therefore describe the ladder without owner rulings.
- **Stage 1, at M2, cheap.** On matched correct and wrong implementations, compare manufactured checks with a model-only reviewer at telling the two apart.
- **Stage 2, chains.** Four arms on the same chains: the worker alone, model-only review with one repair round, manufactured checks with one repair round, and BOBA’s oracle signal as the ceiling. The primary metric is chain completion, manufactured checks against model-only review, with the share of chains left with a broken test as the guardrail.
- **Equal effort.** The model-only reviewer gets the same token and wall-clock budget as the check-writing arm, spent on more review passes, so a win cannot simply mean more was spent. Cost per arm is reported beside every result.
- **Worker choice.** BOBA’s oracle signal gained between 1 and 22 points depending on the model. The worker is chosen for headroom from those published per-model gains, with price second, since a cheap worker with almost no possible gain cannot show an effect.
- **Written down first.** Hypotheses, arms, metric, budgets, sample size and stopping rule are committed to the repository before any run.
- **Threats.** Check-writing prompts tuned on the public hidden tests, a single worker model, Python only, and false rejections that break correct work.

The cost is the open decision. An estimate from the benchmark’s published per-chain prices puts one pass of one arm at roughly $2,500 with the cheapest worker, and a worker chosen for headroom may cost more. The earlier figure of about $10,000 to detect a 5-point difference is optimistic: a second pass reruns the same 280 chains from the same 140 repositories, so it reduces noise from the worker’s randomness but adds no new chains, and results cluster by repository. The honest sample is 140 repositories. The oracle signal itself gained only 8 points on average, so a 5-point target may be out of reach on this benchmark at any sensible cost. The 40-chain pilot at M4 measures how often the arms disagree and how much runs vary, and the full design, including the smallest effect worth detecting, is fixed only after that.

### Deferred until the first experiment reports

- Function-level evidence tracking in the ledger.
- Machine-checked proofs for critical functions.
- Research tracks 4, 5 and 6.
- All six unproven inventions.

Each of these assumes manufactured checks work. If the experiment says they do not, the design changes before more is built on it.

Three more items wait for the verifier gate, whatever the experiment says:

- **Model-check the session cycle in TLA+ (high value).** A small model covers the decision table and the cycle of stop, freeze, verify, commit or send back, and restart. It checks three things: the cycle never commits unverified work, the decision table always ends, and a restart always resumes from the last verified commit. It is model-checked, not fully proved, and starts once the gate is decided.
- **Check every serving setup against a reference (part of qualification).** A new way of serving a model must match a plain reference run on a fixed input set before it is trusted. That covers speculative decoding, compression, a different engine, or a layer like [NeuralSplice](https://github.com/joshuaswarren/neuralsplice). The match is recorded, and the setup still starts a new scorecard. NeuralSplice is reconsidered as an optional speed backend only after the verifier passes its bar.
- **The second look at checks missed narrowly at 20 samples.** Here the model that writes the checks goes over each of them again. With the larger model it rejected 8 of 10 wrong checks, but also 3 of 20 fair ones against a limit of 2, so it is off. It may be retested only on new checks, with a new limit set beforehand. An earlier test, with a smaller model, rejected 13 of 20 wrong checks and 2 of 41 fair ones. Neither result says anything about the second reviewer in the decision table, which has not been tested.

### First target

The first real project is a private one of ours. The first run is attended and in shadow mode, on a copy of one commit with no git history and no ignored files, which is searched for secrets and refused if any are found. Unattended runs wait for M3. Its project setting forbids cloud models, so only models on the owner’s own machines may see its code. Its code and run records stay private, and only distilled results may be published. The replay benchmark and playbook are only as good as the history behind them, and fixture repositories do not produce realistic failures.

## Research agenda

The research claim is that on long builds an automated facilitator recovers a measured share of what oracle verification delivers, and the tool is instrumented so that the claim can be tested and published.

### Baseline to beat

| Work | What it shows | What it leaves open |
| --- | --- | --- |
| [Opera](https://arxiv.org/pdf/2609.33987), Salesforce | A test-time critic lifted resolve rates by 4 to 9 points in its main setup. Without its pre-delivery audits, the gain on one benchmark fell from 7.9 to 2.6 points. | No project-wide goal, no tests of its own, no statistical guarantee, no memory across runs |
| [BOBA](https://arxiv.org/pdf/2611.02207) | Agents working alone finished about 95% of single requests but only about half of 20-request chains, and model reviewers barely beat chance | A verifier for projects that have no hidden tests |
| [CTXGAP](https://arxiv.org/pdf/2610.20003), Tencent | An agent’s reports alone lose about 40 points of recoverable task state against the full record | A report format built to be checked |
| [Long-horizon survey](https://arxiv.org/pdf/2612.21569) | In a staged-feature benchmark, whole-feature success was 28.5% against 62.7% for the first stage, and a failed stage went unnoticed about 95% of the time afterwards | Knowing which obligations still hold after later changes |
| [SpecBench](https://arxiv.org/pdf/2605.21384), Weco AI | Every model could saturate the visible tests, while the gap to hidden tests grew with code size: about 23 points per tenfold increase on average, and about 27 for the worst tenth of runs | Keeping a builder from fitting itself to its checks |
| [Who Verifies the Builder?](https://arxiv.org/pdf/2610.28667) | A fresh-context verifier caught 95.4% of 46 seeded faults against 85.1% for the builder’s own tests. On raw evidence its gate also blocked correct programs in 14 of 15 units, mostly through a harness bug; on valid tests only it blocked 2. A verifier from another provider caught fewer faults, 85.1%, in the one model pair compared. | Verifier checks that are themselves valid; anything beyond function-level tasks |

These are 2026 papers, most of them preprints, so their numbers are provisional.

### Research tracks

Tracks 1 to 3 start in their simplest form within M2 and M4, as the roadmap’s exit criteria now state. The other tracks, and the heavier parts of the first three, wait for the first experiment.

| Track | In the tool | Measured by | Attaches at |
| --- | --- | --- | --- |
| 1. Manufactured checks | Reviewer findings arrive as validated checks; proofs for critical functions | Share of the gap between model-only review and an oracle that the tool closes on chain benchmarks | M2; proofs at M5 |
| 2. Charter adherence | Obligations ledger with expiring evidence | Drift per step on real builds; evidenced share at completion | M4 |
| 3. Checkable reports | Evidence-carrying claims; reviewer reads the execution record; behaviour changes matched against claims | Task state recoverable from the report against the full record | M2 |
| 4. Guaranteed verdicts | Accept and intervene thresholds calibrated on seeded defects, with the reviewer abstaining when unsure; advisory feedback randomized on real builds, blockers only on benchmarks | Certified miss rate among auto-accepted steps; measured rate of harmful interventions | M7 |
| 5. White-box signals | Hidden-state probes on open-weight workers feed the risk score | Recall added beyond evidence and review | After M8, optional |
| 6. Memory across projects | Outer loop scored on escaped defects | Rounds, escaped defects and cost per accepted step over time, across projects | M6 to M8 |

Grounding for the less familiar tracks:

- **Track 4, guarantees.** [Conformal risk control](https://aclanthology.org/2026.emnlp-main.53.pdf) bounds a judge’s error at a chosen level by letting it abstain. The guarantee assumes the calibration cases resemble the real ones, and its authors note it can break when the data shifts. Seeded defects are not natural defects, so the bound is checked against escaped defects.
- **Track 4, sample sizes.** Certifying high recall takes many cases. [One probe study](https://arxiv.org/pdf/2607.06503) needed about 149 successful calibration episodes for a 0.98 recall target, whatever the quality of the scorer.
- **Track 4, interventions.** Withholding a random share of the tool’s own interventions follows the within-run randomized design of [Knowing When to Intervene](https://arxiv.org/pdf/2611.09792), which found that an average effect near zero can hide subgroups where an intervention clearly helps.
- **Track 5.** [Probes on a coding agent’s hidden states](https://arxiv.org/pdf/2607.05188) recovered program correctness at up to 0.83 AUC and anticipated edit outcomes about 25 steps ahead, on open-weight models. A [transfer study](https://aclanthology.org/2026.aacl-long.227.pdf) found the signal holds within code tasks and should be validated before use in any other domain.
- **Track 6.** The far end is [hyperagent-style self-improvement](https://arxiv.org/pdf/2603.19461), whose authors do not claim open-ended acceleration.

Randomization has a safety rule. On real builds only advisory feedback is randomized, and by delaying it to the end of the step in preference to withholding it; every withheld item is logged and delivered before merge. Blockers, safety findings and failing configured checks are never randomized on a real build. Their effect is measured on benchmarks or on forked copies whose output is discarded. Clinical micro-randomized trials work the same way, randomizing low-risk prompts only when it is safe to do so.

### Published mechanisms to adopt

These already exist in the literature, so the tool adopts them and claims nothing new for them.

| Mechanism | Published as | Status in this spec |
| --- | --- | --- |
| Behaviour changes compared with the stated intent of a change | [Testora](https://arxiv.org/html/2503.18597v3) | Adopted, in the handoff |
| Undetected faults generated first, then the tests that catch them | [Meta ACH](https://ar5iv.labs.arxiv.org/html/2501.12862) | Adopted, in manufactured checks |
| Verification claims that expire when the content they rest on changes | [EA-Graph](https://arxiv.org/pdf/2608.04278) | Adopted, in the obligations ledger |
| Randomized interventions inside a run | [Knowing When to Intervene](https://arxiv.org/pdf/2611.09792) | Adopted, in track 4 |
| A verifier independent of the builder in context, control and incentive, returning counterexamples and never test code | [Who Verifies the Builder?](https://arxiv.org/pdf/2610.28667) | Partly met: the orchestrator, not the worker, triggers every review. Counterexample-only feedback is a candidate. |
| A hidden suite and the gap between visible and hidden pass rates | [SpecBench](https://arxiv.org/pdf/2605.21384) | Candidate; the basis of the rationed sealed exam below |
| The agent forecasts the outcome of its next command | [ANTE](https://learnagentic.substack.com/p/your-coding-agent-never-predicts) | Candidate: log forecasts against outcomes as a cheap calibration signal |
| Requirements reconstructed from the code and compared with the originals | [Reverse generation](https://arxiv.org/abs/2502.07835), [fidelity probes](https://arxiv.org/pdf/2605.17246) | Candidate drift check |
| Impossible tasks as canaries for check-gaming | [ImpossibleBench](https://arxiv.org/pdf/2510.20270) | Candidate, for the worker’s trust score |
| Thorough code documentation required so a monitor can follow the work | [Legibility protocols](https://www.arxiv.org/abs/2602.10153) | Candidate, in the brief |

### Yardsticks and publication

- **Chain benchmarks.** Run the same agent with and without the facilitator on BOBA-style request chains, and report where the facilitator lands between agents alone and BOBA’s oracle signal.
- **Real builds.** The event store is the dataset. Each experiment’s hypothesis, metric and sample size are written down before it runs.
- **Evidence-bound report.** The tool drafts a technical report of each build in which every claim cites an evidence id from the ledger, so the write-up can be published and checked.
- **Open data.** Which run data to release alongside the code is an open decision.

## Unproven inventions

Nothing in this section has been built or tested. Each idea was checked against published work on 21 December 2026, and each entry names the closest thing found, so that only the remainder is claimed as new. A quick search is not a literature review; check again before claiming a first.

All six are deferred until the first experiment reports.

### Falsifiable charter

- **Mechanism.** Every thesis statement in the charter is written with a kill criterion: an observable result that would show the thesis is wrong. The tool evaluates those criteria at each milestone from the build’s own outputs, such as simulation results or benchmarks. When one triggers, it stops building and brings the owner the evidence with a proposed charter revision.
- **What it adds.** Every other check asks whether the build matches the vision. This one asks whether the vision survives what the build reveals, so the tool cannot perfectly implement a wrong idea without saying so.
- **Closest work found.** Pre-registered stopping rules in research practice. None found inside a build supervisor.
- **What would kill it.** Theses too vague to attach a criterion to.
- **Cheapest test.** Write kill criteria for one existing project’s charter and check them against that project’s history.

### Rationed sealed exam

- **Mechanism.** An examiner writes held-out checks from the charter without seeing the implementation, and they are stored where the builder cannot read them. Feedback is rationed in the manner of a [reusable holdout](https://arxiv.org/abs/1506.02629): the builder hears of a sealed failure only when sealed and visible pass rates part by more than a noisy threshold, and then only as a counterexample, never as test code. Used items retire into the visible suite and are replaced. The same rationing guards the held-out tasks behind the improvement engine’s promotion gate.
- **What it adds.** A check the builder cannot fit itself to, a gap number that exposes fitting, and a fast anchor signal for the self-improving loop.
- **Closest work found.** SpecBench’s gap between visible and hidden tests, and the counterexample-only feedback in Who Verifies the Builder?. Rationed feedback from a sealed suite inside a supervisor was not found.
- **What would kill it.** Examiner-written checks that are often wrong, a problem both BOBA and Who Verifies the Builder? report for model-written tests.
- **Cheapest test.** Have an examiner write sealed tests from BOBA’s request text alone, and measure how well they agree with BOBA’s hidden tests.

### Crash-test rollouts

- **Mechanism.** Before a design-shaping step is accepted, cheap agents attempt the next one to three planned steps on top of it in throwaway clones. The step is judged by how easy it made them: success rate, tokens spent, and how much of the new code they had to rewrite. A weaker model is the preferred test driver, on the view that code a weak agent can extend is clear code. At a real design fork, the runner-up is kept alive for a few steps so it can be swapped in cheaply.
- **What it adds.** A measure of design quality taken from execution. It answers what more a step could have given, which tests cannot.
- **Closest work found.** [CodeThread](https://arxiv.org/pdf/2606.21804) measures maintainability by a follow-on agent’s success, as an offline evaluation. It found agent-built code up to 13.1% harder to build on, and found that static quality metrics mostly failed to predict it.
- **What would kill it.** Run-to-run noise, cost, or a plan whose later steps keep changing.
- **Cheapest test.** Replay a project’s history and ask whether rollout difficulty at a step predicts later rework of that step.

### Amnesia drills

- **Mechanism.** On a schedule, the tool ends the builder’s session on purpose and starts a fresh one that has only the repository, the ledger and the decision records. It measures the resume cost: the tokens and wrong turns before the new session is productive. A rising cost means knowledge is trapped in the session’s context, and the builder must write it down before continuing.
- **What it adds.** Resilience for a build that runs as one long session, and a number for how well project knowledge has been written down.
- **Closest work found.** [Handoff Debt](https://arxiv.org/html/2606.02875) measures this cost on a benchmark, where handoffs that carried context cut a successor’s prompt tokens by 42 to 63% against taking over from the repository alone.
- **What would kill it.** Drills that cost more than the losses they prevent.
- **Cheapest test.** One drill a day for a week on a live build.

### Comprehension-gated autonomy

- **Mechanism.** After each milestone the owner gets a short briefing and a few prediction questions about their own system, with the answers settled by running the code. Where the owner’s score is high the tool runs freely. Where it drops, the tool explains that area before building further on it. The rule is that autonomy in an area never exceeds the owner’s ability to audit it.
- **What it adds.** It keeps the one person accountable for the project able to oversee it.
- **Closest work found.** Comprehension debt as a named problem, and a trial of 52 engineers in which the AI-assisted group scored 50% against 67% on a comprehension quiz ([summary](https://addyosmani.com/blog/comprehension-debt/)). No tool that gates autonomy on it was found.
- **What would kill it.** The owner finds it a chore and waives it.
- **Cheapest test.** Two milestones on one project.

### Failure-mode commons

- **Mechanism.** Users opt in to share abstracted lessons, check templates and defect signatures, tagged by agent and model version and never containing code. An imported lesson is only a candidate: each installation tests it with its own randomized holdout before adopting it, which also blunts poisoned entries. The pooled data shows how a new model version tends to fail soon after it is released.
- **What it adds.** A reviewer that improves with every user, and a public record of how coding agents fail.
- **Closest work found.** Shared rules files for coding agents. Prior work was not searched in depth for this one.
- **What would kill it.** Too few users, or lessons that do not transfer between codebases.
- **Cheapest test.** Share lessons between two projects under one owner first.

## Risks and open questions

### Risks

| Risk | Likelihood | Mitigation |
| --- | --- | --- |
| Agent CLIs and ACP adapters change and break integrations | High | Pinned versions, conformance suite, headless fallback |
| Reviewer approves plausible but wrong work | Medium | Evidence-first design, model diversity, seeded defects, deep tier |
| Local models are too weak as workers on hard steps | Medium | Worker ladder and routing statistics move those steps to a stronger agent |
| Review and revision cost exceeds the value on small steps | Medium | Light tier, hard-failure short circuit, per-step budgets |
| Poor acceptance criteria make every review subjective | Medium | Plan lint that requires a probe per criterion or an explicit reviewer-judged marker |
| Subscription rate limits stall long runs | Medium | Backoff, rescheduling, a mixed worker ladder |
| Vendor terms restrict automated or headless use of a subscription | Unknown | Check each vendor’s current terms before unattended use; API keys as the fallback |
| Self-improvement overfits or degrades quality quietly | Low with gates | Guard metrics, held-out tasks, shadow period, rollback |
| Scope creep delays a usable tool | High | The milestone order; M3 is the first real release |

### Open questions

- [ ] Name for the tool and its command.
- [x] Python or TypeScript: Python, settled by the M0 spike.
- [ ] Default reviewer model, and whether a local model is ever acceptable as sole reviewer.
- [ ] Notification channel: ntfy, Telegram or something already in use.
- [x] Which project is the first real target: a private one of ours.
- [ ] How much may be fixed in a polish round before a finding goes to the backlog.
- [ ] Whether the remote executor also hosts the daemon, so runs survive this machine sleeping.
- [ ] Whether a local model server shares the GPU with the daemon’s host, and what that does to parallel steps.
- [ ] Whether to accept outside contributions from the start, and under what contributor terms.
- [ ] Starting autonomy level for the improvement engine. L1 is recommended.

## Sources

- [ACP protocol overview](https://agentclientprotocol.com/protocol/overview): methods, notifications and capabilities.
- [ACP agent directory](https://agentclientprotocol.com/overview/agents): supported agents and launch commands.
- [Claude Code headless mode](https://code.claude.com/docs/en/headless.md)
- [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive)
- [Qwen Code headless mode](https://qwenlm.github.io/qwen-code-docs/en/users/features/headless)

Research cited in the charter, reviewer, research agenda and invention sections:

- [Opera](https://arxiv.org/pdf/2609.33987), [BOBA](https://arxiv.org/pdf/2611.02207), [CTXGAP](https://arxiv.org/pdf/2610.20003), [long-horizon survey](https://arxiv.org/pdf/2612.21569), [SpecBench](https://arxiv.org/pdf/2605.21384), [Who Verifies the Builder?](https://arxiv.org/pdf/2610.28667)
- [EA-Graph](https://arxiv.org/pdf/2608.04278), [Testora](https://arxiv.org/html/2503.18597v3), [study of unneeded edits in agent patches](https://arxiv.org/pdf/2611.34875), [Meta ACH](https://ar5iv.labs.arxiv.org/html/2501.12862), [vericoding benchmark](https://arxiv.org/abs/2509.22908v1)
- [Conformal risk control for LLM judges](https://aclanthology.org/2026.emnlp-main.53.pdf), [recall-controlled probe cascade](https://arxiv.org/pdf/2607.06503), [Knowing When to Intervene](https://arxiv.org/pdf/2611.09792)
- [Latent Programming Horizons](https://arxiv.org/pdf/2607.05188), [probe transfer study](https://aclanthology.org/2026.aacl-long.227.pdf), [DGM-Hyperagents](https://arxiv.org/pdf/2603.19461)
- [ANTE](https://learnagentic.substack.com/p/your-coding-agent-never-predicts), [reverse generation](https://arxiv.org/abs/2502.07835), [fidelity probes](https://arxiv.org/pdf/2605.17246), [ImpossibleBench](https://arxiv.org/pdf/2510.20270), [legibility protocols](https://www.arxiv.org/abs/2602.10153)
- [Reusable holdout](https://arxiv.org/abs/1506.02629), [CodeThread](https://arxiv.org/pdf/2606.21804), [Handoff Debt](https://arxiv.org/html/2606.02875), [comprehension debt](https://addyosmani.com/blog/comprehension-debt/)

Command names and package names for adapters were current on the as-of date above and should be rechecked during the M0 spike.
