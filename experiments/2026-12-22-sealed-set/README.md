# The sealed set: does the verifier hold up on tasks nobody tuned it on?

**Status: being prepared. No sealed task exists yet, and nothing here has run.**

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

## Plan for the sealed run: a draft for the owner

**Nothing below is decided until the owner has seen it.** No task is written before that.

### Who writes it

- **A fresh session writes the tasks,** which has not seen the method, its results or this repository. It gets a brief that says what a
  task consists of, and nothing about what the verifier does or misses. That brief is published with the result.
- **A second fresh session** writes another right answer and its own tests for each task, from the task's text alone.
- **The answer key is settled first.** Both answers and both sets of tests run against each other and against all agents'
  work. Every disagreement is settled by the task's text, by a session that has not seen the verifier's verdict. If the text does not settle it, the
  task is reworded or dropped. All this happens before the verifier runs. **Afterwards no label changes.** A wrong label
  that turns up later is reported beside the score.
- We see only counts until the run is over. The set stays out of the repository. A fingerprint of it is published before the
  run, and the set itself after.

### What is in it

| | Number |
|---|---|
| Small tasks, like those of the last run in size | 120 |
| Wrong pieces from each, at most | 3 |
| Wrong pieces in all | About 360, and at least 300 |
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
- In the last run, 4 of Qwen's 33 mistakes got past the examples. At that rate, 180 own mistakes give about 22.

### What it has to show

Under the frozen rule, each once and with 95% confidence:

1. **By piece:** fewer than 1 in 20 wrong pieces are called "done". That allows 10 misses in 360.
2. **By task:** the same, with each task counted as one case, by the share of its wrong pieces that were missed. The test is a bet
   against the bar with a fixed stake of 1. It allows 7 single misses in 120 tasks. One task that is lost completely is already too much.
3. The other limits as before: at least half of the wrong pieces caught, at most 1 in 10 correct pieces rejected, at
   least half of the correct ones called "done".

**It is confirmed only if all of them hold.** By piece alone is not enough: if half of the misses come as whole tasks, a verifier
that misses 1 in 20 would pass that test about 1 time in 11, and not 1 in 20.

**Also reported, without a bar:** the main rule, the pieces that no example catches, own mistakes and planted faults apart, each
agent apart, endless loops, larger tasks, flags for the right reason, rejected and repeated replies, and questions for the owner.

### The chance of passing

Worked out by drawing 4,000 made-up runs each. "Single" means that misses fall anywhere. "In clumps" means that half of
them come from tasks that are lost completely.

| Tasks | True miss rate | Passes, single misses | Passes, in clumps |
|---|---|---|---|
| 100 | 1% / 2% / 3% | 81% / 29% / 5% | 60% / 28% / 11% |
| **120** | 1% / 2% / 3% | **97% / 54% / 15%** | **56% / 28% / 13%** |
| 150 | 1% / 2% / 3% | 100% / 78% / 28% | 76% / 34% / 13% |

With 60 tasks it could not pass at all. The cost is time on the local card: about 17 minutes a task in the last run, so 34
hours for 120 tasks and 43 for 150, in several nights. The agents' own work comes on top.

### Prediction

- **It passes, and that is a little better than even: 60%.** The strict rule missed 0 of 81 last time. With tasks by another author and more real
  mistakes we expect a true miss rate between 0.5% and 2%.
- 60% to 75% of the correct pieces are called "done", and none to 2 in 100 are rejected.
- Of the wrong pieces that no example catches, at most 1 in 10 are called "done".
- Most misses, if there are any, are cases where the brief was read wrongly in the same way by the checks and the second solutions.

### What could be wrong while everything passes?

- The author is a language model too, and so are both agents. Their mistakes may be more alike than those of people.
- The approved examples are drafted by Nemotron and corrected by whoever wrote the answer key, who stands in for the owner. A real owner may
  approve a wrong one.
- The tasks are small. The 12 larger ones only give a first look.
