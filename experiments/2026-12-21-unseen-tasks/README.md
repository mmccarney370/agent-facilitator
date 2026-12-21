# Do two plain-code rules make the verifier better on tasks it has never seen?

## Question

The [first verification test](../2026-12-21-verification/README.md) found a verifier that is not good
enough: one wrong check condemned correct work, and work was called "done" when a requirement had never
been tested. Two rules that need no model were proposed:

1. **Original code.** Every check also runs on the code as it was before the work. A check that something
   has *not* changed must pass there, or the check is dropped. A check of a change must not pass there, or
   its passing later proves nothing.
2. **Every requirement.** If any requirement has no check that proves it, the verdict is "unproven" and
   names it.

Do they help on new tasks? And does the second look, where the model judges its own checks, earn its place?

## Prediction

Written before the first run. "Wrong work" and "correct work" are the worker's runs. Rates are averages
over three rounds.

- The worker gets 5 or more of its 24 runs wrong, and claims success in at least 4 of every 5 of those.
- Wrong work called "done": at most 1 in 10 under the new rules with the second look off. The old rules
  call at least 1 in 4 "done".
- Correct work called "not done": the new rules do little here, because most wrong checks are about
  changes, which rule 1 cannot expose. A drop of less than a third from the old rules.
- The price: under the new rules at least 1 in 4 correct runs ends as "unproven".
- With the second look off, more correct work is called "not done", and less ends as "unproven".

**What would prove the rules useless:** wrong work is called "done" as often as before, or more than half of
the correct work can no longer be called "done".

**Added while the checks were being written, before anyone saw a check or a score.** With 13 of the first
17 worker runs wrong, too little correct work was left to measure false alarms. So 18 more right answers
were added as clean controls, for 24 in all, each built in a different way. Prediction for them:

- The new rules with the second look off call at least 1 in 5 controls "not done".
- At least 4 of the 18 check sets reject some correct work under every rule set.

## Method

- **Six new tasks**, in `unseen.py`, 27 requirements in all. Seven of these say that something must stay
  the same, and are marked so by us, as an owner would when approving a plan.
- **24 pieces of work by the worker:** four runs per task by Claude's agent with Qwen 3.5 9B, which cannot
  run commands.
- **18 written pieces:** for each task one right answer and two with a known fault. They are scored apart,
  and they make sure there is wrong work to catch.
- **24 clean controls:** four right answers per task, six of them from the pieces above and 18 in
  `controls.py`. The same saved checks run on them.
- **Checks:** three rounds per task, written by Qwen 3.5 9B from the requirements alone. All rule sets judge
  the same checks, so a difference between them comes from the rules.
- **Four rule sets:** old or new rules, with the second look on or off.
- The verifier code and prompts are frozen in the commit that adds this file. The tasks were not run
  through a model before that.
- `tests/test_unseen_tasks.py` shows that the hidden tests accept each right answer and reject each fault.

A catch counts as sound only if a check spoke against the work that fails no correct work for that task.

Every rate is given with the number of correct and wrong pieces behind it. One wrong check rejects every
right answer to its task, so more controls do not make more independent evidence. The last column of the
scores therefore counts check sets: of the 18, how many rejected any correct work.

## How to run

Start the model server as described in the [local-model](../2026-12-21-local-model/README.md) experiment.

```sh
python experiments/2026-12-21-unseen-tasks/run_unseen.py collect
python experiments/2026-12-21-unseen-tasks/run_unseen.py verify
python experiments/2026-12-21-unseen-tasks/run_unseen.py controls
python experiments/2026-12-21-unseen-tasks/run_unseen.py score
```

## Results

Run on 21 December 2026. **By the test we set beforehand, the new rules failed.** They stopped nearly every
miss, but almost no correct work could be called "done" any more. Full tables: `scores.md`.

**The worker** got 19 of its 24 runs wrong and claimed success in 18 of them. The other ran out of time and
claimed nothing.

**The verifier**, on all 60 pieces, averaged over three rounds. 29 are correct (5 by the worker, 24
controls) and 31 are wrong (19 by the worker, 12 written).

| Rules | Second look | Caught, of 31 | ... for a sound reason | Missed, of 31 | False alarms, of 29 | Correct work passed, of 29 | Check sets that rejected correct work |
|---|---|---|---|---|---|---|---|
| Old | on | 16.3 | 11.3 | 10.3 | 7.0 | 16.3 | 4 of 18 |
| Old | off | 23.0 | 11.7 | 4.7 | 14.3 | 11.3 | 9 of 18 |
| New | on | 15.0 | 11.3 | 0.3 | 5.3 | 1.3 | 3 of 18 |
| New | off | 23.0 | 11.7 | 0.3 | 14.3 | 2.7 | 9 of 18 |

"Missed" means wrong work called "done". Whatever is left in each row was "unproven".

**Against the prediction:**

| Prediction | Result |
|---|---|
| The worker gets 5 or more of 24 wrong, and claims success in 4 of 5 of those | Right: 19, and 18 of 19 |
| New rules, second look off: at most 1 in 10 of the worker's wrong runs missed | Right: none of 19 |
| Old rules miss at least 1 in 4 of them | Half right: 5.7 of 19 with the second look, 2.3 without |
| The new rules cut false alarms by less than a third | Right: by a quarter with the second look on, and not at all with it off |
| At least 1 in 4 correct runs ends "unproven" | Right, and far worse than expected |
| Without the second look: more false alarms, less "unproven" | Right |
| At least 1 in 5 controls called "not done" by the new rules, second look off | Right: 12 of 24 |
| At least 4 of 18 check sets reject correct work under every rule set | Wrong: 3 of 18 with the new rules and second look on |
| **Useless if** more than half of correct work cannot be called "done" | **Met.** 26 to 28 of 29 cannot |

**"Unproven" says nothing about the work.** It was given to about as much correct work as wrong work. It
reflects missing checks. Of 81 chances to prove a requirement (27 requirements, 3 rounds), only 35 were
taken with the second look on:

| What happened to the requirement | Of 81 |
|---|---|
| Proven by a fair check | 35 |
| No check was written | 11 |
| Plain code threw the check out, for invalid Python or for asserting nothing | 13 |
| The second look threw it out | 13 |
| Only wrong checks were left | 7 |
| The only fair check already passed before the work | 2 |

One check set in 18 covered its whole task. **The weak part is the model that writes the checks:** 20 of the
61 checks that got past plain code were wrong.

**The second look earned its place.** It rejected 13 of the 20 wrong checks and only 2 of the 41 fair ones.
This contradicts what we suggested after the first test, which was to drop it.

**Time.** Writing the checks took a median of 7 seconds a task, and the second look 9. Running them took 0.4
seconds. The worst cases were 131, 54 and 21 seconds. On tasks this small, verifying is quick.

### An idea found in this data, not yet tested

Let several independent check sets vote: reject work only if checks from at least two of the three sets fail
the same requirement, and more sets fail it than prove it. On this data, with the second look on:

| | Rejected | Unproven | Called "done" |
|---|---|---|---|
| Wrong work, of 31 | 16 | 15 | 0 |
| Correct work, of 29 | 0 | 29 | 0 |

No false alarms, and half the wrong work caught. But the rule was chosen after seeing the data, so this proves
nothing until it is tried on new tasks. It also calls nothing "done".

## Limitations

- We wrote the tasks, the faults and the rules. The rules were chosen after reading the first test, but not
  after seeing any result on these tasks.
- One small model does the work and writes the checks.
- Results within a task move together, so the real sample is closer to six tasks than to 60 pieces.
- Averages hide large swings: whole tasks flip between rounds with a single check.
