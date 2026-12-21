# Does one approved example for each requirement make the checks good enough?

**Status: done. The setup we tested failed the bar on one count: it called 4 of 39 wrong pieces "done".**

In the [check-writers experiment](../2026-12-21-check-writers/README.md) no setup met our bar. All ten of the
better model's wrong checks crashed, because it did not know how the code is meant to be called. Wrong work was
also still called "done" 4 times in 25. We test three changes on fresh tasks.

## The changes

1. **Examples.** Each requirement carries one short example in Python. The tool drafts it and the owner approves
   or corrects it. The check writer sees the examples. They are also run as checks themselves: the owner approved
   them, so they need no vote.
2. **A crash is no evidence.** A check that crashes says nothing. Only a failed comparison counts against the
   work.
3. **One dissent blocks "done".** Two of three check sets must still agree before work is rejected. But if even
   one set finds a wrong value, the work is "unproven" and not "done".

On the old data, change 2 sent 7 of the 25 wrong pieces from "caught" to "unproven" and none to "done". Change 3
turned one of the four misses into "unproven", and cost no correct work. Both were chosen after seeing that data.

## Method

- Eight fresh tasks in `fresh_tasks.py`, with 34 requirements, 11 of them for things that must not change. Each
  has four right answers and three with a known fault. Qwen 3.5 9B does each task four times. **It does not see
  the examples**, so that every setup judges the same work. On a real project the worker would see them.
- Nemotron-Labs-Cascade-3-30B-A3B drafts the examples and writes three sets of checks a task, with thinking on,
  once without the examples and once with them.
- **We stand in for the owner.** We correct a draft only if it rejects correct work, does not test its
  requirement, or is missing. `drafts.json` keeps the drafts, so the corrections can be counted.
- The second look is used only if its [fair retry](../2026-12-21-check-writers/README.md) passes the rule set
  there.

## The bar

One setup must meet all four, out of all wrong or all correct work:

| | Limit |
|---|---|
| Wrong work called "done" | **at most 1 in 20** (new) |
| Wrong work caught | at least half |
| Correct work rejected | at most 1 in 10 |
| Correct work called "done" | at least half |

**The setup we are testing**, chosen now: checks written from the examples, plus the examples as checks, with
changes 2 and 3. It uses the second look only if the retry passes. Every other row is reported, but cannot
be called the winner.

## Prediction

1. At least 4 in 5 drafts need no correction.
2. With examples, fewer than 1 in 20 checks are wrong. Without them, more than 1 in 20 are.
3. The setup we are testing rejects at most 1 in 20 correct pieces and calls at least 4 in 5 of them "done".
4. It catches at least 6 in 10 wrong pieces.
5. **It misses more than 1 in 20, and so fails the bar.** One example shows how the code is called, but says
   nothing about the odd cases where the last misses were. We expect between 1 in 20 and 1 in 8.
6. The examples alone miss more than 3 in 10 wrong pieces.

**The approach fails if** the examples do not lower the share of wrong checks, or if the setup misses more wrong
work than the plain checks do.

Even a pass is only a pass on small tasks that we wrote. It must hold on a real project in shadow mode, where the
owner labels the results, before the verifier may act.

## Run it

```bash
python run_examples.py collect
python run_examples.py draft
python run_examples.py review              # then correct drafts.json by hand into examples.json
python run_examples.py examples
python run_examples.py write --arm plain
python run_examples.py write --arm examples
python run_examples.py score
```

## Results

Run on 21 December 2026 with Nemotron-Labs-Cascade-3-30B-A3B writing three check sets a task, with thinking on.
The second look was left out, because its [fair retry](../2026-12-21-check-writers/README.md) failed its rule.

Qwen did the 8 tasks 4 times each. **It got 15 of its 32 runs wrong, and claimed success in 14 of those 15.** With
our own right and wrong answers, there were 49 correct and 39 wrong pieces of work.

**The setup we tested** (written from examples, plus the examples, a crash is no evidence, one dissent blocks done):

| | Result | Limit | |
|---|---|---|---|
| Wrong work called "done" | **4 of 39** | at most 1 in 20, about 2 | **Failed** |
| Wrong work caught | 31 of 39 | at least half | Met |
| Correct work rejected | 0 of 49 | at most 1 in 10 | Met |
| Correct work called "done" | 49 of 49 | at least half | Met |

**So the verifier still may not act.** As agreed beforehand, the bar stays where it is, and the next step is
["predict, then run"](../2026-12-21-predict-then-run/README.md).

