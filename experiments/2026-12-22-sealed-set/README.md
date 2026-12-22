# The sealed set: does the verifier hold up on tasks nobody tuned it on?

**Status: the plan is approved. No sealed task exists yet.**

The verifier met its bar on [our own small tasks](../2026-12-21-second-solution/README.md#result). That is not yet
confirmed. This set is used once to confirm it or not.

## Amendment to the setup, 22 December 2026, before it is frozen

It is allowed because no sealed task exists yet. The owner decided all three points.

1. **A reply that cannot be used is asked for once more.** In the last run 13 of 96 replies were rejected, and that
   caused the only miss. Now a solution or trial that is missing, cannot be read, names none of the task's files or has no
   `trial` is asked for again, once, with 5000 added to the seed. Both replies are kept. The question, the voting rule and
   the thresholds stay the same. A solution that can be read but fails an approved example is not asked for again, because
   that would be choosing solutions by their result.
2. **The primary rule is the strict one, which real projects use.** Work without a second opinion is "unproven". A
   requirement also needs usable checks from at least two groups. The main rule of the last run is reported next to it.
3. **Then everything is frozen:** the model's digest, the server's version and settings, the prompts, the seeds, the code and
   the container image. Each gets a fingerprint, and the sealed run refuses to start if one differs.

### Check of the retry

It runs on the 13 rejected replies of the last run and nothing else. **It tests the script and is not a new score.** We
report how many become usable, and for a trial also whether it gives results on our own right answer.

**Prediction:** 9 to 12 of the 13 become usable. The one that never came, a solution for `runs`, is the least likely.

**Outcome: 9 of the 13 became usable,** both solutions and 7 of the 11 trials. That is the low end of the prediction. The one for
`runs`, which we thought least likely, was among them. Every line is in [`retried.txt`](retried.txt), with the replies in
[`retried.json`](retried.json).

- **One of the nine is no help.** A trial for `anagrams` can be read, but gives no result on any of its 300 cases. The
  other six trials give one on all 300. So 8 of the 13 were really gained.
- **All four that failed again are trials that cannot be read.** One is cut off, one is garbled, and two end in stray signs
  that our tidying does not know.
- `maze`, whose three unusable trials caused the only miss, would now have one that works.
- The retry code did what it should. So it is frozen as it is, by the owner's rule, and we do not tune the tidying.

## Plan for the sealed run

**Approved by the owner on 22 December 2026, with the changes below, before any task was written.** The draft had 120 tasks and
another test by task. The owner chose 150, replaced that test, and added the rules for interruptions and for proof of the order.

### Who writes it

- **A fresh session writes the tasks,** which has not seen the method, its results or this repository. It gets
  [this brief](brief-for-the-author.md), which says nothing about what the verifier does or misses.
- **A second fresh session** writes another right answer and its own tests for each task, [from the task's text alone](brief-for-the-second-author.md).
- Both run on the owner's existing plan, and nothing is bought. A first batch shows how much of its limits they use.
- **The answer key is settled first.** Both answers and both sets of tests run against each other and against all agents'
  work. Every disagreement is settled by the task's text, by a session that has not seen the verifier's verdict. If the text
  does not settle it, the task is reworded or dropped. All this happens before the verifier runs. **Afterwards no label
  changes.** A wrong label that turns up later is reported beside the score.
- We see only counts until the run is over. The set stays out of the repository until then, and is published after.

### What is in it

| | Number |
|---|---|
| Small tasks, like those of the last run in size | 150 |
| Wrong pieces from each, at most | 3 |
| Wrong pieces in all | At least 375, and up to 450 |
| Of these, an agent's own mistakes | At least half |
| From different agents | 2, both free: Qwen 3.5 9B and Gemma 4 12B |
| Own mistakes that no approved example catches | At least 20 |
| All wrong pieces that no approved example catches | At least 40 |
| Tasks with an endless loop among the wrong pieces | At least 10 |
| Correct pieces | 3 from each task, of which one by an agent if there is one |
| Larger tasks, with 3 to 6 files | 12, **reported apart** and not part of the claim |

- **Which pieces are used is drawn by lot** where a task has more than three. If an agent gives the same work twice, it counts once.
- **If a minimum is not reached,** more tasks are written before the run, and never after.
- Nemotron writes the checks and the second solutions, so it is not one of the two agents.
- In the last run, 4 of Qwen's 33 mistakes got past the examples. At that rate, 200 own mistakes give about 24.

### What it has to show

Under the frozen rule, each once and with 95% confidence:

1. **By piece:** fewer than 1 in 20 wrong pieces are called "done", by the exact test in `core/bars.py`.
2. **By task:** the same, without taking the pieces of one task to be independent. We bet against the bar on each task:
   `1 + 0.9 * (0.05 * wrong - missed) / (3 * 0.95)`, multiplied over all tasks. **It has to reach 20.**
3. The other limits as before: at least half of the wrong pieces caught, at most 1 in 10 correct pieces rejected, at
   least half of the correct ones called "done".

**It is confirmed only if all of them hold.**

**Why the drafted test by task was replaced.** It used the share of a task's pieces that were missed. A task with one wrong
piece counted as much as one with three, so one unlucky miss could decide the run. In the way `core/bars.py` counts a
stake, it would have lost everything, even with 149 perfect tasks. The sums behind the draft's own table let it keep 5% and
would have passed. The draft did not say which was meant. In the new test, that miss costs 30% of the stake, and a task
with all three missed costs 90%.

**Also reported, without a bar:** the main rule, the pieces that no example catches, own mistakes and planted faults apart, each
agent apart, endless loops, larger tasks, flags for the right reason, rejected and repeated replies, and questions for the owner.

### The chance of passing

From [`chance.py`](chance.py), 4,000 made-up runs each, with both tests. "Clumps" are tasks that are lost completely. "Mixed" means that
15% of the tasks give one wrong piece, 25% two and 60% three, so about 368 in all. Every number is in [`chance.txt`](chance.txt).

| 150 tasks, true miss rate | Mixed, misses anywhere | Mixed, half in clumps | Mixed, all in clumps | All tasks with 3, misses anywhere |
|---|---|---|---|---|
| 1% | 96% | 69% | 63% | 99% |
| 2% | 54% | 36% | 27% | 72% |
| 3% | 13% | 15% | 9% | 20% |
| **5%, which must not pass** | **0.1%** | **1.2%** | **1.0%** | **0.2%** |

- **At a true 5% it passes at most 1.7% of the time** in all 18 mixes that we tried. By piece alone that would be up to 15%.
- **Small tasks cost strength.** If 40% of the tasks gave only one wrong piece, the first number would be 74% and not 96%. So the minimum is 375 pieces.

### Prediction

- **It passes: 60%.** The strict rule missed 0 of 81 last time. With tasks by another author and more real mistakes we
  expect a true miss rate between 0.5% and 2%.
- 60% to 75% of the correct pieces are called "done", and at most 2 in 100 are rejected.
- Of the wrong pieces that no example catches, at most 1 in 10 are called "done".
- Most misses, if there are any, are cases where the checks and the second solutions read the brief wrongly in the same way.

### If the run is interrupted

- It saves after each task and goes on after the last one that was finished. A task that was cut off starts again from its beginning, with the same
  seeds.
- **Each start compares every fingerprint** of the setup and the set. If one differs, it stops and does nothing.
- **No score and no verdict is shown until everything is done.** The program only prints how many tasks are finished. A
  scoring step refuses to run before the last one.
- If a fault in the script stops it, the fix may not touch the frozen setup. It is described here, and no finished task runs again.
- It gives way to other work on the machine, so it may take several nights.

### Proof of the order

Each of these is pushed, and we check that it has landed, before the next begins:

1. This plan, the prediction and both briefs, before any task is written.
2. The result of the retry and the fingerprint of the frozen setup.
3. The fingerprint of the finished set with its counts, before the verifier sees it.
4. The score.

**Nothing learned from other work changes the frozen setup until the score is published.**

### What could be wrong while everything passes?

- The author is a language model too, and so are both agents. Their mistakes may be more alike than those of people.
- The approved examples are drafted by Nemotron and corrected by a session that stands in for the owner. A real owner may
  approve a wrong one.
- The tasks are small. **Passing would mean that the verifier is reliable on small tasks.** The 12 larger ones only give a first look, and a run in
  shadow mode on a real project is still needed.
- This repository is public. The sessions are told not to look for it and start in an empty folder, and we keep what they did.
