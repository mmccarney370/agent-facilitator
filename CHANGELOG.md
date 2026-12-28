# Changelog

Notable changes to this project are listed here.

## Not released yet

- **Corrected claim:** whether the verifier meets its bar on our own small tasks is in doubt. Our answer key had called eight wrong pieces right.
  See [what happened](docs/incidents/ANSWER-KEY-wrong-work-counted-as-right.md).
- A new install works again. Since 27 December 2026 it took version 1.2.0 of `agent-client-protocol`, with which every
  session with an agent ended in an error. Until the tool can read its new count of tokens, it stays with 1.1.
- `facilitator setup` finds the coding agents, model servers, models and hardware on this machine,
  and saves the owner's choice of agent and reviewing models for a project. A model without a passed
  scorecard on this machine works in shadow mode only.
- Charters have short forms for two common promises: `tighten`, for limits that may only get
  stricter, and `fails_closed`, for safety steps that must refuse when what they rely on breaks.
- `verify/trials.py` and `verify/second.py`: second solutions, which look for inputs that no check
  tried. Built and tested without a model, and not used until its experiment shows that it helps.
- Work that may be stuck, or that could not be compared with a second solution, is held back as "unproven".
- `core/record.py` works the project's record out again from its sources and compares the two. A project is only
  "finished" after one full pass on the last commit. It met its bar on made-up projects. No session acts on it yet.
- `core/store.py` keeps the evidence for each commit and runs a full pass: the very same checks of every step, and the
  charter's rules, on the last commit. `run_plan` now ends with "steps_done", because only that pass can show "finished".
- `core/message.py` is the only place that writes and reads the lines at the end of commit messages.
- `watched` in `core/bars.py` judges a live score, however often one looks at it.
- `core/history.py` keeps every decision and every answer of a model in a chain, so that a missing or changed entry
  shows. `run_plan` now needs one, and records what it chose at every stop, also in shadow mode.
- `core/bars.py` says whether a score proves a bar or could be luck.
- `scripts/pre-push` runs every check before a push.
- "Predict, then run" was tested and is not kept. It stays switched off.
- "Done" now needs usable checks from at least two groups for each requirement, besides the owner's example.
- `core/coordinator.py`: the project's record chooses what comes next, and "finished" is only said after a full pass. That
  pass now runs the project's own tests too. In shadow mode the choice is only written down.
- The README's charts are pictures that can be read on a phone. The text no longer says that a second model reviews the
  work, because that is not built.
- A crash while checking the project record counts as a problem, so the owner is asked.
- One rule for leaving shadow mode, in the code, the spec and the README: the setup passed the sealed set, and it earned
  trust on this project with real stops and planted faults. `verify/plant.py` plants them, in
  copies only. It has not been used on a real project.
- `core/commands.py` checks a command before a person is asked to run it.

## 0.1.0 (21 December 2026)

The first version. It is a research prototype: the parts below are tested, but the verifier has not met its
bar and the whole has not been used on a real project.

**Running an agent**

- An ACP client that drives Claude and Codex under time limits and a permission policy.
- A container with no network, a read-only system and access to one folder.
- A credential proxy, so the agent works with a key it never holds.
- One long session, stopped and checked at every step, with a commit for each verified stop, forced stops, and a
  restart when it is stuck. Tested with a scripted agent only.
- A copy of a project without its history, ignored files or secrets.

**Checking the work**

- A verifier that runs checks on the code before and after the work and decides in plain code: done, not done or
  unproven.
- Shadow mode by default, blind labels, and a rule for when the verifier may act.
- One approved example for each requirement, drafted by a model.
- Two additions that are switched off until a test shows that they help: the calling card, and "predict, then run".

**A project's own rules**

- A charter of blocked areas, guarded functions, promises run as scripts, and commands only the owner may run.
- Intake, which drafts obligations from a vision document for the owner to sign.
- Lessons stored by mechanism, with four detectors. One of the four is shown by default.

**Evidence**

- The approved examples test: the verifier caught 31 of 39 wrong pieces and passed all 49 correct ones, but called 4
  wrong pieces "done". That is above the limit of 1 in 20, so it still may not act.
- `facilitator open`: a page on your own computer with your idea, the build and what waits for you. Its button starts
  builds with free models only.
- `facilitator try STEP` runs what a step built in a container without a network, on a copy that is deleted afterwards.
- Experiments with their predictions, including the ones that failed.
- Incident reports, discoveries, a decisions log and the [design](docs/design.md).