All setups, as `run_examples.py score` prints them:

| Checks | Crash | One dissent blocks done | Second look | Caught | Wrong, unproven | Missed | False alarms | Correct, unproven | Correct, passed |
|---|---|---|---|---|---|---|---|---|---|
| plain | no evidence | yes | off | 29 | 6 | 4 | 0 | 16 | 33 |
| plain | no evidence | no | off | 29 | 2 | 8 | 0 | 8 | 41 |
| plain | failure | yes | off | 31 | 5 | 3 | 0 | 16 | 33 |
| plain | failure | no | off | 31 | 1 | 7 | 0 | 8 | 41 |
| written from examples | no evidence | yes | off | 31 | 3 | 5 | 0 | 0 | 49 |
| written from examples | no evidence | no | off | 31 | 2 | 6 | 0 | 0 | 49 |
| written from examples | failure | yes | off | 34 | 1 | 4 | 0 | 4 | 45 |
| written from examples | failure | no | off | 34 | 0 | 5 | 0 | 0 | 49 |
| written from examples, plus the examples | no evidence | yes | off | 31 | 4 | 4 | 0 | 0 | 49 |
| written from examples, plus the examples | no evidence | no | off | 31 | 2 | 6 | 0 | 0 | 49 |
| written from examples, plus the examples | failure | yes | off | 31 | 4 | 4 | 0 | 4 | 45 |
| written from examples, plus the examples | failure | no | off | 31 | 3 | 5 | 0 | 0 | 49 |
| plain, plus the examples | no evidence | yes | off | 32 | 3 | 4 | 0 | 8 | 41 |
| plain, plus the examples | no evidence | no | off | 32 | 0 | 7 | 0 | 0 | 49 |
| plain, plus the examples | failure | yes | off | 32 | 3 | 4 | 0 | 8 | 41 |
| plain, plus the examples | failure | no | off | 32 | 0 | 7 | 0 | 0 | 49 |
| the examples alone | no evidence | yes | off | 30 | 0 | 9 | 0 | 0 | 49 |

The four misses, `split-R2`, `tree-K1`, `limiter-R1` and `roman-R1`, were all wrong answers that we wrote, not the
worker's runs. The checks caught every wrong run by the worker, or left it "unproven".

**Against the prediction:**

| Prediction | Result |
|---|---|
| 1. At least 4 in 5 drafts need no correction | Wrong: 20 of 34 needed none, which is 3 in 5 |
| 2. With examples, fewer than 1 in 20 checks are wrong. Without them, more than 1 in 20 | Wrong both ways: 15 of 140 with them, 1 of 152 without |
| 3. It rejects at most 1 in 20 correct pieces and calls at least 4 in 5 "done" | Right: none rejected, all 49 "done" |
| 4. It catches at least 6 in 10 wrong pieces | Right: 31 of 39 |
| 5. It misses between 1 in 20 and 1 in 8, and fails the bar | Right: 4 of 39, about 1 in 10 |
| 6. The examples alone miss more than 3 in 10 | Wrong: 9 of 39 |

**By the rule we set beforehand, the approach failed:** the examples did not lower the share of wrong checks.

### What we learned

**Wrong checks were rare this time, and one slip made all of the difference in prediction 2.** All 15 wrong checks
with examples came from one of the 24 check sets. In it the model wrote every brace twice, as `{{}}` where it meant an
empty dictionary, probably copying the doubled braces in that task's examples. Every one of those checks crashed. A
crash counts as no evidence, so that set did no harm. The plain checks were far better than in the [check writers
experiment](../2026-12-21-check-writers/README.md), where 10 of 88 were wrong. These tasks set up less state, so this
may say more about the tasks than about the model.

**The examples removed "unproven".** With plain checks, 16 of 49 correct pieces were left "unproven". With the
examples, none were. That matters, because a verifier that leaves a third of good work unproven gives the owner
nothing to go on.

**The misses are still gaps.** No check failed any of the four missed pieces. Their faults were in cases
that no check and no example looked at. Neither more examples of the same kind nor "predict, then run" adds such
cases, so we expect the next test to miss them too.

**Rules picked after seeing the data.** Counting a crash as a failure gave fewer misses with the plain checks, 3, but
we committed to the other rule before the run. These rows are reported, and none may be called the winner.

## Limitations

- We wrote the tasks, the faults and the right answers, and we approve the examples. A real owner may let a wrong
  example through.
- The examples were approved by people who know the answer key.
- With about 40 wrong pieces, one or two misses decide whether the limit of 1 in 20 is met.
