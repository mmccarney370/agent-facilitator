# UNITTEST-LOST: good checks were thrown away

**Report ID:** UNITTEST-LOST · **Date:** 2026-12-23 · **Status:** open
**Found:** in the [first build with a real agent](../../experiments/2026-12-22-watched-build/README.md), where the verifier confirmed one of four right steps.

## Problem

In two of four steps, too few of the model's checks were left, and right work stayed "unproven". In one step none was left. The verdict only said "not proven". Nobody could see that checks had been written and rejected.

## Root cause

- The steps said that the agent's tests should use `unittest`. The model wrote its own checks in that form too. Our rule accepts a check only if it has a plain `assert` or `raises`, so `self.assertEqual` counted as "asserts nothing".
- One group named its requirements "R1.1" instead of "R1". Our rule rejects that too.
- `write_checks` returns the rejected checks with the reason, but `Judge.prepare` drops them.
- Our experiments could not show it: none of their tasks spoke of `unittest`.

## Fix

None yet. The verifier is frozen until the sealed score is published. Then: keep each rejected check with its reason, show in the verdict that a group is missing, and accept `unittest`.

**The rule must not simply be loosened.** A `unittest` class that nobody runs passes without testing anything. The rule guards against exactly that.

## Verification

We asked the same model the same questions again. The kept group was the same as in the build, and the rejected ones showed the reasons above.

## Lesson

**What a filter throws away has to be visible.** And try the words that real projects use, not only the ones in our own tasks.
