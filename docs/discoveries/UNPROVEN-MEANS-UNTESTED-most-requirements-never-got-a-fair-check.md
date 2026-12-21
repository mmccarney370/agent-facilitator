# UNPROVEN-MEANS-UNTESTED: most requirements never got a fair check

**Discovery ID:** UNPROVEN-MEANS-UNTESTED · **Date:** 2026-12-21 · **Confidence:** one small reviewer model, six tasks

## Summary

Asking for proof of every requirement stops wrong work from being called "done". With a small model writing
the checks, it also stops almost everything else. The verdict "unproven" then describes the checks and not
the work.

## Evidence

From the [unseen-tasks experiment](../../experiments/2026-12-21-unseen-tasks/README.md), on 31 wrong and 29
correct pieces of work, averaged over three rounds, with the second look on:

| | Old rules | New rules |
|---|---|---|
| Wrong work called "done" | 10.3 of 31 | 0.3 of 31 |
| Correct work called "done" | 16.3 of 29 | 1.3 of 29 |
| Wrong work called "unproven" | 4.3 of 31 | 15.7 of 31 |
| Correct work called "unproven" | 5.7 of 29 | 22.3 of 29 |

Qwen 3.5 9B gave a fair check for only 35 of 81 requirements. Of the 61 checks that passed the plain-code
rules, 20 were wrong. Common faults were importing a function from the wrong file, testing the opposite of
the requirement, and writing test classes that are never run.

Running checks on the original code exposed only 4 of the 20 wrong checks, because most of them were about
changes. A check of a change is supposed to fail there, and a wrong one does too.

## Why it matters

- Rules in plain code can stop a bad check from doing harm. They cannot supply the good one that is missing.
- In a real build, nearly every step would be marked `[unproven]`, and a mark on everything tells the owner
  nothing.
- Counting only misses would have made the new rules look like a success.

## What we changed

- The second look stays on. It rejected 13 of the 20 wrong checks and only 2 of 41 fair ones.
- The verifier stays in shadow mode by default.
- Two things to test next, on new tasks: letting several check sets vote, and a stronger model to write them.

**Later the same day** a [larger model](../../experiments/2026-12-21-check-writers/README.md) proved 63 of 75
requirements on six new tasks, against 43 for the small one, without a second look. With one, it proved only 17,
because it rejected 59 of its own 78 fair checks. So a stronger writer does help, and whether a second look
helps depends on the model.

## Limits

One model wrote and confirmed the checks. We wrote the six tasks and most of the work being judged. A stronger
model may cover far more.
