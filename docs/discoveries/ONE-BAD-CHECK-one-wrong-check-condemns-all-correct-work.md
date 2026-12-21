# ONE-BAD-CHECK: one wrong check condemns all correct work

**Discovery ID:** ONE-BAD-CHECK · **Date:** 2026-12-21 · **Confidence:** seen with two small reviewer models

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

**A second model did the same.** With Gemma 4 12B as the reviewer, 1 wrong check in each of two rounds
caused all 22 false alarms. It used a Python attribute that does not exist (`co_argnames`).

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
3. Run each check on the code as it was before the work. A check that something has *not* changed must pass
   there. This would have exposed the made-up attribute with no model involved.
4. Drop the second look by the same model. It approved wrong checks and rejected good ones.
5. When a check fails, ask who is wrong, the check or the work, before deciding. The design calls this a
   dispute.

**Later the same day** we tried ideas 1, 3 and 4 on [six new
tasks](../../experiments/2026-12-21-unseen-tasks/README.md). One wrong check still condemned all correct work
for its task. Ideas 1 and 3 stopped the misses, but [left almost everything
unproven](UNPROVEN-MEANS-UNTESTED-most-requirements-never-got-a-fair-check.md). Idea 4 was wrong: the second
look rejected 13 of 20 wrong checks and only 2 of 41 fair ones, so it stayed for that model. A larger model later
[missed its limit narrowly](../../experiments/2026-12-21-check-writers/README.md), and is used without it.

## Limits

Two small models, each confirming its own checks, on three tasks that we wrote. A stronger model may make fewer mistakes.
Whether it makes few enough is the open question.
