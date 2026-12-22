# MENDED-UNPROVEN: a right fix could not be proven

## Problem

When later work broke a finished step, the coordinator had it fixed. A right fix still ended as "unproven" if the step had
more than one requirement and not all of them were broken. The owner would have been asked about good work.

We found it on 22 December 2026, while building "try again" for unproven steps, where it would have been worse: no try
could ever have been proven. No real project had used the coordinator yet.

## Root cause

A check only shows something if it fails on the files before the work and passes on the files after it. For a new step,
"before" is the last verified work. We used the same for a fix. But there the step has been built already, so the checks of
every requirement that was not broken pass before the fix as well, and count for nothing.

## Fix

Mending a step, as a fix or as another try, is judged against the files from before the step was first built with its
present text. The charter's rules still compare with the last verified work.

## Verification

In `tests/test_mending.py`: a step with two requirements, of which later work breaks one, is fixed and the project ends
"finished". That test failed before the fix. Another try is tested there too, also cut off after every single write.

## Lesson

All our tests of fixing used steps with one requirement, and it was always the broken one. A test project needs at least
one part that the action should leave alone.

## Open

The files from before a step also lack the later steps. A check of this step that uses something from a later one fails
there for another reason than it should, so it can count as evidence although it shows less. The approved example and the
two groups of checks still have to pass on the mended work.
