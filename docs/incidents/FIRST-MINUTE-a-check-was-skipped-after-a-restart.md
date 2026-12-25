# FIRST-MINUTE: a check was skipped in the first minute after a restart

**Incident ID:** FIRST-MINUTE · **Date:** 2026-12-25 · **Status:** fixed before use

Found by a reviewer, whose test machine had just started. No build was affected.

## Problem

During a build with a local model, the proxy asks once a minute whether that model still runs on this machine. **In the first minute after the computer started, it did not ask at all.** A request could go out although the model had moved to a
cloud. The other locks still held: the check before the agent starts, and the look at each reply.

## Root cause

The time of the last check began at 0, to mean "never". It was compared with a clock that counts the seconds since the computer started. On a computer that has run for days, 0 is long ago. Five seconds after a start, it is five seconds ago, so
the check was not due yet. Our own test for this check failed too on such a machine. On ours, which had been on for weeks, it always passed.

## Fix

The proxy now starts with "never checked", and then the first request is always checked.

## Verification

- `test_the_first_request_is_checked_on_a_computer_that_has_just_started` in `tests/test_modes.py` sets the clock to 5 seconds.
- We ran the tests of seven modules with a clock that said the computer had started 3 seconds ago. Without the fix, the existing test let three requests through. With it, all 243 pass.
- We looked at every other place in the tool that reads this clock. They start with "never" or with the time of their own start.

## Lesson

A number is a bad word for "never". Here it was a real time, and only one kind of computer could show it.

## Open

`hours.py`, which runs our long experiments, keeps the time since the computer started in a file. After a restart, it could mistake an old entry for a new one, in a window of two minutes. Then it would not wait for a calm machine once. The script
runs the sealed tries, so it does not change now.
