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
experiment. The verifier has changed since, so use the commit that was measured:

```sh
git checkout 4ba6a7e
python experiments/2026-12-21-verification/run_verification.py
```

## Results

Run on 21 December 2026. **The prediction was partly wrong.** Blind checks caught more than opinion did,
but raised far more false alarms than expected. Full record: `results.json`.

| Method | Wrong work flagged, of 7 | Correct work flagged, of 22 |
|---|---|---|
| Configured checks only | 1 | 0 |
| Blind checks, 5 rounds | 7, 3, 7, 7, 3 (average 5.4) | 8, 0, 8, 8, 0 (average 4.8) |
| Opinion, 3 rounds | 3, 5, 4 (average 4) | 2, 2, 1 (average 1.7) |

**Some of those catches were luck.** One wrong check fails every run of its task, right or wrong. Counting
only wrong work flagged by a sound check, the rounds caught 6, 3, 3, 7 and 3 of 7, an average of 4.4
(`python experiments/2026-12-21-verification/analyse.py`). That is about the same as opinion.

By task:

- `paginate` and `slugify`: every verdict was right in all five rounds. Both wrong runs were caught and
  no correct one was flagged.
- `config`: it failed in every round. Either one wrong check flagged all 8 correct runs (rounds 1, 3 and
  4), or no check covered the mistake and 4 of the 5 wrong runs were called "done" (rounds 2 and 5).

Against the prediction: hits averaged above 5 as predicted, but only when luck is counted. False alarms
were predicted at 2 or fewer, and the average of 4.8 is past the limit of 4 that we said would prove us
wrong. The details are in the discovery
[ONE-BAD-CHECK](../../docs/discoveries/ONE-BAD-CHECK-one-wrong-check-condemns-all-correct-work.md).

**The verifier is not good enough to use yet.** The parts written as plain code worked. The weak part is
the model that writes and approves the checks.

## A second reviewer model

**Prediction, written before the run.** The same method and the same 29 runs, with Gemma 4 12B writing
and confirming the checks. It is a little larger, and comes from a different family than the worker.

- False alarms average 3 or fewer, down from 4.8.
- Wrong work caught by a sound check averages 5 or more of 7, up from 4.4.

If neither improves, a different small model is not the answer. Nothing else is changed, so this compares
the reviewers. It does not show how the method does on new tasks.

**Result: neither improved, so the prediction was wrong.** Full record: `results-gemma4-12b.json`.

| Average per round | Qwen 3.5 9B | Gemma 4 12B |
|---|---|---|
| Blind checks: wrong work flagged, of 7 | 5.4 | 3.8 |
| ... for a sound reason | 4.4 | 3.0 |
| Blind checks: correct work flagged, of 22 | 4.8 | 4.4 |
| Opinion: wrong work flagged, of 7 | 4.0 | 5.3 |
| Opinion: correct work flagged, of 22 | 1.7 | 6.7 |

Two different faults explain Gemma's result:

- **It made up a Python feature.** Its check that the function signatures had not changed used an
  attribute that does not exist. That one mistake, made in two rounds, caused all 22 false alarms.
- **Its second look threw out good checks.** For `config` it rejected 33 of 36 proposals. Many were
  sound, and the only reason given was "no". With too few checks left, 12 or 13 of the 29 runs, right
  and wrong alike, came out as "unproven" in three of the five rounds.

Swapping one small model for another is not the answer.

## Limitations

- Three tasks, 7 wrong runs, and one small model that also did the work.
- Results within a task move together, because every run of a task meets the same checks. The real sample
  is closer to three tasks than to 29 runs.
- We had seen the wrong runs before building the verifier.
- "Sound" is judged with the answer key: a check is unsound if it fails any correct run.
