# Does one approved example for each requirement make the checks good enough?

**Status: running. Prediction written before any model saw these tasks.**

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

Not run yet.

## Limitations

- We wrote the tasks, the faults and the right answers, and we approve the examples. A real owner may let a wrong
  example through.
- The examples were approved by people who know the answer key.
- With about 40 wrong pieces, one or two misses decide whether the limit of 1 in 20 is met.
