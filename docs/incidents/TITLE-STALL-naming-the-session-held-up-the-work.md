# TITLE-STALL: naming the session held up the work

**Report ID:** TITLE-STALL · **Date:** 2026-12-21 · **Status:** fixed
**Found:** the first trial with a local model.

## Problem

A small task did not finish in several minutes. The model was busy, but not with the task.

## Root cause

Claude's adapter asks the model to invent a title for each new session. A cloud model answers that
quickly alongside the real request. Our local server handles one request at a time, and the model spent
minutes thinking about the title while the task waited.

The first fix, a setting that turns titles off, had no effect. The request came from the adapter and not
from the program the setting belongs to.

## Fix

The facilitator gives the session a title itself, so there is nothing to invent.

## Verification

- `test_claude` checks that every request the model receives is real work.
- The same task then finished in 19 seconds.

## Lesson

**Look at what an agent actually sends to the model.** Agents make extra requests of their own. When a
fix has no effect, find the source before trying another setting.
