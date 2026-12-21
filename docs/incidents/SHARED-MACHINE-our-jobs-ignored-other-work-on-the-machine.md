# SHARED-MACHINE: our jobs ignored other work on the machine

**Report ID:** SHARED-MACHINE · **Date:** 2026-12-21 · **Status:** fixed
**Found:** the project owner, who asked that other work on the same computer not be disturbed.

## Problem

Our tests and the local model server ran at normal priority while other long jobs were using the
processor. No harm to the other work was seen, but nothing prevented it.

## Root cause

We had not checked what else was running before starting heavy work.

## Fix

- Tests, experiments and the model server run at low priority, and tests use 4 workers.
- Containers get at most 2 processors and a small share when the machine is busy.
- Before each run on the graphics card, the experiment waits if another program is computing on it or if
  it is at 78 °C or more.
- The model server is shut down after use.

## Verification

The card stayed at about 60 °C in later runs whenever it was checked. The waiting rule has no automatic
test, and so far it has not had to act.

## Lesson

**Check what else is running first.** The facilitator will run for hours next to other work, so giving way
must be its normal behaviour and not a special setting.
