# CUT-OFF-LOST: a normal time limit looked like a server fault

**Report ID:** CUT-OFF-LOST · **Date:** 2026-12-25 · **Status:** open, found while the sealed tries run
**Found:** in the count of the sealed tries, which showed five thrown out instead of four.

## Problem

One try of the sealed set was thrown out and done again, although it most likely should have counted. It had used its full five minutes and was stopped by the limit, like 166 others that were kept. The script filed it under "the model server was not reached properly".

Nobody has opened the task. We looked at counts, times and the kind of error, and so we know one thing about its work: it had changed no file.

## Root cause

- When the time is up, we stop the agent. If a reply is just being passed on to it, writing that reply fails with `ClientConnectionResetError`.
- The script takes each error of this family for a missing answer of the model server and notes a 502. A try with a 502 is thrown out.
- So the outcome depends on whether a reply was on its way at that moment.

## Fix

None yet. The script that runs the sealed tries stays as it is until they have ended. Afterwards: an agent that has left is not a fault of the server.

**The first try counts.** The owner decided it on 25 December 2026, before anything was graded, by the published rules: it reached the time limit, and none of the reasons for throwing out a try applies. The second is kept as "not counted". [`counts.py`](../../experiments/2026-12-22-sealed-set/counts.py) swaps them after the last try.

We had proposed the first one too, but we already knew that it had changed no file. By the rules, such a try gives no piece of work. A proposal made with that knowledge must not decide, so the rule does.

## Verification

- A small server with a client that leaves in the middle of a reply gives the same error.
- Among the 762 kept tries, none has this error. So as far as the records show, it happened once.
- Not proven: the same error could also come from the side of the model server. The try's 300 seconds and its cut-off speak against that.

## Lesson

**Before an error is blamed on the other side, check whether we have just hung up ourselves.** And look at each try that is thrown out, not only at how many.
