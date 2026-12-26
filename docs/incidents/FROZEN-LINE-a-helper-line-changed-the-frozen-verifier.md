# FROZEN-LINE: a helper line changed the frozen verifier

**Report ID:** FROZEN-LINE · **Date:** 2026-12-26 · **Status:** fixed before it was published
**Found:** by us, by chance. The full tests before a push had failed for another reason. While we looked into that, we also printed the verifier's fingerprint.

## Problem

The verifier is frozen until its sealed score is published. For the page "Waiting for me" we added a small function to `policy/proposal.py`: the sentence "S3 needs your answer about this dependency". That changed the second half of the verifier's fingerprint, from `1fa4b1409402` to `778c4a4b85c0`. **No test noticed.** If the two other tests had not failed, the change would have been published.

**It harmed nothing.** The function takes no part in a verdict. The sealed tries run from a copy of their own with older code, which nobody touched, and `main` never had the line.

## Root cause

- We thought of the folder `verify` as the frozen part, and looked only there. The fingerprint covers each file that the verifier uses, wherever it is.
- The value was only compared by hand, before and after runs with a model. A change of the code without a run was compared with nothing.

## Fix

The function is in `core/coordinator.py` now, which the fingerprint does not cover. `policy/proposal.py` is again as it was, to the letter.

## Verification

Three tests in `tests/test_fingerprint.py`, on every push:

- `test_the_verifier_is_still_the_frozen_one` compares both halves of the fingerprint with the frozen values. With the line back in, it fails.
- `test_each_file_of_the_sealed_run_is_still_the_frozen_one` compares each of the 18 files in the [frozen list](../../experiments/2026-12-22-sealed-set/setup.json) of the sealed run, and the list itself. The owner asked for it. `policy/proposal.py` is not one of the 18, and some of the 18 are not covered by the fingerprint, so it takes both tests.
- `test_each_file_that_the_fingerprint_covers_is_unchanged` compares the 17 files of the fingerprint to the last character, with any Python. It came a push later. On GitHub, the first test had failed although no file had changed. The second half of the fingerprint rests on the way in which Python writes code back, and Python 3.12.16 there chooses other quotation marks than 3.12.3 here. So that half is now only compared with the Python of the freeze.

## Lesson

**If something must not change, a test has to hold its value.** A rule that people keep by looking is only kept where they look.

## The two tests that failed

Two lists in the same test file name every part that uses the planner, and every long text with a gap in it. The new page was on neither. The first list protects the fingerprint too: the planner may be left out of it only while nothing that judges uses it. The page is on both lists now, and a new check says that only the command line uses the page. We had run the tests that we thought were related, and not these.
