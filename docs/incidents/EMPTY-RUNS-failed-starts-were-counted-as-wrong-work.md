# EMPTY-RUNS: failed starts were counted as wrong work

**Incident ID:** EMPTY-RUNS · **Date:** 2026-12-21 · **Status:** fixed

## Problem

All 24 worker runs of an experiment ended in about a second. The model server had refused the agent's first
message. The script recorded each run as finished, wrong and without a claim of success, and went on.

Had this gone unnoticed, our main number would have changed from 25 of 26 wrong runs claiming success to 25
of 50. It was caught by reading the run times, not by any check.

## Root cause

- We restarted the model server without `OLLAMA_CONTEXT_LENGTH`. It fell back to 4,096 tokens, which is
  less than the agent's own instructions need.
- The agent reports a refused request as ordinary text and ends its turn normally. The script could not tell
  that from a turn in which work was done.

## Fix

- The experiment asks the server for its context size before it starts, and stops if it is too small.
- A run that contains an API error stops the experiment.
- The 24 runs were thrown away and redone. The scores that included them are kept in a log in which every
  line is marked invalid.

## Verification

There is no automated test: both guards are in experiment scripts.

## Lesson

A run that never started is not a result. Check that the first runs look like real work before leaving a
batch alone.

## Open

The facilitator's own session loop has the same weakness. An agent that cannot reach its model looks like one
that did nothing, so it would be sent back, restarted and called stuck. That is safe, but the reason given
would be wrong.
