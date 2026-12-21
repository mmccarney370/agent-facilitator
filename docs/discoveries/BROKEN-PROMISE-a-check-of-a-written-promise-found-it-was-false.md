# BROKEN-PROMISE: a check of a written promise found that the promise was false

**Seen:** 21 December 2026, on a private trading project of ours

## Summary

The project's documents say that real money needs four separate settings at once. We turned that sentence into a
script that tries the settings. Real orders needed only **one** wrong setting: the project's test mode never
checked whether it was connected to the real broker.

## Evidence

- The guard did its job in live mode, and its own tests passed. It did nothing in test mode, and no test covered
  that. The project had about 700 tests.
- We found it while reading the guard to write the script. We then ran the project's order code in test mode on a
  throwaway copy, with a stand-in for the broker and no network. **The order was sent.**
- A comment on another part said the check existed so that this could not happen without anyone noticing.
- We tried two ways to guard a safety function. Comparing its text missed the case where the function stays the
  same and the call to it is removed. The script caught it.

## Why it matters

The project's tests ask whether the code does what its author had in mind. The gap was in what nobody had in mind.
Starting from the owner's sentence, and trying every combination of settings, asks a different question.

## What we changed

- A charter can hold [promises as scripts](../../src/facilitator/verify/probes.py). They run at every stop, and a
  change that breaks one is thrown away, even if the owner approved the change.
- A promise that already fails before the work is reported to the owner and not blamed on the agent.
- The owner of the project was told at once, with a patch and tests to review. The facilitator does not change
  the project itself.

## Limits

- This is one gap in one project, and it was found by reading the code. The script confirmed it. We
  have not shown that the tool would find such a gap alone.
- The order was sent to a stand-in. We did not test against a real broker.
- We wrote the script. If a promise is written down wrongly, its script will be wrong too. The first version of ours
  crashed for a reason of its own, which looks the same as a broken promise until someone reads the message.
