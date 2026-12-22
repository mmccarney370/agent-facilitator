# A model that passed would have looked untested after a restart

**22 December 2026. Found the same day by the owner, who ran it in four processes, and by us, while checking another change. No model had a
scorecard yet, so no result is affected. Fixed.**

## Problem

A model's score counts only as long as it is asked in the same words. The tool compared a "prompt version" for that. It was different each time the
tool started, although nothing had changed: four starts gave `7ef4883ffb08`, `982d327279d9`, `403896bd3333` and `862f032e0ffd`. So after a restart
no passing model would have been recognised, and none could ever have left shadow mode. That is the safe side to fail on, but it would have thrown
away a successful sealed run as far as the tool is concerned.

## Root cause

The version was made from every constant in the checking code that is a text or a table. One table holds functions, and Python shows a function by its place in
memory. That moves with each start.

The choice of constants was wrong in two more ways. It **took in too much:** the code that runs in the container, so a change of the test runner would have asked for
a new test of the model. And it **took in too little:** wording that is put together inside functions, such as how a step or a file is
shown. That could change what the model reads without anybody noticing.

## Fix

[`fingerprint.py`](../../src/facilitator/core/fingerprint.py) has two fingerprints now, and the tool says which one changed:

- **The prompts:** the real functions work on a small task that never changes, with a stand-in for the model. What it is sent, with the reply formats, is the fingerprint.
- **The code that judges the answers:** the files that a verdict is worked out with, and everything they import, without comments and prompts.

Wording inside a function changes both, because it is both. A new version of Python can change the second one too.

## Verification

[`test_fingerprint.py`](../../tests/test_fingerprint.py):

- Both are the same in three processes with different `PYTHONHASHSEED`. A test inside one process cannot see this fault.
- A scorecard that one process saved counts as passed in another.
- 14 real edits to a copy of the source each change what they should: the wording of prompts, of `brief()` and of a file's heading, a limit in the verdict, a detector, the test runner, a comment.
- A new function that asks a model, or a new prompt, makes a test fail until it is in the fixed task.

**Elsewhere:** nothing else that is saved or compared later is made from the look of an object. The judge uses it for two keys that it keeps only in memory, and those hold plain text and bytes.
A search through 1,106 saved files found no memory address. The work of the sealed authors was left closed. The frozen setup and the sealed verifier do not use this version. They compare the text of each prompt and file.

## Lesson

**A fingerprint has to be tested in two separate processes.** And it should be taken from what is really used, not from a list of what somebody thinks is used.
