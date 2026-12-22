# Do models write better checks after predicting what the code does?

**Result: no, so we do not keep it.** With the approved examples it wrote fewer wrong checks, 7 instead of 15, but 5 of 39
wrong pieces were called "done" instead of 4. The rule was written before any run, and does not allow that.

All ten of the larger model's wrong checks in the [check-writers experiment](../2026-12-21-check-writers/README.md)
crashed. The model had seen the whole file each time. Four used `"a" in recent` on a class that does not support
`in`, and six paid money to an account that they had not created. So it did not lack information: it used the code
wrongly with the code in front of it.

## The change

Before the model writes checks, it picks three uses of the code as it is now and predicts what each gives. The tool
runs them in a container. The model then gets the real results, with its wrong predictions marked, and writes its
checks. Everything else stays the same.

## Method

- The eight tasks, the worker's runs and the approved examples of the
  [approved examples experiment](../2026-12-21-examples/README.md), with the same model, seeds and three rounds.
- Two arms, each compared with its twin there: checks written without the examples, and checks written with them.
- Work is judged the way that experiment committed to: the examples also run as checks, a crash is no evidence, one
  dissent blocks "done", and there is no second look.

## The rule

The arm with examples decides, because that is the setup we would use. **We keep the change only if both hold there:**

1. No more wrong work is called "done", and no more correct work is rejected, than without it.
2. It misses at least 2 fewer wrong pieces, or it writes at most half as many wrong checks, and at least 3 fewer.

If its twin has fewer than 2 misses and fewer than 3 wrong checks, there is nothing left to improve there. The result
is then "not shown", and the change stays off.

The bar for the verifier does not move, whatever comes out. If a setup with this change meets the bar, that counts as
a reason to test it on new tasks, not as a pass, because it is the second try on these.

## Prediction

1. Between 1 in 10 and 1 in 3 of the predictions are wrong.
2. Without examples, wrong checks fall by at least a third.
3. With examples there are few wrong checks to begin with, so the change **fails rule 2** and is not kept.
4. It does not lower the misses. Those come from cases that no check looked for, and this does not add any.

**The approach fails if** wrong checks do not fall in the arm without examples. That is where we saw the mistakes.

## Run it

```bash
python run_predict.py write --arm plain
python run_predict.py write --arm examples
python run_predict.py score
```

## Results

Run on 21 December 2026: 24 check sets in each arm, on 39 wrong and 49 correct pieces of work.

| Checks | Predicted first | Wrong checks | Caught | Wrong, unproven | Called "done" though wrong | Correct, rejected | Correct, unproven | Correct, passed |
|---|---|---|---|---|---|---|---|---|
| Without examples | No | 1 of 152 | 32 | 3 | 4 | 0 | 8 | 41 |
| Without examples | Yes | 3 of 141 | 31 | 5 | 3 | 0 | 0 | 49 |
| **With examples** | No | 15 of 140 | 31 | 4 | 4 | 0 | 0 | 49 |
| **With examples** | Yes | 7 of 138 | 31 | 3 | 5 | 0 | 0 | 49 |

**By the rule, on the arm with examples:**

1. No more wrong work called "done": **failed**, 5 against 4. No more correct work was rejected.
2. At most half as many wrong checks, and at least 3 fewer: met, 7 against 15.

Both had to hold.

**Against our predictions:**

| Prediction | What happened |
|---|---|
| 1. Between 1 in 10 and 1 in 3 of the model's predictions are wrong | Right, just: 24 of 72 without examples and 13 of 72 with them |
| 2. Without examples, wrong checks fall by at least a third | **Wrong.** They went from 1 to 3 |
| 3. With examples there are few wrong checks, so it fails condition 2 | **Wrong.** There were 15, and it met condition 2. It failed condition 1 instead |
| 4. It does not lower the misses | Right with examples, 4 to 5. Without them they went from 4 to 3 |

We had also written that the approach fails if wrong checks do not fall without examples. They did not.

**How much this shows:** little either way. With examples, every wrong check, before and after, came from one task, `fill`.
So "half as many" is about one task. The difference in misses is one piece of work. Three faults, `tree-K1`, `roman-R1`
and `limiter-R1`, were missed with examples whether the model predicted first or not. No check looked for them, and
predicting does not make the model look. That is what [second solutions](../2026-12-21-second-solution/README.md) are for.

**The other arm looked better, and that is only a lead.** Without examples, correct work passed went from 41 to 49 of 49,
and misses from 4 to 3 of 39. All 8 of those correct pieces come from **one task**, `limiter`, where a single wrong check
had held them back. The misses changed on three tasks: `split-R2` and `overlay-1` were no longer missed, and `limiter-R1`
newly was. This arm was not chosen to decide, so it changes nothing. The method stays off, and could only come back
through a new test on new tasks with its own rule.

It also costs time: about 1 to 1.5 minutes more for each set of checks.

## Limitations

- We wrote the tasks, the faults and the right answers.
- The model chooses what to predict, so it can miss the very use that it would get wrong.
- Seeing what the code does now may tempt it to expect the same after the task. We tell it not to.
- With 24 check sets an arm, small differences are chance.
