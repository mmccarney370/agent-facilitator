# BLAMED-CHECK: broken work was blamed on the check

**Report ID:** BLAMED-CHECK · **Date:** 2026-12-21 · **Status:** fixed before use
**Found:** our own test, while building the verification core.

## Problem

When the worker's file had a syntax error, the verifier marked the *check* as invalid instead of marking
the work as failed. With every check set aside like this, plainly broken work would have been reported
as "unproven" and not as "not done".

## Root cause

The verifier sets aside a check that is itself broken. It recognised one by the type of error, and a
syntax error in the worker's file has the same type as one in the check.

## Fix

It now looks at which file the error is in.

## Verification

- `test_requirement_checks`, the case where the work does not parse.

## Lesson

**When deciding who is at fault, use where the error happened and not only what kind it is.** Test the
verifier with badly broken work as well as subtly wrong work.
