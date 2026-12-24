# SLOW-CHECKS: our checking used up the agent's time

**Report ID:** SLOW-CHECKS · **Date:** 2026-12-23 · **Status:** open
**Found:** in the [first build with a real agent](../../experiments/2026-12-22-watched-build/README.md), when the 45 minutes for step 3 ran out.

## Problem

The agent had worked for 12 seconds. Our checks took 29 minutes, then the owner answered a question, and the checks began again from the start. The limit ended the step after 16 more minutes. The finished work was thrown away, although the
owner had just allowed it, and the agent had to do it again.

## Root cause

- One clock counts the agent and our checking together.
- What the model writes for a step is only kept in memory, and every start makes a new `Judge`. So it is all written again after each answer.
- After a cut-off the build goes back to the last commit, also if the work was finished and only waited for its check.

## Fix

None yet. For this build the owner raised the limit from 45 to 120 minutes. Planned: keep what was written in the store and use it again, count the agent's time and ours apart, and keep finished work through a cut-off.

## Verification

The log of the model server shows the same replies, by their length, in all three rounds for step 3. Both verdicts rest on the same 13 checks. So the work was not judged by other checks this time, but only because the seeds are fixed.

## Lesson

**A limit has to count only the one it is meant for.** And test a restart at the slowest point, not only between steps.
