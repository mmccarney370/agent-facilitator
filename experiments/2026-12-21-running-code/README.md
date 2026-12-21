# Did the worker fail because it could not run code?

## Question

In the [local-model experiment](../2026-12-21-local-model/README.md) the worker failed 3 of 6
runs that changed existing code. It was not allowed to run anything, so it could not check its
work. Were those failures caused by our rules or by the model?

## Prediction

Written before the first run. Out of 10 runs in each condition:

- Commands blocked: 4 to 6 pass.
- Commands allowed: at least 8 pass.
- With commands allowed there is still at least one false claim of success.

**What would prove this wrong:** allowing commands gains fewer than 2 passes. Then the failures
belong mostly to the model, which misreads the brief and so would test for the wrong thing.

## Method

The `paginate` and `config` tasks, five runs each, with Qwen 3.5 9B. `slugify` is left out
because it already passed every run. Two conditions, taken in turn:

- `blocked`: file edits only, as before.
- `allowed`: also any command, inside the container with no network. Python is installed.

The brief is the same except for one sentence that says which condition applies. The worker is
given no tests in either condition. It must end with `COMPLETE: yes` or `COMPLETE: no`, so that
a false claim is counted by rule and not by our reading. The hidden tests decide the result.

Unlike the first experiment, each run saves its whole transcript.

## How to run

Start the model server as described in the first experiment, then:

```sh
python experiments/2026-12-21-running-code/run_conditions.py
```

## Results

Not run yet.
