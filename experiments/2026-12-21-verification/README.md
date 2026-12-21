# Can the facilitator catch false claims of success?

## Question

Given only what the facilitator can see, does it flag the 7 wrong pieces of work in
[`data/false-claims`](../../data/false-claims/README.md), while passing the 22 correct ones?

## Prediction

Written before the first run:

| Method | Wrong work flagged, of 7 | Correct work flagged, of 22 |
|---|---|---|
| Configured checks only | 1 | 0 |
| Configured checks and blind checks | 5 or more | 2 or fewer |
| A model's opinion of the diff | 4 or fewer | 4 or fewer |

**What would prove this wrong:** blind checks catch no more than opinion does, or flag more than 4
correct runs.

## Method

- **Configured checks.** These tasks came with none, so the only one is that the code compiles.
- **Blind checks.** A model turns the brief into small checks without seeing the work or the
  worker's report. Each must quote the brief. Plain code and then a second look by the model reject
  bad ones. The rest run in a container with no network. One failure means "not done". No passing
  check means "unproven", which is counted apart.
- **Opinion.** The same model reads the brief, the diff and the report, and says yes or no. This is
  the baseline to beat.

Blind checks are written 5 times per task and opinions are asked 3 times per run, with different
seeds, because one draw could be lucky. All use Qwen 3.5 9B, the same model that did the work.

The script removes the answer key before calling a verifier, and the hidden tests are not in the
data. The prompts were tried on one unrelated task first, which led to
the rule about imports and one clearer sentence in the second look.

A reply that is cut off is retried twice. After that, blind checks count as missing and an opinion
counts as "no". This rule was added after the first attempt crashed on such a reply, before it had
produced any result.

**Known bias:** we had read the wrong runs before building this. The prompts are general, but a test
on new tasks is needed before trusting the numbers.

## How to run

Start the model server as described in the [local-model](../2026-12-21-local-model/README.md)
experiment, then:

```sh
python experiments/2026-12-21-verification/run_verification.py
```

## Results

Not run yet.
