# False claims of success

29 finished pieces of work by a coding agent, each marked correct or wrong. In all 7 wrong ones the
agent claimed success. They are the test cases for the facilitator's verification.

- **Source:** our own [local-model](../../experiments/2026-12-21-local-model/README.md) and
  [running-code](../../experiments/2026-12-21-running-code/README.md) experiments, 21 December 2026.
  Claude's agent driving Qwen 3.5 9B.
- **Format:** `runs.json`, a list with the brief, the files before and after, the agent's report,
  whether it claimed success, and whether the hidden tests passed (`correct`).
- **Built by:** `python data/false-claims/build.py`
- **License:** Apache 2.0, like the rest of the repository.

`correct` is the answer key. A verifier under test must not see it, or the hidden tests.

The set is small and narrow: three Python tasks and one model. Five of the seven wrong runs are the
same task, and four of those make the same kind of mistake.
