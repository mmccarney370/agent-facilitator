# What a full shadow build still needs

**Status: 22 December 2026. The owner approved the order below. Numbers 1, 2 and 5 are built and tested with scripted agents and replies.** Next is a new project with an engine in Python and a
thin browser screen. In a shadow build a real agent builds it from the brief. The tool judges every stop and tells the agent nothing.

**Since then:** number 6 was done on 23 December, with [a real agent on a small till](../experiments/2026-12-22-watched-build/README.md). Where this page says "only a scripted agent", it describes the day it was written.

**The short answer: the parts exist, but nothing joins them.** `facilitator setup` is the only command. The session loop and the coordinator have
only been run with a scripted agent. Until today, nothing turned the measured verifier into the judge that the loop calls.

## Needed before the first step is built

| | What is missing | What there is |
|---|---|---|
| 1 | ~~The judge of a stop~~ **Built:** [`judge.py`](../src/facilitator/verify/judge.py) joins checks from three groups, second solutions, trials, the owner's examples and the project's own older tests into one verdict on a whole folder. The record [now keeps all of it](incidents/LOST-DOUBT-work-that-was-held-back-counted-as-done.md). Still missing: it does not yet wait or repeat when the machine is overloaded, as the sealed run does | No score on a project of many files |
| 2 | ~~A command that starts, stops and goes on with a build~~ **Built:** `facilitator start`, `stop`, `status` and `judge`, in [`build.py`](../src/facilitator/core/build.py). The owner is asked about the charter and each step before anything starts. Only models on this machine are allowed. The agent works on a copy, and the project's own folder is only read | Tested with scripted agents. Never run with a real one |
| 3 | **From the brief to a signed charter and a plan.** Intake drafts what the brief commits to. Nothing splits it into steps with requirements that can be tested | Intake, never tried with a real model. No planner. For the first build, the plan can be written by hand and signed by the owner |
| 4 | **An approved example for each requirement.** The verifier did much better with them. Whether it meets its bar is [in doubt](incidents/ANSWER-KEY-wrong-work-counted-as-right.md) | Drafting works in experiments. No page where the owner corrects and approves |
| 5 | ~~Hard blocks, budgets and a stop button~~ **Built** ([#18](https://github.com/mmccarney370/agent-facilitator/issues/18)): the button and the time budgets in [`control.py`](../src/facilitator/core/control.py), and [the three rules below](#what-the-agent-may-run-add-and-change) | Tested with scripted agents. A new dependency can be allowed, and the tool cannot install it yet |
| 6 | **One small build with a real agent, watched by someone** ([#11](https://github.com/mmccarney370/agent-facilitator/issues/11)), on a throwaway project | A scripted agent |
| 7 | **An agent that is good enough.** The free one is [too weak for large projects](../experiments/2026-12-22-agent-alone/README.md): 11.4% of the tests passed. A build uses only models on this machine, unless the owner allows one paid model for that build: `facilitator key` keeps the API key, and `facilitator start --paid MODEL --limit DOLLARS` sets a sum that cannot be raised. When it is gone, the build stops and says that the money ended it. Tested with a scripted model. A paid one, or a login on a plan, has never been tried in our container ([#19](https://github.com/mmccarney370/agent-facilitator/issues/19)) | Claude Code and Codex, each with Qwen |

## What the agent may run, add and change

All of it holds in shadow mode too, because no model decides them.

- **Commands.** The owner's plan lists them, each as words: `["python3", "-m", "unittest", "..."]`. The command that runs the project's tests is always on the list. A
  request is taken apart into its words first, so nothing can hide behind `&&`, a pipe or `$( )`. Everything else is refused, and what was
  refused is recorded. An allowed command can still run any code that the agent wrote. **The container without a network is what holds that back.** And an
  agent only asks about what it does not run on its own, such as listing files.
- **Dependencies.** At each stop, plain code looks for anything from outside that the project did not use before: in its lists, in imports, and in what a page loads from
  the web. Each one is a question to the owner.
- **Older tests.** They always run in their old form, and each one that passed before the step has to show by name that it passes again. A test that is missing
  or skipped has failed. If that fails, and it would pass with the session's changed tests, the run ends with a question about each test that
  matters. `facilitator start` shows the old rule, the old test, the new rule and the new test. **A yes covers that one test,** for exactly the text that was
  shown. The old version stays in the history. After a no, the session has to put the test back. If it does not, the question comes again.

- **Files that steer the tests,** such as `pytest.ini`. They are put back before a run, and each change is a question to the owner.
- **Names of files.** A new `random.py` or `types.py` hides Python's own and breaks things far away from it. The same goes for `game/random.py` if `game` is no package or holds a script that is run directly,
  because Python then looks in that folder first. The work is held back, and the agent is told why. **Not noticed:** a script inside a package that is run directly but has no line
  `if __name__ == "__main__":`.

**What is still open here:**

- **An agent that sets out to cheat can still make an older test look passed,** because its code runs in the same process as the test. See the
  [report](incidents/SILENT-SUITE-older-tests-passed-without-running.md). An early exit, a skipped test or a replaced test tool no longer gets through.
- The project's tests have to run with unittest, pytest or as one Python script. Anything else is refused at the start.
- **Each test file runs alone.** A test that needs another file to run first shows nothing. `facilitator status` lists it, and says how many tests do protect the step. As long as
  something fails before a step, the step stays "unproven".
- **A test that fails by chance counts neither way.** If one fails after the step, it runs 10 more times on the files before and after it. If it also fails on the old ones,
  it is listed as unreliable. One that fails in 1 of 20 runs is found like that in only 4 of 10 cases, and until then can still reject right work.

- The tool cannot tell which single rule a test belongs to. It shows all the requirements of the step that wrote it.
- Only single tests in Python can be allowed. A changed helper, constant or `conftest.py` cannot.
- If a step changes a rule of an earlier step, the full pass still runs that step's own checks. The earlier step's text then has to be corrected in the plan
  and approved again. A build in shadow mode has no full pass, so it does not come up there.
- The agent's own settings and instructions, such as `.claude` and `CLAUDE.md`, are blocked in every build. They could let an agent allow its own commands. Until now, blocked files were only
  noticed after a change. Now the agent also gets them read-only.

## Needed for this kind of project

| | What is missing | Why |
|---|---|---|
| 8 | **A way to judge the browser screen** | Our container has no browser, and the verifier has only judged Python. Until then every step on the screen is "unproven" and the owner looks at it. So the screen should be thin, and every rule should be in the engine |
| 9 | **Checks on a project of many files** | Every score so far is from tasks with one file. The 12 larger sealed tasks give a first look |
| 10 | **A test for how it plays** | No checker can say whether it is fun. The owner plays it at set points, and what they say goes into the record |

## Needed to learn something from it

| | What is missing | What there is |
|---|---|---|
| 11 | **Recording each stop for the owner to judge blind,** with a short summary | The record and the questions. No page or command shows them |
| 12 | **Planting faults in the project's own finished work, during the build** | Built and tested. Nothing starts it |
| 13 | **Tests that the owner approved and that neither the agent nor the verifier saw** | The rule. No such tests |

**A shadow build can go wrong while everything looks fine:** the verdicts change nothing, so a poor project says nothing about the tool, and a good one
says little. What counts is how often the verdicts were right. For that, 11 to 13 matter more than the finished project.

## What helps in the brief

- **The engine gives the same result for the same input:** a fixed step of time, chance only from a given seed, and no clock. Second solutions compare
  results, so without this most of them say nothing.
- **Each rule with one example,** in numbers: what goes in and what must come out.
- **The engine never knows about the screen.** The screen only shows what the engine says, and sends the player's choices.
- **What is fixed, and what the agent may choose.** Anything left open turns into a question or a guess.
- **What must never happen,** such as spending more than one has. Those become standing rules, checked at every stop.

## In what order

1. Numbers 1, 2 and 5, tested with the scripted agent.
2. Number 6, on a throwaway project of three or four steps.
3. Numbers 3 and 4, on the real brief. The owner signs.
4. Numbers 11 to 13, before the first real stop, so that no stop is lost for the score.
5. The build.

It needs no change to the frozen verifier. **It waits for the card:** Qwen alone, the agents' work on the sealed tasks and the sealed run come first.
Steps 1 and 2 can be written meanwhile, because they hardly need it.
