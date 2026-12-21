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

## Method

- **Six new tasks**, in `unseen.py`, 27 requirements in all. Seven of these say that something must stay
  the same, and are marked so by us, as an owner would when approving a plan.
- **24 pieces of work by the worker:** four runs per task by Claude's agent with Qwen 3.5 9B, which cannot
  run commands.
- **18 written pieces:** for each task one right answer and two with a known fault. They are scored apart,
  and they make sure there is wrong work to catch.
- **Checks:** three rounds per task, written by Qwen 3.5 9B from the requirements alone. All rule sets judge
  the same checks, so a difference between them comes from the rules.
- **Four rule sets:** old or new rules, with the second look on or off.
- The verifier code and prompts are frozen in the commit that adds this file. The tasks were not run
  through a model before that.
- `tests/test_unseen_tasks.py` shows that the hidden tests accept each right answer and reject each fault.

A catch counts as sound only if a check spoke against the work that fails no correct work for that task.

## How to run

Start the model server as described in the [local-model](../2026-12-21-local-model/README.md) experiment.

```sh
python experiments/2026-12-21-unseen-tasks/run_unseen.py collect
python experiments/2026-12-21-unseen-tasks/run_unseen.py verify
python experiments/2026-12-21-unseen-tasks/run_unseen.py score
```

## Results

Not run yet.

## Limitations

- We wrote the tasks, the faults and the rules. The rules were chosen after reading the first test, but not
  after seeing any result on these tasks.
- One small model does the work and writes the checks.
- Results within a task move together, so the real sample is closer to six tasks than to 42 pieces.
