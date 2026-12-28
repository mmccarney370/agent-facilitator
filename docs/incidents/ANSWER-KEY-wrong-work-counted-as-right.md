# ANSWER-KEY: wrong work counted as right in our own answer key

**Report ID:** ANSWER-KEY · **Date:** 2026-12-27 · **Status:** the key and the public claim are corrected. The sealed exam is not run yet
**Found:** by a fresh reader in the check of the exam's grades. It failed its test because it rejected two of our controls, and it was right about both.

## Problem

Since 22 December we had written that the verifier meets its bar on our own small tasks. That rests on 176 pieces of work that our answer key calls right or wrong. **Eight that it called right are wrong** for at least one input that their task allows:

| Piece | What goes wrong | Could that really happen? |
|---|---|---|
| `spans-0` | A span that is given twice gets lost | Yes |
| `clock-2` | An error when a jump lands on 29 February | Yes |
| `grades-1`, `grades-2`, `grades-3` | 89,999,999,999,999,999 of 100,000,000,000,000,000 points gives an A, although it is under 90 percent | No |
| `shipping-control0` | The price is 100 too low for 20,000,000,000,000,001 grams | No |
| `clock-control1` | An error for 10,000,000,000 minutes, which is 19,000 years | No |
| `progress-control0` | One part too many for 299,999,999,999,999,999 of 1,000,000,000,000,000,000 | No |

We count strictly, because our brief for the readers says that a piece is wrong if "there is at least one input, allowed by the text", for which it doesn't do what the text says.

| Wrong work called "done", at most 1 in 20 | "Two agree" | "Strict", the rule in the exam |
|---|---|---|
| As published | 1 of 81 | 0 of 81 |
| The two that could really happen | 2 of 83 (2.4%) | 1 of 83 (1.2%) |
| With the three `grades` pieces | 5 of 86 (5.8%) | 4 of 86 (4.7%) |
| **All eight** | **8 of 89 (9.0%)** | **7 of 89 (7.9%)** |

**So strictly counted, the verifier misses the bar on our own tasks, and without the numbers that nobody would enter it meets it.** It called seven of the eight "done" by either rule, and held back `spans-0`. Four other right answers give no result within 2 seconds for such numbers. The briefs say nothing about time, so those stay right.

### A known blind spot: extreme numbers

| Wrong pieces, by what makes them fail | "Two agree" calls "done" | "Strict", the rule in the exam |
|---|---|---|
| Ordinary inputs, such as 29 February or a span given twice | 2 of 83 (2.4%) | 1 of 83 (1.2%) |
| **Only extreme numbers, beyond 1 billion** | **6 of 6** | **6 of 6** |

**The verifier is practically blind to mistakes that only extreme numbers show.** Its checks, its trials and the approved examples come from models that try the inputs one thinks of, and nobody had said how large a number can get. Six pieces are few, but none was held back. Neither row may stand without the other: the first alone hides the blind spot, and the total alone hides that nearly all misses are of this kind.

## Root cause

- **The key was our hidden tests.** What passed them was right. They were written with the tasks, and nobody had tried odd or very large inputs.
- **`spans-0` was known.** The report of 22 December says that it is wrong. The key kept its label, so five days later the piece was drawn as a control that a reader has to call right.
- **The claim was repeated in many places,** and the known mistake stood in only one of them.

## Fix

- [`check_controls.py`](../../experiments/2026-12-22-sealed-set/check_controls.py) tries all 176 pieces on inputs with right results that were written anew from the briefs. The first five pieces were found by the readers and by looking at three tasks. This found the last three.
- The faulty and the doubtful pieces are [no controls any more](../../experiments/2026-12-22-sealed-set/controls-removed.json).
- The README, the research plan and the vision page say "in doubt", with both rules.
- The verifier, the limits and the prediction for the exam are unchanged. So the blind spot is there in the exam too, and [both groups stand beside its score](../../experiments/2026-12-22-sealed-set/README.md#beside-the-score-ordinary-and-extreme-inputs).
- **Planned for the tool, after the score:** the owner is asked how large things can get, and the checks always try the edges of that range. See the [research plan](../research-plan.md#how-large-can-things-get).

## Verification

- **[All that the code found](../../experiments/2026-12-22-sealed-set/controls-checked.txt)** comes out the same in a second run. On ordinary and odd inputs, all four of our own answers to each task agree with the new right results.
- **All 81 pieces that the key calls wrong have a clear fault,** so that side holds.
- **The numbers in the table** come from the saved verdicts. The owner had the first three rows counted apart from us, and they agree.
- `tests/test_reading.py` holds that no removed piece is drawn as a control, that a failed reader stops everything until the new one has read, and that nothing a failed reader disputes gets lost.
- **What it can't show:** a fault that none of our inputs reaches.

## Lesson

**An answer key needs a check of its own, by someone who didn't write it.** And a label that is known to be wrong has to be changed where it is used, not only where it is explained.

**The exam's key can have the same kind of mistake.** That is why fresh readers read a sample of its right pieces before it runs.
