# STUCK-RECORD: the owner's answer looked like a wrong record

## Problem

The coordinator could not get past its first question. It asked the owner about a step, the owner approved it, and the
next run said that the project's record was wrong. So did every run after that. The same happened when a run was cut off
after a commit and before the record was kept.

A review found it on 21 December 2026, by trying both. No real project had used the coordinator yet.

## Root cause

At the start of each run the coordinator works the record out again from its sources and compares it with the one it had
kept. It compared the old record with the sources as they are *now*. So everything that had rightly happened in between
looked like a mistake.

While fixing it we found another one. A run that was cut off in the middle of a commit left files behind in the
facilitator's copy of the last verified work, and the next run took them for verified files.

## Fix

- The record is kept with the point that it is about: the digest of the last decision, the last commit, the check
  results, and the charter and plan of that time. The next run works the record out again as of that point and
  compares. If it matches, the run moves on through what came later. If the old point is gone or gives another record,
  the run stops and asks the owner.
- A record is only kept if nothing was found wrong, so a mistake is never repaired in silence.
- Each run first puts the copy of the verified work back to the last commit. Only one run at a time can work on a project.

## Verification

In `tests/test_coordinator.py`:

- approve, withdraw, keep, remove, accept, a new charter and a changed plan, each followed by another run;
- a run killed after every single write to the disk or to git, 27 in all, and then continued to "finished";
- a changed record, a lost commit, a lost decision and a lost check result still stop it, also after a new answer.

With either half of the fix taken out, these tests fail.

## Lesson

Our tests looked at one run at a time. The state between two runs is where the owner answers and where power cuts happen,
so any test of something that is kept has to stop, let the world change, and start again.

## Open

The kill is simulated between writes. A power cut that loses a write which the disk had reported as done is not tested.
