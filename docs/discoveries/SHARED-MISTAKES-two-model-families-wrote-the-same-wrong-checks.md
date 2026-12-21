# SHARED-MISTAKES: two model families wrote the same wrong checks

**Discovery ID:** SHARED-MISTAKES · **Date:** 2026-12-21 · **Confidence:** two models, two tasks

## Summary

We expected models from different families to make different mistakes, so that a vote between them would cancel
the mistakes out. Instead, both made the same two.

## Evidence

From the [check-writers experiment](../../experiments/2026-12-21-check-writers/README.md), with Qwen 3.5 9B and
Nemotron-Labs-Cascade-3-30B-A3B:

- Both tested a class with `"a" in recent`. The class does not support that, and the task does not mention it.
- Both tested a bank transfer to an account that they had not created. Several correct programs report the
  missing account first, so the check failed them.

In both cases the model had been shown the code. All 10 of Nemotron's wrong checks came from these two mistakes.
A vote of one Qwen set and two Nemotron sets gave 1.3 false alarms on 35 correct pieces of work. Three Nemotron
sets gave none.

## Why it matters

- Agreement between models is weaker evidence than it looks. Two models can agree and both be wrong.
- Choosing reviewers from different families is not a safeguard by itself. It has to be measured.

## What we changed

- A mixed vote is not our default.
- We plan to test an example from the owner for each requirement. It would show the model how the code is
  called, which is what both got wrong.

## Limits

Both mistakes sit in two of six small tasks that we wrote. Other pairs of models may overlap less.
