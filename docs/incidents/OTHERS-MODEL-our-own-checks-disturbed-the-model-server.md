# OTHERS-MODEL: our own checks disturbed the model server

**Report ID:** OTHERS-MODEL · **Date:** 2026-12-26 · **Status:** fixed
**Found:** in the log of the model server, when the owner asked why the drafts of the second pair of larger tasks were so slow.

## Problem

Two things of ours asked model servers that they had nothing to do with:

- **Each push took the loaded model out of the memory at its end,** also if other work was using it. At 20:05 that was the model of the drafts. The server first finished the question, so nothing was lost but the 20 seconds of loading.
- **One test asked every model server on the owner's laptop** for its list of models, including one that is not ours. It read only names and sizes and loaded nothing.

**In the sealed run, both would have counted.** Its rule is that nothing else uses the server. A push would have thrown out the verifier's model between two questions, and each full test run would have been noted as somebody else's requests.

## Root cause

- `hours.py` frees the card after each command. With `--whole`, which is meant for tests and pushes, it did so as well, although those don't use the card.
- The guard for our tests only stopped them from reaching *other* machines. A program that already runs on this one counted as a stand-in of the test.

## Fix

- With `--whole`, a loaded model is left alone.
- **No test can reach a program that ran before the tests began.** The guard refuses it, and the test fails even if the code catches the refusal. The tool finds no model servers in a test, unless the test starts one.

## Verification

Without the second part of the fix, the guard stops exactly the test that did it. [Tests of the guard](../../tests/test_guard.py) and [of the script](../../tests/test_quiet_hours.py).

**The slow drafts had another cause.** There was no error in the log, and no sign that the model had gone bad. It answered the same loaded model's next questions well. But 7 of its 10 replies reached the limit of 20,000 tokens before they were finished, so the same question was asked again with another seed. With the small tasks this happened to 25 of 178 replies. Our tests beside it only cost 5 to 15% of its speed. In the end, all 14 drafts were there.

## Lesson

**"It uses nothing" has to be seen in the log of the server, and not only be meant.** Before a run that must be alone, look at who asked the server in the hour before.
