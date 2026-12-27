# PUSH-BESIDE-TRIES: our tests ran beside a timed try

**Report ID:** PUSH-BESIDE-TRIES · **Date:** 2026-12-26 · **Status:** fixed
**Found:** by comparing the times of a push with those of the agents' tries, right after the push.

## Problem

A push ran the full tests from 20:43 to 20:46. The first try of an agent on the second pair of larger tasks ran from 20:42 to 20:47. Each try has 5 minutes, so whatever slows it takes something away from it.

**The try counts, by the published rule.** That rule looks only at the load: a try is done again if more than half of the processors were in use in any minute of it. Here it was 19% at most, and 6% in the next try. We don't make an exception afterwards. The try was cut off by its limit, as were 8 of the 12 on the first pair, where nothing ran beside them. **Whether the tests cost it anything can't be seen.** Beside the drafts, they had cost 5 to 15% of the model's speed.

## Root cause

`hours.py` starts a command when the processors are calm, and work on the card leaves them calm. Two things came together:

- **It did not know about our own work.** It only looked for other people's programs on the card.
- **A push could follow at once.** A command that comes within two minutes of another one does not wait again. That is meant for the next part of the same work, but a push used it too.

## Fix

- Only one of our commands runs at a time. The others wait for their turn.
- A push always waits for calm, and nothing follows a push at once.
- Beside the sealed run a push may still run. That run lasts for days, and it does again whatever a busy machine disturbed.

**The first push with this fix refused itself.** One of its tests asked for the real turn on this computer, and the push that ran the test was holding it. Alone, that test passed. Now every test has a turn of its own, and a test makes sure of it.

## Verification

[Tests](../../tests/test_quiet_hours.py) with a made-up clock: a push and other work each wait while another command has its turn, although the processors are calm. The tests also pass while another program holds the real turn, as a push does.

## Lesson

**"The computer is calm" does not mean that nothing is running.** Work on the card hardly shows in the load of the processors.
