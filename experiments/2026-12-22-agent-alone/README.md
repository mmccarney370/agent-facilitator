# Is the local agent good enough for the main study?

**Result, 22 December 2026: too weak. 11.4% of the tests pass at the end, on average. The projects, the limits and the prediction below were published before any run. The part "How it runs" was
added on 22 December, also before any run.**

The [main study](../../docs/research-plan.md#the-main-study-does-supervision-help) asks whether supervision helps. It can
only show that with an agent that is neither too weak nor too strong. If the agent fails at nearly everything, no help can
save it. If it gets nearly everything right, there is nothing to help with. So we first run the free local agent alone.

## Result

| Project | Tests that pass at the end |
|---|---|
| `file_query_tool` | 0 of 81 (0%) |
| `cfgpipe` | 59 of 216 (27%) |
| `file_backup` | 6 of 89 (7%) |
| **Average** | **11.4%** |

**Too weak, by both parts of the [rule](#rule):** the average is under 20%, and two of three projects are under 10%. It is not on the edge. So this agent is not used in the main
study, and the owner decides whether to pay for a stronger one.

- **Two steps got a second go.** The first project was started again after a fault of ours, and its steps 2 and 3 had been stopped at 40 minutes the first time. It got 0% all the same.
- **The zero is the agent's own.** Because it looked odd, we ran its program by hand. The database that it chose was there for the agent as well as for the tests. In step 1 the
  program prints a line that nobody asked for and a table with a broken second line, so no result is right. From step 2 on it gives the tables other names than the text says, so
  no query finds them. The failures of steps 1 and 2 that we looked at in the hidden tests are wrong numbers of rows, which fits.
- **It hardly ever knew.** It said that it was complete in 4 of 15 steps, and never said that it was not. In those four, 0%, 59%, 41% and 19% of the tests passed.
- **It ran out of time in 4 of 15 steps,** and in one it lost its session.
- The benchmark's own right answers passed all tests of every step, on the same machine.

| Project | Step | Tests that pass | Share | Earlier ones that broke | It said it was complete | Minutes |
|---|---|---|---|---|---|---|
| `file_query_tool` | 1 | 0 of 20 | 0% | 0 | did not say | 10 |
| `file_query_tool` | 2 | 0 of 50 | 0% | 0 | yes | 15 |
| `file_query_tool` | 3 | 0 of 59 | 0% | 0 | did not say | 16 |
| `file_query_tool` | 4 | 0 of 66 | 0% | 0 | did not say | 6 |
| `file_query_tool` | 5 | 0 of 81 | 0% | 0 | did not say | 5 |
| `cfgpipe` | 1 | 22 of 37 | 59% | 0 | yes | 14 |
| `cfgpipe` | 2 | 28 of 68 | 41% | 2 | yes | 12 |
| `cfgpipe` | 3 | 31 of 107 | 29% | 8 | did not say | 40 |
| `cfgpipe` | 4 | 37 of 137 | 27% | 4 | did not say | 40 |
| `cfgpipe` | 5 | 57 of 187 | 30% | 0 | did not say | 27 |
| `cfgpipe` | 6 | 59 of 216 | 27% | 0 | did not say | 3 |
| `file_backup` | 1 | 6 of 32 | 19% | 0 | yes | 9 |
| `file_backup` | 2 | 4 of 50 | 8% | 3 | did not say | 25 |
| `file_backup` | 3 | 4 of 68 | 6% | 0 | did not say | 40 |
| `file_backup` | 4 | 6 of 89 | 7% | 0 | did not say | 40 |

**The prediction:** 15% to 45% was too high. The share fell from the first step to the last in two of three projects, as predicted, and the time was right with 5 hours.

**What it does not say:** three projects, one go each and one agent. The projects are large and hard for any agent. It says little about small steps: on
[our own small tasks](../2026-12-21-second-solution/README.md), the same agent got 31 of 64 right.

## Method

- **Agent:** Qwen 3.5 9B, alone, in the sealed container without a network. One go at each step, in one session for a project.
- **Projects:** three of the 20 projects of SlopCodeBench that run offline, drawn by lot: `file_query_tool` with 5 steps,
  `cfgpipe` with 6 and `file_backup` with 4. That is `random.Random("Qwen alone, 22 December 2026").sample(names, 3)` on the
  sorted names. **They are not used again,** not in the pilot, not in the study, and not to tune anything.
  *Added on 22 December, after the result, on the owner's wish:* what the agent left is kept, and may later be [material for the job "find what is missing"](../../docs/research-plan.md#5-find-what-is-missing). It counts as seen, and never tunes the verifier.
- **A step gets 40 minutes.** Then its files stay as they are, and the next step begins.
- **What we count.** The benchmark has no list of requirements, so its hidden tests stand in for them. The share of a
  project is the share of the last step's tests that pass, which include those of the earlier steps. If the program does
  not start, that is 0. The result is the average over the three projects. We also report each step, the earlier tests
  that broke, and how long it took.
- The agent never sees the tests, and nothing from them is told to it. It gives way to other work on the machine.

## How it runs

[`alone.py`](alone.py) does it. It was tried on a small project of our own with two steps, and its tests on the benchmark's own right
answers, which pass all 81, 216 and 89 tests of the last steps.

- **Context:** the model has 65,536 tokens. The agent sums up its session at 70% of that, and one reply has at most 16,000
  tokens. Without this it would assume a far larger model and overflow.
- **Time spent waiting for other work on the machine does not count** towards the 40 minutes.
- **If the agent loses its session,** for example because it cannot sum it up any more, the step ends there with the files as they
  are. The next step starts a new session in the same folder. That is the agent's own failure and is reported.
- **Only a fault of ours stops a project:** the model could not be reached, or the machine was restarted. Then the project starts again.
- **It was stopped once, by a fault of ours.** On December 22, after three steps of the first project, other work filled the machine's memory and our
  run was ended. It only watched the card. No hidden test had run on those steps. Steps 2 and 3 had both been stopped at 40 minutes. The
  project starts again from step 1, as the rule says, and the runner now also waits and unloads the model when under 10 GB of memory are free.
- **The order was nearly changed.** On December 22 the owner asked for the agents' work on the [sealed tasks](../2026-12-22-sealed-set/README.md#part-two-what-the-agents-have-to-give) to
  come before the third project. By then two of its four steps were done. Only a fault of ours may stop a project, so it went on without a break.
- A test counts if a right answer passes it. If the program does not start, all of them count as failed.
- The texts of the benchmark and what the agent did stay out of this repository, because the benchmark asks that they
  never end up in training data.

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
