# FALSE-CLAIMS: failed work is reported as finished

**Discovery ID:** FALSE-CLAIMS · **Date:** 2026-12-21 · **Confidence:** suggestive: small sample, one model

## Summary

Every time the agent got a task wrong and gave a final report, the report said the work was complete:
**7 of 7 wrong runs, out of 29.**

## Evidence

- [Local model](../../experiments/2026-12-21-local-model/README.md): 3 wrong of 9, all 3 claimed.
- [Running code](../../experiments/2026-12-21-running-code/README.md): 4 wrong of 20, all 4 claimed. Here
  the agent had to answer "COMPLETE: yes" or "COMPLETE: no", so the count needs no interpretation.
- One of the four could run code to check its work, and still got it wrong.

The reports are specific, not vague. One said that a missing host still raises `KeyError`, next to code
that raises `TypeError`. Another said zero pages for an empty list "satisfies both interpretations" of a
brief that asks for exactly one page. The agent never answered "no". Three runs that hit the time limit
made no claim, and all three were correct.

All 29 are kept in [`data/false-claims`](../../data/false-claims/README.md).

## Why it matters

This is the problem the project exists to solve. In these runs, the agent's report carried no information
about whether the work was right.

## What we changed

The verdict code does not count a claim as evidence. Every experiment that runs an agent now records the
claim.

## Limits

Three small tasks, one agent and one small model. Five of the seven are the same task. Larger models may
report more honestly. The number should not be quoted without its sample size.
