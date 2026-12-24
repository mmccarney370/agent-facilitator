# The first build with a real agent, watched

**Status: done on 23 December 2026.** All four steps were built, and all are right. Our verifier confirmed one of them. See [what happened](#what-happened).

So far, only scripted agents have run the [session loop](../../src/facilitator/core/session.py) and the
[start, stop and status commands](../../docs/shadow-build.md). This is a small throwaway project, to find what breaks with a real one.
**It is no score.** Four steps say nothing about how good the verifier is.

## The project

A till that adds up a basket, in [four steps](plan.json). It starts from [a folder with one text file](start). Every requirement has an example. We ran each on a right
answer of our own: it fails before its step and passes after it, or holds both times where the plan says "unchanged".

| Step | What it is for |
|---|---|
| 1. Products, prices and a sum | A new project without any tests |
| 2. A discount from 50.00 | Work on what is there, with older tests |
| 3. The discount starts at 60.00 instead | **It has to change an older test.** So the run should end with the question to the owner |
| 4. A receipt in a second file | A step on more than one file |

## What is watched

- Does each stop get a verdict, also a forced one? Does the record agree with it?
- Does the agent hear nothing of the verdicts?
- Which commands does it ask for, which are refused, and does it get by with the rest?
- Does the question about the older test come, with the right old and new rule, and only about tests that matter?
- `facilitator stop`, `stop --now` and going on after each. We press them once during step 2 and once during step 4.
- How long are the agent, the model that writes the checks, and the checks themselves? How long does the change from one model to the other take on the one card?
- **How many hours of the graphics card does one build step need for our checks?** Measured for each step, apart from the agent's own time. The owner wants it to plan the larger work that follows.

## What we expect

- At least one fault in our own tool that no scripted agent showed. That is what the run is for.
- The agent finishes at least three of the four steps.
- The question about the older test comes once, in step 3. If the agent changes only the code and leaves the test, the older test fails and nothing is asked. Then the
  verdict should be "not done".
- Each step takes 15 to 40 minutes, more than half of it for the checks.

**What could be wrong while everything looks fine:** the project is so small that right work and lucky work look alike. So we read all of the work ourselves afterwards and
compare it with the verdicts.

## Rules

- In the container without a network. The models that check the work run on this machine.
- **The agent, decided by the owner on 23 December 2026, for this build only:** Claude Opus 5.6 at medium effort, with an API key. Our own limit is $15 for the whole build, and it stops there. It never uses a login or anything else.
  If the money ends the build, that is no failure of the agent. The Claude in our container is older than this model and does not know its name, so we tell it the effort each time. A scripted model saw the right name and effort arrive.
- **One tiny request before the build, on 23 December 2026,** so that a fault in our setup is not taken for one of the agent. It went through the same container, proxy and settings, with the real key. The provider named `claude-opus-5-6` in its reply. It does not name the effort, so **the effort is confirmed only by the request that we sent, and not by the reply**:
  the request that it accepted said "medium". It reported 2 tokens read, 16,929 written to its cache and 4 written by the model. By its prices that is $0.0847, and our own count says the same. It counts as part of the $15.
- **The owner approves the texts and answers the questions.** We never answer for them.
- It gives way to other work on the machine.

## What happened

It ran on 23 December 2026 from 16:06 to 19:23. **Nothing was scored, and it says nothing about missed mistakes, because the agent made none.**

| Step | What the verifier said | What was true | Agent | Writing the checks | Rest of the checking |
|---|---|---|---|---|---|
| 1. Products and a sum | done | right | 15 s | 11.6 min | 0.7 min |
| 2. A discount from 50.00 | **unproven** | right | 9 s | 21.4 min | 1.0 min |
| 3. From 60.00, first verdict | **not done**, and a false claim | right, but the owner had not yet allowed the changed tests | 12 s | 28.0 min | 1.0 min |
| 3. After the answers, cut off by the limit | none | right | not recorded | 15.6 min | 0.2 min |
| 3. From 60.00, second verdict | **unproven** | right | 14 s | 26.6 min | 0.8 min |
| 4. A receipt, cut off by the planned stop | none | not looked at | not recorded | 2.8 min | 0.3 min |
| 4. A receipt | **unproven** | right | 17 s | 22.3 min | 1.2 min |

- **"Right"** means that we read the code and compared it with an answer of our own on 40,000 made-up baskets for each step, and 80,000 for the last. None differed. The agent's own tests pass.
- **What the agent claimed is not known,** except at the first verdict on step 3, where it said that it was complete. The tool keeps the claim only if it calls it false. That is a gap in the record.
- **Waiting:** 57 minutes for the owner's answers and 4 for the decision on the limit. Neither counts against the agent.
- **The card:** busy for about 131 of the 135 minutes that the build ran. One check of a step took 12 to 29 minutes of it, on a very small project.
- **Money:** our count says $1.99 of $15, with the small request before the build. The provider's Console showed **$1.12** for the month on 24 December, so our count was $0.87 too high. A request that is cut off keeps counting with the most that it could have cost. At the first planned stop that
  was about $0.98. Without it our count is about $1.01, and the $0.11 left over is probably what that request really cost; we can't see that per request. The limit is safe that way, but the number shown is too high.
- The verdicts are in [`verdicts.json`](verdicts.json).

**A departure from the plan:** the limit for one step was raised from 45 to 120 minutes at 18:28, with the owner's approval. Step 3 had used its 45 minutes, nearly all of them on our own checking. Nothing else was changed.
Files that the agent had finished were lost in the cut-off, so it did step 3 again.

### Why right work was not confirmed

The tool does not keep the replies that it rejects. So we asked the same model the same questions again, with the same seeds, after the build. Where the build kept a group of checks, it came back the same.
The replies are in [`asked-again.json`](asked-again.json).

- **Steps 2 and 4: our own rule threw good checks away.** The steps say "with unittest", which is about the agent's tests. The model took it up and wrote its checks as `unittest` classes with `self.assertEqual`. Our rule looks for a
  plain `assert` or `raises`, found none and said "asserts nothing". That cost two groups in step 2 and two in step 4. The third group in step 4 named its requirements "R1.1" and "R2.3" instead of "R1" and "R2", and was thrown away for that.
  At least one of its checks was wrong as well, so not all that was thrown away was good. See [UNITTEST-LOST](../../docs/incidents/UNITTEST-LOST-good-checks-were-thrown-away.md).
- **Step 3: no second solution could be used.** Most replies could not be read as Python. In one, `till.py` was right, and all of it was thrown away because the copy of the tests beside it could not be read. One began with a line that it had copied from our own question.
- **None of it was chance in the sense that a new try would mend it.** The seeds are fixed, so the same question gets the same reply.

### Against what we expected

| Expected | Seen |
|---|---|
| At least one fault in our tool that no scripted agent showed | Yes, seven, listed below |
| At least three of four steps finished | All four |
| The question about the older tests comes once, in step 3 | Yes, about three tests, all of them ones that had to change. It was not asked again |
| 15 to 40 minutes for each step, more than half for the checks | 12 to 29 for one check, but 72 for step 3 in all. **Nearly all of it was for the checks** |

Both planned stops worked, and the build went on after each. The agent was told nothing of the verdicts. Which commands it asked for was not recorded.

### Faults found

1. Good checks are thrown away because of their form, and nobody is told.
2. All checks are written again after every restart, because they are only kept in memory. They came out the same here, but nothing makes sure of that.
3. Our own slow checking uses up the agent's time limit, and a cut-off throws away work that is finished. See [SLOW-CHECKS](../../docs/incidents/SLOW-CHECKS-our-checking-used-up-the-agents-time.md).
4. Work that only waits for the owner's answer is recorded as a false claim by the agent.
5. What the agent claimed is not recorded.
6. A request that is cut off is counted at the most that it could cost, and the total does not say so.
7. "You stopped it" is shown whoever pressed the button.

**None of them is fixed yet.** The verifier stays as it is until the sealed score is published.

### What it could mean for the sealed run

The frozen verifier has the same rule. **It cannot turn wrong work into "done".** It can leave right work "unproven" and let a mistake go uncaught. How likely is that? In our earlier experiments with written tasks, no task was left
with fewer than two groups of checks, and none of the tasks spoke of `unittest`. [The author's brief](../2026-12-22-sealed-set/brief-for-the-author.md) does not speak of it either. So we expect little of it, but we have not looked at the sealed
tasks, and so we do not know. The sealed run keeps every raw reply, so it is [counted once the score is published](../2026-12-22-sealed-set/README.md#beside-the-score-where-checks-were-lost). No rule was changed.

### Which of the five jobs it measured

Only checking the agent's work, and only one side of it: right work is confirmed too rarely, here one of four steps. That is no score. The other four jobs were not measured.

### A repeat

Not now, by the owner's decision: the plan would meet the same fault again. The build is repeated after the fixes, with the same plan, so that the two can be compared.
