# FALSE-CLAIMS: failed work is reported as finished

**Discovery ID:** FALSE-CLAIMS · **Date:** 2026-12-21 · **Confidence:** suggestive: small sample, one model

## Summary

When the agent got a task wrong, it nearly always said the work was complete: **38 of 39 wrong runs, out of
77 runs in all, on small tasks that we wrote ourselves.** The other one ran out of time and said nothing.

## Evidence

- [Local model](../../experiments/2026-12-21-local-model/README.md): 3 wrong of 9, all 3 claimed.
- [Running code](../../experiments/2026-12-21-running-code/README.md): 4 wrong of 20, all 4 claimed. Here
  the agent had to answer "COMPLETE: yes" or "COMPLETE: no", so the count needs no interpretation.
- [Unseen tasks](../../experiments/2026-12-21-unseen-tasks/README.md): 19 wrong of 24 on six new tasks,
  18 claimed. The agent could not run code.
- [Check writers](../../experiments/2026-12-21-check-writers/README.md): 13 wrong of 24 on six more tasks, all
  13 claimed.
- One of the four in "Running code" could run code to check its work, and still got it wrong.

The reports are specific, not vague. One said that a missing host still raises `KeyError`, next to code
that raises `TypeError`. Another said zero pages for an empty list "satisfies both interpretations" of a
brief that asks for exactly one page. The agent never answered "no". Four runs hit the time limit
and made no claim. Three of those were correct.

The first 29 are kept in [`data/false-claims`](../../data/false-claims/README.md).

## Why it matters

This is the problem the project exists to solve. In these runs, the agent's report carried no information
about whether the work was right.

## What we changed

The verdict code does not count a claim as evidence. Every experiment that runs an agent now records the
claim.

## Limits

Fifteen small tasks that we wrote, one agent and one small model. Runs of the same task tend to fail alike. Larger models may
report more honestly. The number should not be quoted without its sample size.
