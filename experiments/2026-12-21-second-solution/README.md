# Does a second solution find the odd cases that no check tried?

**Status: planned. This prediction and rule were committed before any code for the method was written, and before
any model saw a task for it.**

In the [approved examples](../2026-12-21-examples/README.md) test, the verifier called 4 of 39 wrong pieces
"done", against a limit of 1 in 20. All four passed every check, because no check tried the inputs that break them.
The Roman numeral answer, for one, was wrong only for numbers that use "CD", such as 400. Better-written checks
will not find such inputs. Something has to go looking for them.

## The method

1. **A second solution.** A model that sees the brief and the approved examples, **but not the work**, writes its
   own small version of the code the task changes.
2. **A trial.** The same model, in a separate request, writes `trial(module, rng)`. It uses only the public names
   in the brief, makes up a random case from `rng`, runs it on `module`, and returns what it saw. It never sees
   either solution.
3. **Plain code compares.** In the container, the trial runs on the work and on the second solution with the same
   300 seeds. Each run is a separate process with a time limit. An exception counts by its type, so the same
   exception on both sides is agreement.
4. **What a difference does.** It never rejects work by itself. Work that the checks called "done" becomes
   "unproven" if any seed gives a different result. The owner sees the smallest such case, by the length of the
   trial's output, with both results.
5. **What says nothing.** A seed where the trial crashes on both sides, or times out on either, counts for
   nothing. A second solution that fails one of the approved examples is not used.
6. **Three of each.** Three second solutions a task, each with its own trial, to match the three check sets. One
   that disagrees is enough to make the work "unproven", in the same way that one dissent blocks "done".

## Method of the test

- **Smoke test, not scored:** the four known misses from the approved examples test, and the 49 correct pieces of
  that test, to find faults in the code. It is reported, but counts for nothing.
- **Scored on new tasks.** Eight new tasks, written and committed in this folder before the method runs on them.
  Each has a brief, approved examples, four right answers and three wrong ones. Every wrong answer gets its fault
  by a rule fixed now: one in a boundary value, one in a branch that is missing or merged with another, and one
  that is wrong for one class of input only. Qwen 3.5 9B also does each task four times.
- The checks are the setup tested in the approved examples test: checks written from the examples, plus the
  examples, a crash is no evidence, one dissent blocks "done". Nemotron-Labs-Cascade-3-30B-A3B writes the checks,
  the second solutions and the trials, with thinking on.
- **We measure** how often a second solution is itself right, by running its trials against our own right answer.
  For wrong work it did not flag, we count how often the second solution had the same fault. For correct work, we
  count how often a wrong second solution made it "unproven".
- **The sealed confirmation set stays sealed.** It is used only once something passes the bar on these tasks.

## The rule

On the new tasks, the setup with second solutions must meet the whole bar:

| | Limit |
|---|---|
| Wrong work called "done" | at most 1 in 20 |
| Wrong work caught | at least half |
| Correct work rejected | at most 1 in 10 |
| Correct work called "done" | at least half |

It is kept as a step forward, even if the bar is missed, only if it calls at least 2 fewer wrong pieces "done"
than the same checks without it, halves that number, and still calls at least half of the correct work "done".
The rows without it are reported, and the same checks with it and without it are compared on the same work.

## Prediction

1. **Smoke test:** it flags at least 3 of the 4 known misses.
2. **Second solutions are often wrong themselves:** between 1 in 5 and 1 in 2 have at least one seed where they
   differ from our right answer. The same model makes the same slips as when it writes checks.
3. **That costs correct work:** with one dissent enough, between 1 in 10 and 1 in 3 correct pieces become
   "unproven" that the checks alone called "done". Correct work called "done" stays above half.
4. **Shared faults are rare:** in at most 1 in 10 of the wrong pieces that it does not flag did every second
   solution have the same fault.
5. **On the new tasks, wrong work called "done" at least halves.** Whether it reaches 1 in 20 is close. We expect
   it does, but would not be surprised if it misses by one piece.

**The method fails if** it flags fewer than half of the wrong pieces the checks miss, or makes more than a third of
the correct work "unproven".
