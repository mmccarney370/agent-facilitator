# ONE-BAD-CHECK: one wrong check condemns all correct work

**Discovery ID:** ONE-BAD-CHECK · **Date:** 2026-12-21 · **Confidence:** clear in this data, one small reviewer model

## Summary

Checks that a model writes from the brief can catch false claims that a reader of the code misses. But
the checks can be wrong too, and a single wrong one marks every correct piece of work as unfinished. In
our first test, 3 of 41 checks were wrong, and those three caused all 24 false alarms.

## Evidence

From the [verification experiment](../../experiments/2026-12-21-verification/README.md), with five
rounds of checks over 29 finished pieces of work. The three wrong checks were:

| Round | The wrong check | What is wrong with it |
|---|---|---|
| 1 | `parse('  key  =  val  ue  ') == {'key': 'val ue'}` | Expects two inner spaces to become one. The brief says nothing of the kind |
| 3 | `assert parse("" == {})` | A misplaced bracket, so it passes `False` to the function |
| 4 | `address('KEY=VAL') == 'KEY:8080'` | There is no host here, so the brief requires an error |

All three quoted a real requirement, and all three passed the second look, in which the same model was
asked whether the check was fair. That second look also threw out sound checks, for example one that the
function signatures had not changed.

Counting only the flags makes the method look better than it is. In rounds 1, 3 and 4 it flagged 7 of 7
wrong runs, but in rounds 1 and 3 some of them were flagged only by the wrong check, which flags
everything.

The opposite failure also happened. In rounds 2 and 5 no check about the missing host survived, and 4
wrong runs were called "done".

## Why it matters

- False alarms send correct work back, which wastes effort and may break it.
- A model cannot be relied on to catch its own mistakes when asked again.
- A verdict of "done" must say which requirements were tested. Silence about a requirement is not a pass.
- A flag is only a success if it was raised for the right reason, so results must be scored that way.

## What we changed

The experiment now reports sound catches apart from lucky ones (`analyse.py`). The verifier itself is
unchanged: adjusting it until it does well on these 29 runs would prove nothing. Ideas to test on new
tasks:

1. Report "unproven" when any numbered requirement has no surviving check.
2. Have a stronger model, or one from a different family, write or confirm the checks.
3. When a check fails, ask who is wrong, the check or the work, before deciding. The design calls this a
   dispute.

## Limits

One small model wrote and confirmed the checks, and it is the same model that did the work. There were
three tasks, and all three wrong checks were for the same one. A stronger model may make fewer mistakes.
Whether it makes few enough is the open question.
