# Work that was held back counted as done

**22 December 2026. Found by reading, before any real project had run. Fixed. [Issue 36](https://github.com/mmccarney370/agent-facilitator/issues/36).**

## Problem

The judge of a stop can hold work back as "unproven" because second solutions differ from it. The project's record
worked out the state of a step from its checks alone and had no place for that opinion. The same step counted as
"done" there, and a project could have been called finished with it. The full pass at the end would not have noticed,
because it never asked the second solutions either.

Looking for others like it found a second one. At a stop, the judge puts back the older tests that the session
changed. But the session's own version was committed, and became the older test for the next step. So one step could
weaken a test, the next could break what the test had guarded, and neither a later stop nor the full pass would see it.

## Root cause

The judge and the record each had their own rule for the same question. The judge gained evidence, and nothing made
the record follow.

## Fix

- One function, `conclude` in [`stop.py`](../../src/facilitator/verify/stop.py), works out the state from the checks,
  the second opinion and the older tests. The judge and the record both call it.
- Missing evidence is never "done". That includes results from before this change.
- Each result keeps the opinion, the reason, the older tests' outcome, and the digests of the solutions, scripts and
  tests. Their texts are in the store, and one that was changed or is gone stops the full pass.
- The full pass asks the same solutions and the same older tests again, about the final files. If later steps changed
  files that a solution builds on, there is no fair comparison and the step is unproven. What it builds on is followed
  through its imports. If that cannot be known, any change counts.
- A session refuses to commit work that was held back for a reason that the kept evidence does not show.
- The owner can accept such a step or ask for another try. The session is then told what the second solutions found.

What the judge decides by, and where the record has it:

| The judge uses | In the record | Asked again in the full pass |
|---|---|---|
| The step's text and requirements | Its digest | Compared |
| The owner's examples and the model's checks, before and after the work | Each outcome and the code | Yes |
| Second solutions, the scripts that make up cases, and how many cases | **New** | **Yes** |
| The older tests, as they were before the step | **New,** with the names of those that the session changed | **Yes** |
| The agent's claim to be finished | Only in the history. It never changes the state | No |

Not kept with a result: the names of the model and of the container image. No state is worked out from them.

## Verification

- [`test_one_rule.py`](../../tests/test_one_rule.py) compares the judge and the record on every combination of
  outcomes for one requirement: 480 combinations of checks, times 16 of opinion and older tests. The answers are the
  same each time, and match a third version written out in the test. No case without an opinion ends in "finished".
- The same file has the owner's cases: held back only by the second opinion, agreeing at the stop and differing at the
  end, missing, and kept files that were changed.
- [`test_every_order.py`](../../tests/test_every_order.py) goes through every order of events a second time, with the
  second opinion and the older tests as the only things that hold a step back.
- 28 faults were planted in the new code, one at a time. The tests noticed 25 at first. Three tests were added, and
  now they notice all.

This is not a new version of the state check. Its published score stays "missed".

## Lesson

When two parts answer the same question, they must call the same function. Parts that each pass their tests can still
disagree, and only joining them shows it.

## Open

- A step that is meant to change behaviour which an older test pins down cannot pass, at the stop or at the end. The
  owner has no way yet to approve such a change of a test.
- On an overloaded machine a comparison can run out of time. That gives "unproven", which is safe, but it costs the
  owner a question.
- Planted faults on a real project are judged by the checks alone. That makes the verifier look worse than it is there,
  never better.
