# SLOW-CHECKS: our checking used up the agent's time

**Report ID:** SLOW-CHECKS · **Date:** 2026-12-23 · **Status:** partly fixed on 2026-12-26
**Found:** in the [first build with a real agent](../../experiments/2026-12-22-watched-build/README.md), when the 45 minutes for step 3 ran out.

## Problem

The agent had worked for 12 seconds. Our checks took 29 minutes, then the owner answered a question, and the checks began again from the start. The limit ended the step after 16 more minutes. The finished work was thrown away, although the
owner had just allowed it, and the agent had to do it again.

## Root cause

- One clock counts the agent and our checking together.
- What the model writes for a step is only kept in memory, and every start makes a new `Judge`. So it is all written again after each answer.
- After a cut-off the build goes back to the last commit, also if the work was finished and only waited for its check.

## Fix

For that build the owner raised the limit from 45 to 120 minutes. Since 26 December 2026:

- **The agent and our checks each have limits of their own,** for a step, a day and the whole project. You sign both. Only the agent's own turn counts for the agent. Time from before stays the agent's, so nobody gets more than you signed.
- **Finished work is kept through a cut-off,** outside the agent's reach. The next start goes on with its check, and the agent has nothing to do again. This only holds for the same version of the step on top of the same commit. Half-finished work is still thrown away.
- **Each step that is looked at again** has the time for one step, and not all of them together.

**Still open:** what the model wrote for a check is written again after each restart. Using it again could change a verdict. So it waits until the sealed score is out, and until a replay of the saved replies gives every verdict again ([the plan](../vision.md#the-shortest-path-to-one-small-project-from-idea-to-finish)).

## Verification

[Tests with a slow scripted check](../../tests/test_slow_checks.py). The two main ones fail on the code from before. No real build has run with this yet.

From the build in which it was found: the log of the model server shows the same replies, by their length, in all three rounds for step 3. Both verdicts rest on the same 13 checks. So the work was not judged by other checks this time, but only because the seeds are fixed.

## Lesson

**A limit has to count only the one it is meant for.** And test a restart at the slowest point, not only between steps.
