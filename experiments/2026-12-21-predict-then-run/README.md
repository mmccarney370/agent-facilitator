# Do models write better checks after predicting what the code does?

**Status: prediction written, not run. The scores of the experiment that it builds on did not exist yet either.**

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

Not run yet.

## Limitations

- We wrote the tasks, the faults and the right answers.
- The model chooses what to predict, so it can miss the very use that it would get wrong.
- Seeing what the code does now may tempt it to expect the same after the task. We tell it not to.
- With 24 check sets an arm, small differences are chance.
