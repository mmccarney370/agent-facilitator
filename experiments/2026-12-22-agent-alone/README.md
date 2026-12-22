# Is the local agent good enough for the main study?

**Status: planned. The projects, the limits and the prediction below were published before any run.**

The [main study](../../docs/research-plan.md#the-main-study-does-supervision-help) asks whether supervision helps. It can
only show that with an agent that is neither too weak nor too strong. If the agent fails at nearly everything, no help can
save it. If it gets nearly everything right, there is nothing to help with. So we first run the free local agent alone.

## Method

- **Agent:** Qwen 3.5 9B, alone, in the sealed container without a network. One go at each step, in one session for a project.
- **Projects:** three of the 20 projects of SlopCodeBench that run offline, drawn by lot: `file_query_tool` with 5 steps,
  `cfgpipe` with 6 and `file_backup` with 4. That is `random.Random("Qwen alone, 22 December 2026").sample(names, 3)` on the
  sorted names. **They are not used again,** not in the pilot, not in the study, and not to tune anything.
- **A step gets 40 minutes.** Then its files stay as they are, and the next step begins.
- **What we count.** The benchmark has no list of requirements, so its hidden tests stand in for them. The share of a
  project is the share of the last step's tests that pass, which include those of the earlier steps. If the program does
  not start, that is 0. The result is the average over the three projects. We also report each step, the earlier tests
  that broke, and how long it took.
- The agent never sees the tests, and nothing from them is told to it. It gives way to other work on the machine.

## Rule

| Average share of tests that pass at the end | What it means for the main study |
|---|---|
| Under 20%, or two of the three projects under 10% | **Too weak.** This agent is not used. The owner decides whether to pay for a stronger one |
| From 20% to 85% | **Fits.** The pilot can use it |
| Over 85% | **Too strong** for these projects. They would need to be harder |

- **Why 85:** the study asks for a gain of at least 5 in 100 over an agent with the same extra time, and we predict 5 to 15
  over the agent alone. Above 85 there is hardly room for that.
- **Why 20:** below that most of the program is missing. A tool that finds mistakes has little to work on, and whatever it
  gained would say little about agents that people use.
- Three projects are few. An average within 5 points of a limit is reported as "on the edge", and then the owner decides.
- If a fault of ours stops a run, that project is run again and the fault is described here. A bad result is no reason to.

## Prediction

Between 15% and 45%, so more likely to fit than not, with "too weak" the likelier way to fail. The share falls from the first step to the
last in at least two of the three projects. The three together take 4 to 11 hours.
