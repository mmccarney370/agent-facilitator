# SHIFTED-STEPS: a changed plan was not built

**Report ID:** SHIFTED-STEPS · **Date:** 2026-12-26 · **Status:** fixed
**Found:** by an outside review of `db3a1c5`. The owner's reviewer reproduced all four faults, and so did we before we changed anything. As far as we know, no real build was hit: the only one with a real agent never had its plan changed after a step was built.

## Problem

A plan can change after some of it was built. Four things then went wrong, and none of them was reported:

1. **A changed step was skipped.** Steps S1 and S2 are built. S2 changes from "f gives 2" to "f gives 22", and the owner signs it. The next start said "every step is built", and the agent had not been asked anything.
2. **Steps took each other's place.** With a new step in front of two built ones, the new one was called S1 and counted as built. It was never made. An old step, now called S3, was built a second time.
3. **Not everything was signed.** The last step could be taken out, the protected tests or their time limit changed, or the minutes raised a hundredfold, without the owner being asked.
4. **Of two steps with the same words, only the first came up for judging.** The other verdict was put down to it.

## Root cause

**A step had no identity of its own.** It was called by its place, and at other points it was looked up by its words. Both can change, and both can be the same for two steps.

- `run_project` asked only whether any commit names "S2", not which version of it. The commit does say so: it names the result of its checks, and that holds the digest of the text. The record used it, but in shadow mode the record is only written down and not followed.
- `Plan.named()` numbered the steps by their place each time it was read.
- `Build.unsigned()` compared the charter and each step that is there. Nothing covered what is not a step: the order, a step that is gone, tests, time and money.
- `Build.verdicts()`, and the page's own copy of it, looked for the first step with the same words.

Our own tests always built a plan to its end and never changed it afterwards. One test changed a step, but only before anything was built.

## Fix

- **Each step has a name for good,** in the plan itself. A new step gets a number that no step of the project ever had. [`plan.py`](../../src/facilitator/core/plan.py)
- **What is built is the version that was signed.** A step that says something else by now is open again, and the agent is told what it asked for before. [`standing.py`](../../src/facilitator/core/standing.py)
- **Later steps are marked "check again".** At the end of the run their own checks run once more on the new files. The owner then judges them again, and sees what they had said before. Until then they count as neither proven nor in doubt.
- **The owner signs all of the plan:** the charter, each step, and the plan as a whole, with order, left-out steps, protected tests, time and money. After a change they see only what is different, and sign that.
- **Nothing is guessed.** If a plan comes without names and a step differs from every old one, the owner says which one it is, or that it is new. Not even the same place counts as an answer.
- **Older builds stay readable.** Their steps keep the names that they had, as long as every commit fits the step in that place. Otherwise the owner is asked. We read our one real build from a copy: all four steps, their verdicts and their files are as they were, and only "the plan as a whole" waits to be signed.

`verify/step.py` is frozen and unchanged. It always had room for a name.

**The same pattern elsewhere:**

- The page looked verdicts up by their words too, and would not have noticed a change of the sum of money.
- A question about an older test showed the old rule in its present words, and not in those that the step had when it wrote the test.
- A question about an older version of a step stayed open, although nobody needed the answer any more. The unfinished work behind it stayed in the files.
- The record called it a contradiction if a step was built as "2", then as "22", then as "2" again. It did the same for every step that was taken out of the plan. Outside shadow mode, either would have stopped a project for good.

## Verification

[`tests/test_changed_plans.py`](../../tests/test_changed_plans.py). Before the fix, 9 of the first 10 tests failed, at least one for each of the four faults. The tenth, a changed order, was noticed even then. Now 40 pass. We also broke the new rules on purpose, in 25 ways, one at a time. Five of those breaks went unnoticed at first, and each of them has a test now.

## Lesson

**A place and a text are not a name.** Whatever something else refers to needs an identity that stays, and a version that says which state of it is meant.

**And test a change, not only a run.** Whatever the owner can change in the middle of a build needs a test that changes it in the middle of a build.

## Open

- **A changed step is judged against the files that hold its old work.** A requirement that did not change then holds before the work too, and a check that passes before the work shows nothing. So it comes out as "unproven" at best. That is the cautious side, but it can make right work look doubtful.
- **Shown by scripted agents only.** No real agent has gone through a changed plan yet.
