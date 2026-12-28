# The sealed set: does the verifier hold up on tasks nobody tuned it on?

**Status: the setup is frozen, and the first 10 tasks are written. Next, two agents do them. No verdict exists.**

Whether the verifier meets its bar on [our own small tasks](../2026-12-21-second-solution/README.md) is in doubt since 27 December 2026, because our
answer key had mistakes. This set is used once to show whether it does.

## Amendment to the setup, 22 December 2026, before it is frozen

It is allowed because no sealed task exists yet. The owner decided all three points.

1. **A reply that cannot be used is asked for once more.** In the last run 13 of 96 replies were rejected, and that
   caused the only miss. Now a solution or trial that is missing, cannot be read, names none of the task's files or has no
   `trial` is asked for again, once, with 5000 added to the seed. Both replies are kept. The question, the voting rule and
   the thresholds stay the same. A solution that can be read but fails an approved example is not asked for again, because
   that would be choosing solutions by their result.
2. **The primary rule is the strict one, which real projects use.** Work without a second opinion is "unproven". A
   requirement also needs usable checks from at least two groups. The main rule of the last run is reported next to it.
3. **Then everything is frozen:** the model's digest, the server's version and settings, the prompts, the seeds, the code and
   the container image. Each gets a fingerprint, and the sealed run refuses to start if one differs.

### Check of the retry

It runs on the 13 rejected replies of the last run and nothing else. **It tests the script and is not a new score.** We
report how many become usable, and for a trial also whether it gives results on our own right answer.

**Prediction:** 9 to 12 of the 13 become usable. The one that never came, a solution for `runs`, is the least likely.

**Outcome: 9 of the 13 became usable,** both solutions and 7 of the 11 trials. That is the low end of the prediction. The one for
`runs`, which we thought least likely, was among them. Every line is in [`retried.txt`](retried.txt), with the replies in
[`retried.json`](retried.json).

- **One of the nine is no help.** A trial for `anagrams` can be read, but gives no result on any of its 300 cases. The
  other six trials give one on all 300. So 8 of the 13 were really gained.
- **All four that failed again are trials that cannot be read.** One is cut off, one is garbled, and two end in stray signs
  that our tidying does not know.
- `maze`, whose three unusable trials caused the only miss, would now have one that works.
- The retry code did what it should. So it is frozen as it is, by the owner's rule, and we do not tune the tidying.

## The setup that gets frozen

The owner reviewed the runner on 22 December 2026. **They found the scoring, the bet and the locks right, and asked for the eight changes
below.** All of them were made before the freeze, and before any sealed task existed.

It has two parts, and `setup.json` holds the fingerprints of both:

| | What it is | After the freeze |
|---|---|---|
| **The verifier,** [`sealed_verifier.py`](sealed_verifier.py) | The model's digest, the server's version and settings, prompts, seeds, thresholds, the code, the container image, Python and all its packages, the scoring | **Never changes** |
| **The schedule,** [`sealed_run.py`](sealed_run.py) | When a task runs, when it waits, how it is saved | May be repaired by a published note, which holds the exact change. Finished tasks stay valid |

- **It uses the verdict rule of a real session,** `settle` in `verify/verdict.py` and `with_opinion` in `verify/second.py`. The last
  run had its own copy of the rule.
- **It gives the same verdicts as the last run.** [`replay.py`](replay.py) sends the replies that were saved then through it.
  Piece by piece and under all three rules, 0 of 528 verdicts differ. Everything is in [`replay.txt`](replay.txt). It ends in
  "NOT CONFIRMED", as it has to: 16 tasks are far fewer than the plan asks for. This is a check of the script and not a new score. The older runner gave the same. This is the reviewed one, at `5afdda5`, which was then frozen on 22 December 2026: [`setup.json`](setup.json). Three tasks were disturbed by a busy machine and repeated, as planned. The comparison script needed one more line after the split into two halves, to load the sixteen tasks. It is not part of what is frozen.
- **The verifier never sees which pieces are wrong.** The answer key is a file of its own. The run only compares its fingerprint.
- **The set is sealed by code.** It counts the pieces and refuses a set with less than the plan asks for. Then it writes down
  the fingerprints of the tasks and the key.
- **It takes longer than planned.** Three old tasks with the real model took 19, 22 and 33 minutes. At that rate, 150 tasks take 48 to 82 hours of
  card time and not 43.

### The changes from the review

1. **Each result gets a fingerprint when it is finished.** After each night the list goes to GitHub, with the number of each task and no
   verdict. The score compares the results with that list, and refuses if an earlier version of the list said anything else.
2. **A disturbed comparison never counts.** It is stopped and done again, however often. The old rule accepted the sixth.
   If a task has waited 6 hours, the owner is told why.
3. **It gives way when memory runs short.** Under 10 GB, it unloads the model and waits for 24. A comparison starts only with 24 GB
   free, because three containers may take 12. It is stopped below 8 GB, and repeated if the computer ended any program for lack of memory,
   or if Docker failed or was restarted.
4. **The code that runs is what gets the fingerprint.** It takes the files that Python really loaded. Before, a copy could be checked
   while the main folder ran. It refuses if anything comes from outside its own folder.
5. **It runs from a separate copy with its own Python environment,** so daily work cannot touch it. The setup is compared before and after each
   task, and not only at the start.
6. **The set needs correct pieces too:** at least 400, and 75 of them by agents. Without any, the limits on correct work would have passed on
   nothing. In the last run, 11 of 16 tasks had correct work by an agent, which would be about 100 of 150.
7. **The schedule can be repaired,** as said above. Before, any repair would have thrown away every finished task.
8. **A task that breaks the verifier twice is "unproven" for every piece,** is named in the result, and the run goes on. With more
   than 3 of them, nothing is confirmed. A model server or Docker that is down does not count as a try, up to five times for each task.

**Our own containers could have caused endless waiting.** The old measure was the load, which counts processes that want to run. Work that
starts 1,200 of them drove it to 236, while its containers used the six processors that they may have. So now it measures
the share of all processors in use. Six of 32 can never look like an overload, and the same work passes undisturbed.

**Work that fills its own container is not a disturbance.** The kernel's log says which limit was hit. A piece that takes more than its
4 GB fails every time, and that is its own fault.

**What the score says about made-up verifiers,** with 380 wrong and 450 correct pieces in 150 tasks:

| Made-up verifier | Has to be | Is |
|---|---|---|
| Perfect | Confirmed | Confirmed |
| Misses 4 of 380, each in another task | Confirmed | Confirmed |
| Misses 19 of 380, so 1 in 20 | Not confirmed | Not confirmed |
| Loses one whole task of three | Confirmed, the stake falls to a tenth and still reaches 20 | Confirmed |
| Loses two whole tasks | Not confirmed, although it passes by piece | Not confirmed |
| Misses the only wrong piece of a task | Confirmed | Confirmed |
| Perfect, but the set has 300 wrong pieces | Refused when sealed, and not confirmed | Both |
| Calls 224 of the 450 correct pieces "done" | Not confirmed. With 225 it is | Both |
| Calls everything "unproven" | Not confirmed | Not confirmed |

| Perfect, but the set has no correct pieces | Refused when sealed, and not confirmed | Both |
| Perfect, but it cannot judge 3 tasks | Confirmed | Confirmed |
| Perfect, but it cannot judge 4 tasks | Not confirmed | Not confirmed |

**The locks,** tested the same way: a killed run goes on after the last finished task. A changed prompt, setting, task, label, result or scoring code is
refused, and so is a change to the schedule without a published note, or a score before the end. We put 51 faults into the scoring, the locks
and the waiting, one at a time, and the tests notice each. Three of them were only noticed after we had added tests.

## Plan for the sealed run

**Approved by the owner on 22 December 2026, with the changes below, before any task was written.** The draft had 120 tasks and
another test by task. The owner chose 150, replaced that test, and added the rules for interruptions and for proof of the order.

### Who writes it

- **A fresh session writes the tasks,** which has not seen the method, its results or this repository. It gets
  [this brief](brief-for-the-author.md), which says nothing about what the verifier does or misses.
- **A second fresh session** writes another right answer and its own tests for each task, [from the task's text alone](brief-for-the-second-author.md).
- Both run on the owner's existing plan, and nothing is bought. A first batch shows how much of its limits they use.
- **The answer key is settled first.** Both answers and both sets of tests run against each other and against all agents'
  work. Every disagreement is settled by the task's text, by [a third session](brief-for-the-reader.md) that has not seen the verifier's verdict. If the text
  does not settle it, the task is reworded or dropped. All this happens before the verifier runs. **Afterwards no label
  changes.** A wrong label that turns up later is reported beside the score.
- **We start with 10 tasks and then stop** until the owner answers. We report how much of the plan's limits they used, how many were reworded or dropped, and how many
  wrong pieces the agents gave. Counts only, and nobody opens the tasks.
- **Code reads the transcripts of the sessions,** for any use of files or the web outside their folder. If a session looked at this project, its tasks
  are thrown out.
- [`authors.py`](authors.py) starts them. Each works in an empty folder outside of the home folder. **Its Python runs in our own container, which holds only
  that folder and has no network,** by [`boxed.py`](boxed.py). It may run nothing else, and its file tools are kept to its folder. A test in
  the suite tries to read this project from inside, and so did a session without a task: neither found it. The transcripts are still checked,
  as a second lock. (22 December 2026, after the first author's session: the check counted the script that runs their Python as "looked for another
  author", three times. Looking at the paths showed that and nothing else, so the tasks stay, and the check no longer counts a session's own script.) What they hand in has [this form](how-to-hand-in.md).
- We see only counts until the run is over. The set stays out of the repository until then, and is published after.

### The first 10 tasks

Written on 22 December 2026, after the freeze. Counts only, and nobody has opened a task.

| | |
|---|---|
| Tasks, with right and wrong answers | 10, with 10 and 30 |
| Improve code that is there | 3 |
| Tasks with a wrong answer that never ends | 1 |
| Both authors' answers pass both sets of tests | 10 of 10 |
| Wrong answers that both sets of tests refuse | 29 of 30 |
| Settled by the third session | 1: the second author's tests had missed a fault. The task was kept |
| Reworded or dropped | 0 |
| Sessions that looked outside | 0 of 3 |

All three sessions are the same model. If the text can be misread in a way that this model always misreads it, all of them agree and nobody notices.
The larger tasks were not part of this batch.

### Part two: what the agents have to give

**Written on 22 December 2026, before any agent did one of these tasks and before anything ran on the card for it.** The
question is whether tasks this clear still lead the agents into enough mistakes.

**On these 10 tasks, the two agents together have to give at least:**

| | Needed | Why |
|---|---|---|
| Different wrong pieces | 13, with at least one from each agent | The set needs about 190 from 150 tasks |
| Correct pieces | 5, **each from another task** | The set needs 75 |
| Mistakes that no approved example catches | 1 | The set needs 20 |

The numbers are the owner's. "Each from another task" and the limits below are our reading of them, and it is the stricter one. [`agents.py`](agents.py) counts, by these rules:

- **Each agent does each task twice.** It works as in the last run: in the container, with 3 minutes, and without running commands.
- **Only what the set can use counts.** The set takes at most 3 wrong pieces from a task, so a fourth does not count here. It takes one correct
  piece by an agent from a task, so five correct ones on one task would count as one.
- **Identical work counts once,** also when both agents gave it. Comments and layout make no difference.
- **Wrong** means that both authors' tests refuse it, and **correct** that both accept it. If they differ, a fresh session settles it from the text,
  before any verdict of the verifier exists. If it changes the text, the agents do that task again.
- **Work that changed nothing is not a piece.** Work that was cut off by the time limit counts, as in the last run, and we say how
  many of the wrong ones that are. The same goes for work that Python cannot read. If most of the 13 are of these two kinds, they are easy to catch, and we say so.
- **The approved examples** are drafted by Nemotron. A fresh session approves or corrects them [from the text](brief-for-the-stand-in.md), with
  both right answers beside it and **without having seen any wrong one**. Code checks that each passes on both.

**Ten tasks are few. A near miss is a warning and not a proof.**

**If there are too few mistakes,** in this order:

1. Each agent does each task 5 times instead of 2, and identical work still counts once.
2. Only if that is not enough, the author's brief changes: new tasks get more requirements that affect each other, and the text stays just as clear.

**These 10 tasks stay in the set either way.** None is dropped for being easy.

**Prediction:** 8 to 16 different wrong pieces, so it is about even whether two tries are enough. Of the correct ones, more than 5 tasks. One to three
mistakes get past the examples. Qwen makes more mistakes than Gemma.

**What could be wrong while the counts look good:** the mistakes may come from a few hard tasks and not from the kind of task. So we also report on how many tasks there was
one. And the set also needs mistakes that look right, which 10 tasks can hardly show.

**The order on the card.** The owner asked for this part to come before the third project of [Qwen alone](../2026-12-22-agent-alone/README.md). When they
wrote that, the third project was already in its third step of four. Its published rule lets only a fault of ours stop a
project, so it finishes first, and this part comes right after it.

**Stopped twice, on 22 December 2026 at 14:52 and shortly after 15:00, with nothing counted yet.** All 20 tries by Qwen were done. In Gemma's first try, it wrote a tool call that
nobody can read. The model server answers that with an error, and our script took every error of the server for a fault of ours and stopped. By the
[published rule](../2026-12-22-agent-alone/README.md) it is none: the model was reached. If such tries were thrown away, the ones in which Gemma struggles would be missing. So now they count, and we report
how many there were. The second time, Gemma repeated the same words without end and the server cut it off. It is the same kind of thing, so we went through all of the server's messages and
listed those of this kind in [`agents.py`](agents.py). A server that crashed or ran out of memory stays a fault of ours. These two tries were not kept and are done again. Nobody has looked at them.

**So Gemma's result may look slightly better than it is:** two tries were lost to our script, both while it was struggling. This is said beside the counts. The script does not change again, unless by the
published rule there is a fault of ours. Then the try that stopped it is kept.

**Timeouts, written down on 22 December 2026 before any work was graded.** The owner asked for it. Part two runs beside other work on the machine, and a slow machine can end right work at a time limit. Until now the
authors' tests ran a second time after any failure, but the examples did not. So:

- If a time limit ends a comparison while the machine is busy, the comparison does not count. It is done again once the machine is calm, however often. **That is the same for right and wrong work,** and it is decided before anybody
  sees a result.
- Busy means what it means in the sealed run: more than 75% of all processors in use, in any 5 seconds of it.
- If a time limit ends it on a calm machine, it counts. Then the work is too slow, or it never ends.
- It goes for both authors' tests and for the examples, also when the examples are checked against the right answers.
- We report how many timeouts there were of each kind, and how many of the wrong pieces a time limit ended.
- What this cannot see: a test that measures time itself and does not say so when it fails.

**The agents' own time limit is another matter, and we say so before any work was graded.** The 3 minutes cut off 18 of Gemma's 20 tries and 10 of
Qwen's 20. From 14:00 to 15:20 the machine was mostly busy, up to 99%. All of Qwen's tries and Gemma's first few fell into that time. From 15:20 to 16:03 it was calm, less than a third in use, and Gemma was still cut off every time.
So most of Gemma's are its own slowness on this card, but some of Qwen's and of Gemma's first ones may not be. By the published rule this work counts, and it stays: it is an agent's own unfinished work. But these
tries say little about how good either agent is with enough time.

**The sealed run at the lowest priority, tried on 22 December 2026** with a made-up comparison, while other work used all processors. It did not start the comparison once. Without that first wait, it stopped the comparison both times
within the minute and accepted no result. So its rules for waiting and repeating hold at this priority. The other half, on a calm machine, is still to be tried. The priority does not reach our containers: Docker starts them at the normal one,
with 2 processors each at most. So it is a busy machine that can slow the checks, and not our priority.

**The agents' time from now on, decided on 22 December 2026 before any work was graded.** The owner decided it, because 28 of the 40 tries ran into the 3 minutes. Unfinished work is easy to recognise
as wrong. If most of the set's mistakes were of that kind, the verifier could pass and little would be proven. The set needs mistakes that look finished. So:

- **These 10 tasks and their 40 tries stay as they are,** under the rule published above.
- **Every try after them gets more time,** the same for both agents. How much is measured on 8 of the [16 old tasks](../2026-12-21-second-solution), which are not in the set, on a calm machine, with 20 minutes for each try. The limit is the shortest
  of 5, 10, 15 and 20 minutes with which **at least 3 in 4 tries of each agent end by themselves**. If none does, the owner decides. We look only at the time and not at how good the work is. The owner's guess is 10.
- **If part two needs five tries,** the extra ones get the new limit and are reported apart.
- **In the full set, at least half of the agents' own wrong pieces come from tries that ended by themselves.** If there are too few, more tasks are written before the run. The pieces are still drawn by lot.
- A try beside other work does not count for this and is done again: if more than half of the processors were in use in any minute of it, or if it had to wait for the card.
- "Ended by itself" means that the agent stopped working. Work that was cut off is not, and neither is work that broke off with an error. If two tries gave identical work and one of them ended by itself, it is finished work.
- **The verifier's result is reported apart for finished and for cut-off work.** The main claim stays as published, over all pieces.
- **The report on part two** gives the wrong pieces in the same two groups, and says plainly if most were cut off.

**When our long runs work.** The owner's own work comes first. [`hours.py`](hours.py) starts and stops our runs by the owner's rule of 22 December 2026:

- It starts when the machine is plugged in, nobody else uses the card, and less than a quarter of the processors were in use: for 5 minutes from 11 PM to 7 AM, and for 15 minutes at any other time.
- It stops and frees the card if more than half of the processors were in use over 5 minutes, if anybody else uses the card, or if the machine is unplugged. Two short things are not stopped, because they cannot go on where they were: a push with its checks, and an approval session.
- **Only one of our own commands runs at a time,** since 26 December 2026. A push waits until the agents' tries are over. Only beside the sealed run, which lasts for days, a push may run: whatever a busy machine disturbs there is done again. [Why](../../docs/incidents/PUSH-BESIDE-TRIES-our-tests-ran-beside-a-timed-try.md).
- No time that was measured beside the owner's work counts.
- While something runs, the computer does not go to sleep. If it does anyway, or restarts, what was in progress is thrown away and done again. A result is written in one go, so a file is either complete or not there.

The sealed run was stopped twice in the middle, with a real process and a made-up set, both the soft and the hard way. It went on each time, lost no finished task, and every result had the same fingerprints. A task that
is cut off starts again from its beginning.

**The order, changed by the owner on 22 December 2026.** After this part comes the [small watched build](../2026-12-22-watched-build), and only then the other 140 tasks and the sealed run. The build is short, and a fault that it shows in
the verifier should be known before 10 to 20 nights are spent. The frozen setup stays as it is. If the build shows that it should change, we stop and the owner decides. Such a change is only possible until the first
sealed task runs, with a dated note.

The agents' tries on the other 140 tasks may fill nights in which the build has to wait, because they do not use the verifier. The owner allowed that on the same day, on two conditions: the time limit is measured and written down
here, and the owner has seen the counts of this part. If these call for five tries or for another author's brief, we ask first.

**Result of part two, graded on 22 December 2026.** The rules above reached GitHub at 19:12 (`4ad095d`). The first grade was at 19:57.

| Different pieces | Qwen | Gemma | Together | Needed |
|---|---|---|---|---|
| Wrong, and finished | 10 | 0 | 10 | |
| Wrong, and cut off | 10 | 0 | 10 | |
| **Wrong** | **20** | **0** | **20** | 13, with some from each |
| Tasks with correct work | 0 | 0 | **0** | 5 |
| Wrong, and no approved example catches it | 4 | 0 | 4 | 1 |

- **It is not enough:** there is no correct piece and none from Gemma. The mistakes alone would do.
- Half of the wrong pieces were cut off, and Python cannot read one of the 20. Qwen said of all 10 finished ones that they are complete.
- No check ran into a time limit, on a busy or on a calm machine. All 10 tasks have a wrong piece, and no task had to be settled.
- The stand-in for the owner changed 15 of the 41 drafted examples: 13 that refused right work and 2 that missed what they should catch.
- **Is the grading at fault?** The authors' right answers went through the same grading: all 38 comparisons passed. So no.
- **Our prediction was mostly wrong.** We expected 8 to 16 wrong pieces, correct work on more than 5 tasks, and 1 to 3 mistakes past the examples.

**Gemma's 20 tries changed nothing, and we do not think that this says much about Gemma.** From 15:16 until the model was unloaded at 16:03, every request after the first in a try failed, because the model repeated itself. Waiting between
its new attempts used up most of the 3 minutes. Above we called that Gemma's own slowness, and that was wrong. In the evening the same model did 16 throwaway tries on the same tasks, with the same settings and in one load of 40 minutes: no
such failure, and it changed files in 8 of them. We could not bring the fault back, so the cause is not proven. The tries stay on record as they are. See the
[incident report](../../docs/incidents/STUCK-MODEL-a-failing-server-looked-like-a-weak-agent.md). The two tries that our script lost, as said above, both fell into the time shortly before.

**The new time limit is 5 minutes,** by the rule above, measured on the evening of 22 December 2026 on a calm machine. All 16 tries on old tasks ended by themselves: Qwen's after 20 to 152 seconds, Gemma's after 13 to 100. The old tasks are
easier than these: in the 16 throwaway tries on these tasks, 3 minutes still cut Gemma off 6 times. So 5 minutes will probably cut some off as well.

**The sealed run on a calm machine,** the half that was still open: with the made-up comparison, at the lowest priority, it started after 5 seconds, compared once and accepted the result.

**The model server was restarted on 22 December 2026, and its cloud is off.** This is done by a settings file (`"disable_ollama_cloud": true` in a home folder that only our server reads) and not by a variable, because the fingerprint of the
setup covers the variables. **So the fingerprint does not show this change.** The models are the same, the sealed copy still says "the setup is the frozen one", and the server refuses a cloud model.

One saved question about a made-up task was asked 12 times, always with the same seed. The second answer before the restart and all 10 after it, over four loads, are identical. The first one, on the old server, was different, and
we do not know why. So the same question does not always give the same answer, and a repeat of the sealed run may differ in places.

**Five tries, decided by the owner on 23 December 2026, before the first of them.** There are enough mistakes but no correct work, and Gemma's tries say little. So each agent does each of the 10 tasks 5 more times, with 5 minutes a
try: 100 tries. They are numbered 3 to 7, and both agents take turns. The 40 old tries stay on record with their grades. **The new ones are counted on their own, and what ten tasks have to give is asked of them alone.**

**A stuck server.** The same rule for both agents. It goes by the errors of the model server alone, and never by what the agent wrote:

- **The sign:** three requests in a row in one try end with an error of the server (a 5xx).
- **The check:** first the server's log, the errors and the state of the card are saved. Then the model is loaded again and gets the last of the three requests three times. The agent's time stands still meanwhile.
- **Stuck** means that all three now go through: without an error until the end of the reply, or for two minutes. Then the server was at fault, and the try is thrown out and done again. If even one fails, the errors are the agent's own, and the try goes on.
- A model that fails by itself half of the time would look like a stuck server in at most 1 of 64 such checks. That is the price of this rule, and it is the same for both.
- A server that crashed, ran out of memory or did not answer is our fault as before, and the try is done again.
- **At most 3 repeats for a fault of the server.** After the fourth fault the try is given up. It is then missing, counts neither for nor against the agent, and is reported. If three tries in a row are given up, the run stops.
- What this cannot see: an error in the middle of a reply that had begun without one, and a server that writes nonsense without an error.

**A busy machine.** A try is thrown out and done again, however often, if more than half of the processors were in use in any minute of it, or if it had to wait for the card. Code decides that from the load alone, before anything else about the try is
looked at. Our own run used at most 11% in a trial, so it cannot throw out a try by itself, and we report the highest use. A try during which the run was stopped for the owner's work is done again as well.

**What is reported:** for each agent, how many tries were thrown out for the server, for the load, and by a stop. The thrown-out ones are kept and not graded.

**If there is still too little correct work, this ends here.** No more tries, and no other target. We then say why we think so, and the owner decides.

**Prediction, before the first try:** correct work on 2 of the 10 tasks, so again too little. 25 to 40 different wrong pieces, some from each agent, most of them finished. 4 to 8 mistakes past the examples. No more than 5 tries thrown out for the server.

**Result of the five tries, 23 December 2026.** The rules above reached GitHub at 04:25 (`78badd2`). The first try began at 04:32, the last ended at 09:05, and the first grade was at 09:20. The 40 old tries keep their grades.

| Different pieces | Qwen | Gemma | Together | Needed |
|---|---|---|---|---|
| Wrong, and finished | 33 | 14 | 47 | |
| Wrong, and cut off | 11 | 1 | 12 | |
| **Wrong** | **44** | **15** | **59** | some from each |
| Wrong, with at most 3 from a task | | | **30** | 13 |
| Correct | 6 | 16 | 22 | |
| Tasks with correct work | | | **8** | 5 |
| Wrong, and no approved example catches it | | | **25** | 1 |

- **It is enough.** Every task has wrong work, and two have no correct one.
- 19 of Gemma's 50 tries changed nothing. The agents said of 46 of the 59 wrong pieces that they are complete. Python cannot read one.
- **Thrown out and done again:** no try, for either agent, for any reason. No server got stuck, so the new rule was never needed. No check ran into a time limit.
- **Five pieces were disputed,** on two tasks. A fresh session read them and found the first author's tests at fault both times. Both tasks stay, with the same words, and all five pieces are wrong.
- **The examples miss 25 of 59 mistakes.** We had expected about 1 in 8, from the last run. So the set will be harder for the verifier than we thought, and our 60% for passing may be too high. We leave that number as it was predicted.
- **Our prediction was wrong again.** We expected correct work on 2 tasks, 25 to 40 wrong pieces, and 4 to 8 past the examples. It was right that most would be finished and that few tries would be thrown out.

**The other 140 tasks, decided by the owner on 23 December 2026, before the first of them was written.** They are written like the first ten, in 14 batches. If that uses more than 8% of the owner's weekly limit, we stop and ask. Then each
agent does each task **3 times**, with 5 minutes a try and the same rules for a stuck server and a busy machine. Two tries would be enough for the mistakes. But the set needs a correct piece by an agent from 75 tasks: from the first ten we expect
about 80 of 150 with two tries, and about 98 with three. The verifier and our prediction of 60% stay as they are.

**A check of the grades, written down on 23 December 2026, before any of these tasks is graded.** The owner asked for it: among the first ten tasks, an author's tests were at fault more than once. If both authors are wrong in the same way, nobody
notices. (Changed the same day, also before any grade: the draw no longer hangs on a commit, because its maker can remake that until it suits. The reader is now tested, and it is said what 1 to 3 wrong grades mean.)

- **When:** after everything is graded and settled, and before the fingerprints of the set are published. So a mended grade is in them.
- **From what:** all different pieces by the agents, right or wrong, on which both authors' tests agree. Not from tasks that a session settled, because those have been read already.
- **The list first.** It has one line for each of these pieces, with its fingerprint, task and grade, in the order of the fingerprints. Above them is a random word, so that nobody can guess the list from its fingerprint. We publish the list's SHA-256, and the
  list itself with the set after the sealed run.
- **The draw.** The same commit names two future rounds of the public random source [drand](https://drand.love), network "quicknet": the first comes out at least two hours later, the second a day after that. If the first is out before the commit is on GitHub, both are void, and
  new ones are named. The value of a round is SHA-256 of its signature. The pieces are put in the order of SHA-256 of `value:fingerprint`, and the first 20 are taken, at most one from a task. The code is [`gradecheck.py`](gradecheck.py).
- **How:** a fresh session gets the task's text and the piece, and no tests, grade, agent or other answer. It may run code. It says right or wrong for each, and which requirement decides it.
- **The reader is tested as well.** Among its pieces are 10 controls from our [open practice tasks](../2026-12-21-second-solution), and never from sealed ones. It is not told that there are any. Five have a right grade: 3 correct pieces and 2 wrong ones. Five have a grade that we made wrong on
  purpose: 3 wrong pieces that we call right, and 2 correct ones that we call wrong. The first round draws them as well, in the order of SHA-256 of `value:reader:name`, at most one from a task for each reader.
- **The pass mark:** the reader catches at least 4 of the 5 wrong grades, and rejects at most 1 of the 5 right ones. **If a reader fails, the check does not count, and the sealed run waits** until the owner has decided. We do not simply ask another reader.
- **Disputed** is a piece on which the reader does not agree with the grade. A second fresh session then reads those pieces in the same way, mixed with 10 other controls and under the same pass mark. It is not told which are which.
- **A wrong grade** is one that both sessions reject. Then that task is settled as any other: from its text, for all of its pieces. A disputed piece that is not a wrong grade stays as it is, and is counted.
- **If one grade or more of the 20 is wrong,** 40 more are drawn with the second round, from other tasks, and read in the same way by a new session with 10 controls of its own.
- **If 1 to 3 of the 60 are wrong, the sealed run goes ahead.** The report gives their number and its 95% range beside the score: 1 of 60 means 0.04% to 8.9%, 2 of 60 mean 0.4% to 11.5%, and 3 of 60 mean 1.0% to 13.9%. **If more than 3 are wrong, it does not start,** and the owner decides.
- **We report** how many were disputed and how many were wrong, whatever comes out. The results of the controls stand beside that, and do not count among the 20 or the 60.
- **What it can show is little:** with no wrong grade among 20, up to about 14% could still be wrong, at 95% confidence. These sessions are the same kind of model as the authors, so they can share a misreading. The controls are of our own making, so their style may differ from the rest.

**One try was thrown out by mistake. Decided by the owner on 25 December 2026, before any of these tries is graded: the first one counts.** It was Gemma's, in batch 14. It reached its five minutes while a reply was still arriving, and
the script took that for a fault of the server ([report](../../docs/incidents/CUT-OFF-LOST-a-normal-time-limit-looked-like-a-server-fault.md)).

- **Why the first:** by the rules above, a try is only thrown out for a fault of the server, a busy computer or a stop. None of them was there. Work that was cut off by the limit counts.
- **The second try is kept as "not counted",** and nothing is deleted. [`counts.py`](counts.py) swaps the two once all tries have ended, and refuses if anything is graded.
- **What we knew when we proposed it:** that the first try had changed no file. By the rules above, such work is not a piece. So the first try adds none, and the second might have. That is why the published rule decided and not our proposal. Nobody has looked at what the second one changed.

**The other four that were thrown out,** all of them Gemma's as well, and all rightly by the published rules. No task was opened for this list:

| Batch, try | When | Why |
|---|---|---|
| 6, second | 24 December, 06:15 | The owner's own work needed the card, so our run stopped |
| 9, first | 24 December, 15:29 | The model server was stuck: 3 errors in a row, and the same request went through 3 times after loading the model again |
| 11, second | 24 December, 23:25 | The same |
| 14, first | 25 December, 08:01 | The same |

**All tries have ended: 25 December 2026, 13:31. These are the counts before any grade.** The two tries above were swapped at 13:32.

| | Qwen | Gemma | Both |
|---|---|---|---|
| Planned, done and counted | 420 | 420 | 840 |
| Ended by themselves | 301 | 365 | 666 |
| Cut off by the time limit | 118 | 55 | 173 |
| Broke off with an error, counted | 1 | 0 | 1 |
| Thrown out by the rules, and done again | 0 | 4 | 4 |
| Second tries, not counted | 0 | 1 | 1 |
| Changed no file, so no piece of work | 0 | 103 | 103 |

- **The last line:** 73 of Gemma's 103 ended by themselves and 30 were cut off. Only 7 of the 103 had met an error of the server at all. So 737 tries have something to grade.
- **Complete:** 140 tasks, 2 agents and 3 tries each, and none is there twice.
- **The verifier is still frozen:** the same fingerprint, and all 18 files as listed in `setup.json`.
- **Nobody opened a task, as far as records show.** We searched the 509 records of all Claude sessions on this computer for 814 lines that stand in one task only, and found none. Two control phrases were found. This can't see what a person opens.
- **A sentence of the rules that we first left out:** "A server that crashed, ran out of memory or did not answer is our fault as before, and the try is done again." It doesn't apply to the first try of batch 14. The server's log shows that it was answering: that reply began without an error, ran for 4 minutes 50 seconds, and ended in the same second as the try's five minutes.

**The grades come before the examples. Written down on 25 December 2026, before any of these tries is graded.** For the first ten tasks, the approved examples came first and the grades after them, because `agents.py` works in that order. For
the other 140 there are no examples yet. The owner has allowed the grading, and wants to be asked before any session uses their plan. Approving examples takes such sessions, so:

- [`grading.py`](grading.py) runs the same grading now: both authors' tests on all tries that changed something. That needs no model and no session.
- The examples are drafted and approved later, as published. Then `grading.py caught` adds whether they catch a wrong piece. It changes no grade.
- **It can't change what comes out:** a grade never depended on the examples. Nemotron, which drafts them, and the session that approves them see no work by an agent and no grade, as before.
- We had told the owner that the grading needs no model. That is true of the grades and not of the examples, and we had not said so.

**What the grades say. Counted on 25 December 2026, between 15:12 and 15:31.** Batches 2 to 15, with 140 tasks and 840 tries. Counts only: nobody has read a task or a program.

| | Qwen 3.5 9B | Gemma 4 12B | Both |
|---|---|---|---|
| Right: both authors' tests accept it | 45 | 223 | 268 |
| Wrong: both refuse it | 375 | 90 | 465 |
| Doubted: only one of them accepts it | 0 | 4 | 4 |
| **Graded** | **420** | **317** | **737** |
| Changed no file, so there is nothing to grade | 0 | 103 | 103 |

- **No test ended differently when it ran a second time.** 9 pieces ran into the time limit of a test, also on a calm machine. They count as wrong, as published.
- **Wrong work is mostly not unfinished work:** 333 of the 465 wrong pieces come from tries that had ended by themselves, and the agent had called 331 of the 465 complete.
- **The 4 doubted pieces** come from 2 tasks. A session has to settle them, and the owner is asked first.
- **These are no scores of the verifier.** It has seen none of this work.

**Which minimums are reached, with the first ten tasks:** at most 3 wrong pieces count from each task.

| | Needed | There now |
|---|---|---|
| Wrong pieces, by the agents alone | 375 in all | 411 |
| Tasks with a right piece by an agent | 75 | 119 of 150 |
| Wrong pieces that no approved example catches | 40, and 20 of them by agents | 29 by agents in the first ten tasks. The others have no examples yet |
| Tasks with an endless loop | 10 | Counted when the set is put together |

**The larger tasks:** after this part, the authors write 2 of the 12, and we report what they used of the owner's limits.

**The approved examples and what they catch. Counted on 26 December 2026 at 13:31.** Nemotron drafted 621 of the 624 examples for batches 2 to 15 in one night. 14 fresh sessions, one for each batch, approved or corrected them, and all 140 tasks can be used.

| | |
|---|---|
| Changed, because right work would have failed | 149 of 624 |
| Changed, because the draft did not test its requirement | 52 |
| Written new, because there was no draft | 3 |
| Changed without saying so | 0 |
| **Wrong pieces by agents that no approved example catches,** batches 2 to 15 | **117 of 469** |
| The same with the first ten tasks | **146 of 548.** The set needs 20 by agents and 40 in all |
| Right pieces by agents that an approved example refuses | 0 of 268 |

- **The first two larger tasks, counted at 16:28 on the same day, look worse** ([all twelve](#what-came-of-the-twelve-larger-tasks) turned out less bad than these two):

| Drafts by Nemotron that a session had to correct | 150 small tasks | The first 2 larger ones |
|---|---|---|
| Right work would have failed | 162 | 9 |
| The draft did not test its requirement | 54 | 2 |
| There was no draft | 3 | 0 |
| **All together** | **219 of 665, or 33%** | **11 of 14, or 79%** |

- **More than one mistake in four gets past the examples.** In the last run it was about one in eight. So this set is harder for the verifier than the one before, and we leave the prediction of 60% as it is.
- **Two sessions settled the 4 doubted pieces,** in batches 4 and 6. Both tasks stay with the same words. Both times the first author's tests were at fault, and all 4 pieces are wrong.
- **What it used:** 16 sessions, and the figure of the owner's weekly limit stood at 40% before the first and after the last. It only shows whole points.

**Three times, our program stopped to have a look at a session.** After each one, it searches the session's log for any word or path that points outside its folder, and starts no other one until that is explained. It had looked at these sessions only once they were over. We looked at the word or path alone, not at the tasks.

| Session, on 26 December 2026 | What it tried to do | Why it was harmless | Its work |
|---|---|---|---|
| 12:55, settling the doubted pieces of batch 4 | It ran a command with the word "subprocess" in it, twice. That is Python's way to start another program, and could reach outside | Its commands run in a container without a network, which only holds its own folder. It started the tests there. The authors' sessions had done the same | Kept |
| 13:10, approving the examples of batch 8 | It tried to read a file outside its folder: its own output, which had been too long, so that Claude Code had put the rest there | It was refused, so it read nothing. The file held only what the session itself had printed | Kept |
| 13:18, approving the examples of batch 11 | It wrote a file with "http://" in it, once | It was text in a file. Nothing opened it, and the container has no network | Kept |

- **No session ran twice,** so no work was replaced by other work.
- **After each stop, the program lets exactly that case pass** and still stops at everything else: the word "subprocess", a refused read of the session's own output, and an address as text in a file that is written. An address in a command still stops it.
- **None of them saw or named this project,** or looked into the folder of another session.

**How the larger tasks are written. 26 December 2026, before the first of them.** The author's brief asks for one file, so they get [a brief of their own](brief-for-the-larger-tasks.md): 3 to 6 files that need each other, 4 to 7
requirements, and one of the three faults sits where two files meet. [`larger.py`](larger.py) hands it out. Everything else is as for the small ones: the second author, the third session, the
approved examples, and both agents with 3 tries of 5 minutes each. That time was measured on small tasks, so more of these will be cut off. We say how many, and it stays, because these tasks are no part of the claim.

**The check of the grades, what was still open. 26 December 2026, before the list was published.** The rules above stay as they are. [`reading.py`](reading.py) carries them out, and the reader gets [this brief](brief-for-the-grade-reader.md).

- **The list** covers the 150 small tasks, with the first ten. The larger ones are no part of the claim, and can come later.
- **What the reader sees** is a numbered folder for each piece, with the task's text, the code that was there before and the finished work. The numbers follow the public value as well. Nothing says that some are controls.
- "10 other controls" means: none that an earlier reader had.

| | |
|---|---|
| Pieces on the list | 780: 278 right and 502 wrong, from 142 of the 150 tasks. The other 8 were settled by a session, or have no graded work |
| SHA-256 of the list | `6d331df3526961e13f5c88d30097950ab14486b2f43b890670f6d43ed1436e5d` |
| First round | 35176891, on 27 December 2026 at 01:13 UTC |
| Second round | 35205691, on 28 December 2026 at 01:13 UTC |

**What the first check found: 1 of the 20 grades is wrong.** Two sessions read on 26 December 2026, between 20:13 and 20:25 (01:13 and 01:25 UTC on the 27th). Counts only. We publish this before the second round is out.

| | First reader | Second reader |
|---|---|---|
| Graded pieces read | 20, one from each task: 8 graded right and 12 graded wrong | the 1 disputed piece |
| Disputed | 1 | 1, the same |
| Controls: wrong grades caught, at least 4 of 5 | 5 of 5 | 5 of 5 |
| Controls: right grades rejected, at most 1 of 5 | 1 of 5 | 1 of 5 |
| Passed | yes | yes |

- **The direction:** we had graded that piece as right, and both readers say that it is wrong. So it is 1 of the 8 right grades and none of the 12 wrong ones. Both authors' tests had accepted the piece.
- **Why the direction matters for the score:** a verifier that finds the fault in such a piece would be blamed for a false alarm, and one that misses it would be praised.
- **Both readers lean to being strict.** Each of them also rejected one of its 3 correct controls that we had graded right. So this grade may be right after all. The text decides that in the next step, and the count stays at 1 either way.
- **How far this goes:** 1 of 20 means 0.1% to 24.9%, at 95% confidence. So the published rule asks for 40 more grades with the second round.

**How the task of the wrong grade is settled again.** It was not done at once, because we had wanted to wait for the 40 others. Now it is done before the second round comes out. Written down and published before that session ran:

- **The rule stays:** a fresh session settles the task from its text, for all of its pieces. Code then grades all tries on that task with the tests on which the session settled. If the text does not settle it, the task leaves the set.
- **What the rule did not say:** until now, the session that settles only got pieces on which the two sets of tests disagree. Here they agree. So it gets every different piece of the task, and [its brief](brief-for-the-reader.md) gets one paragraph more: both sets of tests can agree and still be wrong, in either direction. It is not told that a reader rejected a piece, nor which one. This is `reading.py settle`.
- **The published list does not change,** and neither does the second draw. It leaves out the 20 tasks of the first one anyway.
- **The lot for the small tasks is known already,** so a changed grade can change which pieces it picks. Nobody looks at that before the task is settled.

**What came of it: the grade was wrong.** The session ran on 27 December 2026 at 04:35 (09:35 UTC). Counts only.

- **The text decides against the piece,** as both readers had. So three sessions that did not know of each other say the same.
- **Both authors' tests were at fault:** they agreed, and both missed the same mistake. The examples that were approved for this task miss it as well.
- **The task keeps its words and stays in the set.** Its 6 tries are now 1 right and 5 wrong, and were 2 right and 4 wrong before.
- **No other grade has changed.** We compared all 1,052 from before and after.
- **What this means for the other grades that say "right":** two sets of tests that agree are no proof. 1 of the 8 right grades that were read was wrong, which can mean anything from 0.3% to 52.7% of all of them. None of the 12 wrong ones was, which still allows up to 26.5%. The published rule looks at both together, and it stays. **After the second round, we say how many of the right grades and how many of the wrong ones were read, and how many of each were wrong,** because a wrong "right" makes the verifier's false alarms look too many. Then come [20 more of the right ones](#twenty-more-grades-that-say-right).
- **The session also read both authors' own answers for this task.** It found neither at fault, and both pass the tests on which it settled. They count as right pieces in the exam too.

#### Twenty more grades that say "right"

**Decided by the owner on 27 December 2026, and written down more than two hours before the second round comes out.** Only 8 right grades had been read, and 1 of them was wrong.

- **20 pieces that are graded right,** from the same published list, at most one from a task, and none from the tasks of the 20 or of the 40. [`reading.py`](reading.py) draws them: `read 5`.
- **The draw:** the second round, 35205691. The right pieces are put in the order of SHA-256 of `value:right:fingerprint`. The controls and the order in which the reader sees everything follow the same value, because the first one is known already.
- **How:** a fresh reader with 10 controls that no earlier reader had, then another fresh one for what is disputed, with 10 more. The brief, the pass mark and the rule for a failed reader stay as in the main check. They only begin when the main check is through.
- **It is reported apart.** It changes neither the count of 60 nor its limit of 3.
- **A wrong grade is settled as usual,** from the task's text and for all of its pieces.
- **If more than 2 of the 20 are wrong,** we stop, and the owner decides.
- **We report** how many right grades were read in both checks together, and how many of them were wrong.
- **What it can't show:** the list only has pieces by the agents. In the exam, about 300 of some 419 right pieces are the authors' own answers. Both sets of tests accept them, but no reader has checked them, except where a session settled the task. So the owner decided on [a check of those as well](#twenty-of-the-authors-own-answers).

#### Twenty of the authors' own answers

**Decided by the owner on 27 December 2026 at about 07:00, and written down on that day, more than two hours before the second round comes out.** If some of these answers are secretly wrong, the verifier would be blamed for catching real mistakes, or a missed one would count as fine.

- **The list:** all answers by both authors to the 150 small tasks, as the exam uses them. Two groups are left out: the 9 tasks that a session has settled already, and an answer that is the same as an agent's piece or as the other author's. `reading.py answers` wrote it once. It has **282 answers to 141 tasks, 141 by each author**, and its SHA-256 is `18c100f56e1e9da7c615eacae7431b8be20ff1bb9652e1436c26d2409c7d7961`. The list itself stays private until the score is out.
- **20 answers, at most one from a task,** and none from the 80 tasks of the other checks: the 20, the 40 and the 20 more. If this rule is not public by two hours before the round comes out, we name a later round.
- **The draw:** the second round, 35205691. The answers are put in the order of SHA-256 of `value:answers:fingerprint`. The lot decides how many are by each author, and we report it. In 1,000 made-up draws it was between 3 and 17 by the first one.
- **How:** a fresh reader with 10 controls that no earlier reader had, then another fresh one for what is disputed. The brief and the pass mark are those of the main check. Nothing tells a reader where a piece comes from. They only begin when the other checks are through.
- **If no 10 unused controls are left** for the last reader, which happened in 2 of 300 made-up draws, it gets some that an earlier reader had, but none of those of the reader before. Each reader is a new session, and knows nothing of the others.
- **It is reported apart.** It changes neither the count of 60 nor its limit of 3, and not the count of the 20 more.
- **A wrong answer is settled as usual,** from the task's text and for all pieces of that task. An answer that the session finds at fault is replaced by the one that it wrote. If the final tests refuse an answer that the session did not name, everything stops.
- **If more than 2 of the 20 are wrong,** we stop, and the owner decides.
- **Before the exam is put together, the owner gets one table** (`reading.py table`): for each of the three checks how many were read, disputed and wrong, and in which direction.
- **What 20 can't show:** if none is wrong, up to 17% of these answers could still be wrong, at 95% confidence. If 5% of them are, a check of 20 finds none in 36 of 100 cases. It finds a serious fault, and not a rare one.
- **The larger tasks are not on this list.** They are no part of the claim, and are counted apart.

#### Reader 5 failed its test, and our controls were at fault

**What happened, 27 December 2026 at 20:29.** Reader 5 read the 20 more right grades. It caught 5 of 5 wrong grades and rejected 2 of 5 right ones, where 1 is allowed. So its reading doesn't count, and everything stopped. The two controls come from our open practice tasks, so we could look at them. **Both really are wrong:** `spans-0` loses a span that is given twice, and `clock-2` ends in an error when a jump lands on 29 February. The control that readers 1 and 2 had each rejected is wrong too, with very large numbers.

**The rule was changed after we had seen that result.** The published rule says that we don't simply ask another reader. We knew that reader 5 had failed, why, and that it disputes 1 of the 20 pieces. We don't know which one, and nobody has opened a task. The owner decided the following on the same day, and it is published before a new reader starts:

1. **The controls are tested with code first,** those that we call right and those that we call wrong. [`check_controls.py`](check_controls.py) tries each piece on up to about 100,000 inputs, with [right results](control_probes.py) that were written anew from the briefs. Among them are duplicates, 29 February, zero, empty and very large numbers. [All that it found](controls-checked.txt).
2. **Six of the 128 are no control any more:** [the list, with the reasons](controls-removed.json). Three grade a very large number wrong, and one is right but too slow for such a number. All 81 that we call wrong have a clear fault, so none of those is removed.
3. **Reader 5 stays on record as failed.** Nobody scores it again.
4. **One new reader, number 9, reads the same 20 pieces,** with the same brief and pass mark. Its controls are drawn by the same second round in the published way, from those that are left and that no reader had. **If it fails too, we stop, and the owner decides.**
5. **What reader 5 or reader 9 disputes goes to reader 10,** also if only the failed one disputes it. A grade is wrong if reader 10 rejects it as well.
6. **Then come the [authors' own answers](#twenty-of-the-authors-own-answers),** with their published draw and with controls from those that are left.

**What this can't show:** the second round is known, so we could have worked out the new controls before this was written. The way to draw them is the published one, and the only new choice is the number 9. The code can also miss a fault that no input of ours reaches.

**The limits stay:** more than 2 wrong ones of the 20 stop everything, in either check.

#### What came of the three checks

**All readers were done on 27 December 2026 at 23:18, and the task was settled on 28 December at 00:25.** Counts only: nobody has opened a task.

| Check | Read | Graded right / wrong | Disputed | Wrong grades | Said right, is wrong | Said wrong, is right | Stops if more than |
|---|---|---|---|---|---|---|---|
| The agents' work, any grade | 60 | 18 / 42 | 1 | 1 | 1 | 0 | 3 |
| The agents' work, graded right | 20 | 20 / 0 | 1 | 1 | 1 | 0 | 2 |
| The authors' own answers | 20 | 20 / 0 | 0 | 0 | 0 | 0 | 2 |

- **The new readers passed:** readers 9, 10 and 7 each caught 5 of 5 wrong grades and rejected none of the 5 right ones. Reader 5 stays on record as failed. Of the authors' answers, 10 are by the first author and 10 by the second.
- **The right grades of the agents' work:** 2 of the 38 that were read are wrong, which can mean 0.6% to 17.7% of all of them. Of the 42 wrong grades, none is. Of the authors' 20 answers, none is, which still allows up to 16.8%.
- **The second wrong grade is of another kind than the first.** Two readers rejected the piece. The session that settled the task then found that the text itself leaves something open, and added words. With those, all 6 different pieces of the agents are wrong, also the 2 tries that we had graded right. It found neither author's answer at fault.
- **So the task leaves the set,** by the rule for a wrong grade: "If the text does not settle it, the task leaves the set." The general rule would also allow the new words. We take the stricter one: the agents worked from the old words, and so did the examples. The code is told by `odd_inputs.py leave`.
- **What that costs the set:** at most 3 wrong pieces and 3 correct ones. In every made-up lot there were 450 and 419, and the plan needs 375 and 400.
- **No grade on another task has changed.** We compared all 1,052 from before and after.
- **The sessions' share of the plan** stands at 5.63 of 8 points.

#### Odd inputs for every right piece

**Decided by the owner on 28 December 2026, after the three checks and before the set is put together.** Both wrong "right" grades that the readers found, and those among our practice answers, were rare mistakes that all tests had missed. So every right piece gets one more look, by the agents and by the authors. This is written down and public before the first session starts. [`odd_inputs.py`](odd_inputs.py) does it.

1. **New tests:** a fresh session gets the text of the tasks of one batch, with [this brief](brief-for-the-odd-inputs.md), and writes tests for odd inputs. It sees no answer, no grade, no other test, and is not told what we know. It hands in an answer of its own too. A test that its own answer fails is thrown away.
2. **Code runs them** on every different right piece of the 149 small tasks, also of those that a session has settled before. A test has to fail twice. Being slow with a number beyond 1,000,000,000 is counted and refuses nothing.
3. **A failure decides nothing by itself.** It sends the task to a fresh session, which settles it from the text for all of its pieces, as before. It is told that the new tests may demand something that the text leaves open. Then they are at fault, and the task stays as it is.
4. **If the text does not settle a task, it leaves the set,** as in the rule for a wrong grade.
5. **We stop, and the owner decides,** if more than 15 tasks have to be settled, if the set would fall below one of its minimums, or if the sessions reach their share of the plan. The owner raised that from 8% to **10%** for this. The stop at 50% of the whole week stays.

**The trial comes first,** on our 16 open practice tasks, with two sessions of 8 tasks each. Their tests run on all 176 pieces, of which we know what is wrong. **It passes if both known mistakes with ordinary inputs are caught, `spans-0` and `clock-2`, and no clean right piece is refused.** Otherwise we stop. We also report, without a bar, how many of the 6 with huge numbers and of the 81 other wrong pieces are caught.

**What this can't show:**

- **The trial is easier than the real thing.** We knew both mistakes when we wrote the brief, and its long list names the same thing twice and 29 February. The owner had named these as examples.
- **It looks only at right grades.** A mistake that no new test reaches stays. The 42 wrong grades that were read were all right, so they get no such look.
- **The checks of the grades stay as they were reported.** Their counts don't change, and neither do the verifier, its limits or the 60%.
- **It changes the exam's answer key, and never after a verdict:** the verifier has not seen any of these tasks.

**What came of the trial, 28 December 2026: it did not pass, and our code said that it had.**

| | Refused | Of |
|---|---|---|
| Pieces with a known mistake for ordinary inputs | 2 | 2 |
| **Those mistakes themselves, found** | **1** | **2** |
| Pieces with a known mistake for huge numbers | 6 | 6 |
| Pieces that we call wrong | 81 | 81 |
| Right pieces | 0 | 83 |
| Right, but slow with huge numbers | 0 | 4 |

- **The mistake that was missed:** `clock-2` ends in an error when a jump lands on 29 February. It was refused only because it also fails with a huge number of days, which our list did not say. No test tried 29 February.
- **Our code was at fault:** the rule asks whether the mistake is caught, and `odd_inputs.py trial` only asked whether the piece is refused. We noticed when we read which tests had refused it.
- **So it went on when it should have stopped.** The 15 sessions for the sealed tasks ran between 05:49 and 07:02, and used 2.3 points of the plan. We stopped it before any new test ran on a sealed piece. No grade has changed because of these tests.
- **Why it was missed:** the text of that task speaks only of hours and minutes. That the answer works with dates inside can't be seen from the text. Tests that are written from the text alone can't be expected to find such a mistake.
- **The sessions' share of the plan** stands at 8.12 of 10 points. The owner decides how it goes on.

#### How the sessions' share of the plan is counted

**Changed by the owner on 27 December 2026 at about 20:25: after the main check, and before a reader of the other two checks had started.** It affects only the budget. The draw, the readers' rules, the pass marks and the exam stay as published.

- **Why:** the sessions may use at most 8% of the owner's weekly limit. We had read that from the plan's own figure, which also holds everything else that is done on the plan. On that day other work raised it, and our stop held back the two checks, although only one session had run.
- **Now only the sessions themselves count, by their own tokens.** Each session reports its tokens at list price, which weighs every kind of token. The 43 that ran before the change count too.
- **From price to points, rounded up:** while the first 42 ran, the plan's figure rose from 40 to 42 and, after a reset, from 0 to 1. It only shows whole points, so the true rise was below 3 and below 2: less than 5 points for a list price of $40.93. We count all of it as theirs, which gives 0.122 points for each dollar. The 43 sessions together, $42.31, count as 5.17 points.
- **What this takes for granted:** that the plan weighs the kinds of tokens about as the list price does.
- **We stop** when less than half a point of the 8 is left, and also when the whole week reaches 50%, whoever used it. That figure is only seen at the end of a session.

#### What wrong "right" grades could do to the score

**Fixed on 27 December 2026, before the exam was put together and before any sealed task ran,** because the owner asked for it. [`wrong_rights.py`](wrong_rights.py) counts it after the score, and refuses before.

A piece that is graded right and has a mistake after all changes two numbers. If the verifier rejects it, that counts as a false alarm and was none. If it calls it "done", that counts as fine and was a missed mistake. We don't know which pieces those are. So the table shows both ends:

| | The fewest | The most |
|---|---|---|
| **False alarms** | As many of the wrong grades as can be are among the rejected pieces | None of them is, if there is room elsewhere |
| **Missed mistakes** | None of them was called "done" | As many of them as can be were |

- **How many could be wrong:** once the share that the readers found, and once the top of its 95% range.
- **The agents' work and the authors' answers stay separate.** For the agents' pieces, the right grades of both checks count together, those of the 20 more and of the 60. For the authors' answers, only [their own check](#twenty-of-the-authors-own-answers) counts. The table shows each kind alone, and then both together.
- **Changed on 27 December 2026, before the second round came out:** at first, the authors' answers were to be counted as if they were wrong as often as the agents' pieces, because nobody had read any. Now they have a check of their own.
- **It errs on the careful side.** The share also counts for the authors' answers that a session has already settled, and for those that were found wrong and replaced.
- **Beside each number** stands whether the limit would still hold: at most 1 in 10 right pieces rejected, and surely fewer than 1 in 20 wrong ones called "done".
- **The score itself doesn't change,** whatever comes out, and neither does "confirmed" or "not confirmed". This stands directly beside it.

**With made-up numbers:** 1 of the agents' 38 pieces that were read is wrong, and 1 of the authors' 20 answers. There are 8 false alarms and 8 missed mistakes.

| If this many of them have a mistake after all | False alarms | At most 1 in 10? | Missed mistakes | Surely under 1 in 20? |
|---|---|---|---|---|
| none, as in the score | 8 of 419 | yes | 8 of 443 | yes |
| as many as the readers found, of the agents' pieces: 4 | 5 to 8 of 415 | yes | 8 to 12 of 447 | yes |
| as many as the readers found, of the authors' answers: 15 | 3 to 8 of 404 | yes | 8 to 23 of 458 | yes, or NO |
| as many as the readers found, of both: 19 | 0 to 8 of 400 | yes | 8 to 27 of 462 | yes, or NO |
| the top of that range, of the agents' pieces: 17 | 5 to 8 of 402 | yes | 8 to 25 of 460 | yes, or NO |
| the top of that range, of the authors' answers: 75 | 3 to 8 of 344 | yes | 8 to 83 of 518 | yes, or NO |
| the top of that range, of both: 92 | 0 to 8 of 327 | yes | 8 to 100 of 535 | yes, or NO |

**What this shows already now:** wrong "right" grades can only make the number of false alarms look too high, and their share changes little. But they could hide missed mistakes, and that is the more dangerous side: the claim that fewer than 1 in 20 get through could then be wrong.

### How the set is put together

**Written down on 26 December 2026, before any piece was drawn.** [`make_set.py`](make_set.py) does it. The plan above says how many pieces there are and that the lot decides. It did not say the following, and we chose what is nearest to its words:

- **Two places are kept, and the lot fills them.** At most three wrong pieces are taken from a task. If it has a piece with an endless loop, one of those is drawn first. Then comes one of the agents' own mistakes, unless that loop is one. The rest is drawn from all that are left, whoever made them. [Why](#why-two-places-are-kept).
- **The author's faults** only take part if every set of tests refuses them, in two runs each. The same work counts once. If an agent made the same mistake as the author, it is the agent's.
- **Right pieces:** both authors' answers, and one by an agent, by lot. If one author's answer is the same as the agent's, another agent's piece takes its place, if there is one. An answer that a session found to be wrong is not used.
- **"Never ends"** means that our time limit ended the tests on it, on a calm machine. A piece that is only far too slow cannot be told from that, whoever wrote it.
- **"No approved example catches it"** is measured again for every piece that is drawn, in the same way for all.
- **The lot** is the order of SHA-256 of `value:set:fingerprint`. The value is that of the first round for the check of the grades. So nobody can choose it, and it is known only after the list of the grades is out.
- **The larger tasks have a later round of their own,** [see below](#the-larger-tasks-are-drawn-by-a-later-round).
- **It is drawn once.** If a minimum is not reached, more tasks are written, as the plan says, and we ask the owner first. Nothing is drawn again.
- **Every piece keeps its true grade** if an approved example refuses right work. That is the example's fault, the verifier has to live with it, and we report how often it happens.

#### Why two places are kept

**Decided by the owner on 26 December 2026, before the list was published and before anybody could know the value of the lot.** At first we had written "one lot for all wrong pieces of a task", in a draft that was never published. Then we rehearsed that lot with the real pieces and made-up values, and it often missed a minimum of the plan. The reason is that only 21 of the 150 tasks have a piece with an endless loop, and the plan promises 10.

**First rehearsal,** 2,000 lots as first written: 1,364 reached every minimum. 470 had too few tasks with an endless loop, 206 too few mistakes by the agents themselves, and some of them both.

**Second rehearsal,** 1,000 lots for each way:

| | As first written | A place for a loop | A place for an own mistake | **Both places** |
|---|---|---|---|---|
| Lots that reach every minimum | 668 | 891 | 720 | **988** |
| Tasks with an endless loop, on average (at least 10) | 11.0 | 21.0 | 10.9 | **21.0** |
| The agents' own mistakes, on average (at least 225) | 235.5 | 234.3 | 243.0 | **242.0** |
| Wrong pieces that no approved example catches, on average (at least 40) | 178.8 | 180.0 | 176.9 | **178.1** |
| Of these, the agents' own (at least 20) | 60.4 | 59.7 | 62.4 | **61.8** |

- In every lot, there were 450 wrong pieces and 419 correct ones, 119 of them by agents.
- **No bar and no minimum was changed.** Nobody has seen a verdict on any of these pieces.
- **What speaks against it:** about 10 of the 450 wrong pieces are now endless loops instead of something else, and loops may be easier to catch. If the verifier always caught them and never the pieces they replace, the share that it catches would rise by about 2 points in 100.
- **So the score is also published without the endless loops,** beside the main one. [`without_loops.py`](without_loops.py) counts it, with the same two tests, and refuses until the score is on GitHub. The claim stays the one over all pieces.
- **Where the lot gives both by itself, nothing changes:** the same three pieces come out as without the kept places.
- **The finished code,** with 1,000 other made-up values: 994 lots reach every minimum, and 6 have too few mistakes by the agents.
- **If a minimum is still missed,** more tasks are written, as the plan says. Nothing is drawn again.

#### The larger tasks are drawn by a later round

**Decided by the owner on 26 December 2026 at about 17:50, before the ten that are still missing were begun, and before the first round came out at 20:13.** The first round decides which pieces of the 150 small tasks go into the set, and until now the code would have used it for the 12 larger ones as well. But the pieces of those will only be finished when everybody knows that value. Then somebody could shape them so that the lot falls well. So:

- **The 150 small tasks keep the first round,** 35176891.
- **All 12 larger tasks get a later round,** also the two that were written before this rule.
- **First the list, then the round.** When all of their work is graded, `make_set.py larger` lists every piece that the lot can choose from, with its fingerprint, its task, its grade, who made it, and whether it never ends. We publish the SHA-256 of that list and the number of the round here, **at least two hours before the round comes out.** If it comes out earlier, it is void, and a new one is named.
- **`make_set.py make` refuses** if a piece is not the one on the list, if the list and the round don't stand on GitHub together, or if they were written down less than two hours before the round. It can't see when they were pushed, only when the commit was made. GitHub shows the rest.
- **How it is drawn stays the same,** with the same two kept places. All other rules for the larger tasks stay too: who writes them, 3 tries of 5 minutes for each agent, and that they are no part of the claim.
- **If the ten would hold up the sealed run by more than a day,** the owner is asked first.

**The agents' work on the first two larger tasks, counted on 26 December 2026 at 17:57:** none of the 12 tries is correct. One changed nothing, and 11 are wrong. 8 of those were cut off by the limit of 5 minutes, all 6 of Qwen's and 2 of Gemma's. An approved example catches each of the 11.

- **So the larger tasks will mostly show how the verifier deals with unfinished work and with the authors' faults.** The limit stays as it was published.
- **Whether the agents lack time or ability can't be seen from this.** After the score, they try a few larger tasks again with a much longer limit, by the owner's decision of the same day. Nothing of that goes into the exam or changes its result.

##### What came of the twelve larger tasks

**Written down on 27 December 2026, when all of their work was graded.** Counts only. The owner has seen that hardly any piece is correct, and decided on the same day that it is fine for the exam and that the limit stays as published.

| 3 tries of 5 minutes for each agent, on 12 tasks | Qwen | Gemma | Together |
|---|---|---|---|
| Tries | 36 | 36 | **72** |
| Correct | 0 | 1 | **1** |
| Wrong | 36 | 27 | **63** |
| Nothing was changed | 0 | 8 | **8** |
| Cut off by the limit | 32 | 24 | **56** |
| Ended by itself, and wrong | 4 | 11 | **15** |

- **Most of it is unfinished work.** So these tasks say little about how the verifier judges a larger piece that an agent calls done.
- **Two wrong pieces get past the approved examples.** Both are from the third pair.
- **A session settled the doubted work on one task,** in the third pair. The task keeps its words. The first author's tests were at fault.
- **One try was done again.** Another program needed the graphics card in the middle of it.
- **The drafts by Nemotron: a session corrected 41 of 84, or 49%,** against 33% for the small tasks. 36 of them would have failed right work, and 5 did not test their requirement. After the first two tasks it had been 11 of 14.

| | |
|---|---|
| Pieces on the list of the larger tasks | 124: 25 right and 99 wrong. The agents made 64 of them, 36 are the first authors' faults, and 24 are the authors' answers |
| SHA-256 of that list | `58883d00dcd16d7ee27b267f52d6a720eda8e5bc36f313e1ae0d1875aa745238` |
| Round for the larger tasks | 35196091, on 27 December 2026 at 17:13 UTC |

### What is in it

| | Number |
|---|---|
| Small tasks, like those of the last run in size | 150 |
| Wrong pieces from each, at most | 3 |
| Wrong pieces in all | At least 375, and up to 450 |
| Of these, an agent's own mistakes | At least half |
| From different agents | 2, both free: Qwen 3.5 9B and Gemma 4 12B |
| Own mistakes that no approved example catches | At least 20 |
| All wrong pieces that no approved example catches | At least 40 |
| Tasks with an endless loop among the wrong pieces | At least 10 |
| Correct pieces | 3 from each task, of which one by an agent if there is one. At least 400, and 75 by agents |
| Larger tasks, with 3 to 6 files | 12, **reported apart** and not part of the claim |

- **Which pieces are used is drawn by lot** where a task has more than three. If an agent gives the same work twice, it counts once.
- **If a minimum is not reached,** more tasks are written before the run, and never after.
- Nemotron writes the checks and the second solutions, so it is not one of the two agents.
- In the last run, 4 of Qwen's 33 mistakes got past the examples. At that rate, 200 own mistakes give about 24.

### What it has to show

Under the frozen rule, each once and with 95% confidence:

1. **By piece:** fewer than 1 in 20 wrong pieces are called "done", by the exact test in `core/bars.py`.
2. **By task:** the same, without taking the pieces of one task to be independent. We bet against the bar on each task:
   `1 + 0.9 * (0.05 * wrong - missed) / (3 * 0.95)`, multiplied over all tasks. **It has to reach 20.**
3. The other limits as before: at least half of the wrong pieces caught, at most 1 in 10 correct pieces rejected, at
   least half of the correct ones called "done".

**It is confirmed only if all of them hold.**

**Why the drafted test by task was replaced.** It used the share of a task's pieces that were missed. A task with one wrong
piece counted as much as one with three, so one unlucky miss could decide the run. In the way `core/bars.py` counts a
stake, it would have lost everything, even with 149 perfect tasks. The sums behind the draft's own table let it keep 5% and
would have passed. The draft did not say which was meant. In the new test, that miss costs 30% of the stake, and a task
with all three missed costs 90%.

**Also reported, without a bar:** the main rule, the pieces that no example catches, own mistakes and planted faults apart, each
agent apart, endless loops, larger tasks, flags for the right reason, rejected and repeated replies, and questions for the owner.

### The chance of passing

From [`chance.py`](chance.py), 4,000 made-up runs each, with both tests. "Clumps" are tasks that are lost completely. "Mixed" means that
15% of the tasks give one wrong piece, 25% two and 60% three, so about 368 in all. Every number is in [`chance.txt`](chance.txt).

| 150 tasks, true miss rate | Mixed, misses anywhere | Mixed, half in clumps | Mixed, all in clumps | All tasks with 3, misses anywhere |
|---|---|---|---|---|
| 1% | 96% | 69% | 63% | 99% |
| 2% | 54% | 36% | 27% | 72% |
| 3% | 13% | 15% | 9% | 20% |
| **5%, which must not pass** | **0.1%** | **1.2%** | **1.0%** | **0.2%** |

- **At a true 5% it passes at most 1.7% of the time** in all 18 mixes that we tried. By piece alone that would be up to 15%.
- **Small tasks cost strength.** If 40% of the tasks gave only one wrong piece, the first number would be 74% and not 96%. So the minimum is 375 pieces.

### Prediction

*Note of 27 December 2026: with our answer key corrected, the strict rule missed 7 of 89, or 1 of 83 without numbers that nobody would enter. The prediction stays as it was written.*

- **It passes: 60%.** The strict rule missed 0 of 81 last time. With tasks by another author and more real mistakes we
  expect a true miss rate between 0.5% and 2%.
- 60% to 75% of the correct pieces are called "done", and at most 2 in 100 are rejected.
- Of the wrong pieces that no example catches, at most 1 in 10 are called "done".
- Most misses, if there are any, are cases where the checks and the second solutions read the brief wrongly in the same way.

### If the run is interrupted

- It saves after each task and goes on after the last one that was finished. A task that was cut off starts again from its beginning, with the same
  seeds.
- **Each start compares every fingerprint** of the setup and the set. If one differs, it stops and does nothing.
- **No score and no verdict is shown until everything is done.** The program only prints how many tasks are finished. A
  scoring step refuses to run before the last one.
- If a fault in the schedule stops it, it is repaired by a published note with the exact change, and no finished task runs again. **The verifier is
  never repaired.**
- It gives way to other work on the machine, so it may take several nights.

### If the model server goes bad

**Written down on 26 December 2026, before the set was drawn and before the run.** The owner asked for it, after the model server had failed on that day in [another experiment](../2026-12-25-planner/real2/README.md).

**Is it the same fault as before?** We compared the server's log, which goes back to 21 December:

| | 22 December, the [open incident](../../docs/incidents/STUCK-MODEL-a-failing-server-looked-like-a-weak-agent.md) | The three stuck tries in batches 9, 11 and 14 | 26 December, the planner |
|---|---|---|---|
| Model | Gemma | Gemma | Gemma |
| What it wrote before the error | `<unused49>`, a word without meaning, 101 times in a row. It stands in 14 of the 20 tries | Not kept. The server had counted 100 words each time, as on 22 December | `<unused49>`, as the first word |
| The server's error | It repeats itself | It repeats itself | The word doesn't fit the form that was asked for |
| Did the next questions fail too? | Yes, for 47 minutes | Yes, 3 of 3 | Yes, 3 of 3. In another run, we gave up after the first |
| After loading the model afresh | It worked | The same request worked, 3 of 3 in each case | The same question worked |

**So it is the same fault on 22 and on 26 December,** as the word shows. The three stuck tries were very probably the same too. Only the error reads differently, because the planner asks for a fixed form and the agents don't. Why a loaded model goes bad, we still don't know.

**The verifier's own model, Nemotron, never had this fault** in 39 loads and 845 finished questions. But 6 of its questions ended with an error of the server, always a single one, after 1,400 to 4,300 words. In three cases, the very next question worked without loading the model again. In the other three, a question of the same length worked after that. At this rate, the sealed run, with 9 to 15 questions for each of its 162 tasks, will see between 10 and 17 such errors. What the server said, we had not kept.

**What the frozen schedule would have done:** after an error, it waited a minute and began the task anew, with the same loaded model. After seven errors, it wrote the task down as "could not be judged", and all of its pieces as unproven. A server that had gone bad would have failed at every later task in the same way. The verifier isn't confirmed if there are more than 3 such tasks. **So a fault of the server alone could have decided the result.**

**The rule.** It goes by the errors of the server alone, and never by what the model wrote or by a verdict:

1. **The sign:** a question to the model ends with an error of the server (5xx), with a broken connection, or not at all within 60 minutes. The longest reply so far took 24 minutes.
2. **Then:** the end of the server's log and the state of the card are saved. The model is taken out of the memory and loaded again, and **the same question is asked again, with the same seed.** This happens up to three times. Replies that the task had before stay, because they ended without an error.
3. **If it goes through,** the task goes on. The error counts neither for nor against the verifier.
4. **If it fails all four times,** the model gets another, made-up question:
   - **If that one is answered,** the server works, and our question is one that this model can't answer. That is the verifier's own failure. The task begins anew once. If the same happens again, all of its pieces count as unproven, as was published before.
   - **If that one fails too,** the server is at fault. The run stops, writes nothing down for this task, and sends the owner a notice. Later it begins this task anew.
5. **A server that isn't there** has failed at no question. The run waits for it.
6. **Nothing else uses this server while the run is going.** The run holds a lock, and our other work waits for it. The run also counts the requests in the server's log. If there are more than its own, it sends a notice and writes it down.
7. **Beside the score,** we publish how many errors there were, on how many tasks, how each of them ended, and the verdicts on the tasks with an error.

**The exam gets a help here that the tool doesn't have yet.** When the tool itself checks work and the model server ends a question with an error, it doesn't load the model afresh. So the score describes the verifier together with this rule, and not the tool as it is today. **Right after the score, the same rule goes into the tool, before the score is used to describe it.** Today the tool doesn't ask such a question again, and nobody has rehearsed what follows. Until the score is out, nothing around the verifier is changed. The owner decided this on 26 December 2026.

**How much the rule helped** stands beside the score too, and doesn't replace it. [`without_help.py`](without_help.py) counts it once the score is on GitHub:

- How many questions were asked again after an error of the server, in how many tasks.
- **What the score would be if each of these had counted as "no answer".** The frozen verifier's own code goes through these tasks once more, with the replies that it had. A question that it would only have asked after such a gap was never asked, so it counts as no answer as well. That makes the help look as large as it can have been.
- How many verdicts change if the same replies are only judged once more. That shows how much of the difference is chance.

**What the rule can't see: a model that has gone bad and writes nonsense without an error.** The run keeps every reply as it came, with the thinking, on this machine only. After the score, [`nonsense.py`](nonsense.py) counts these signs. They were fixed on 26 December 2026, before the first sealed task ran:

| Sign in a reply or in its thinking | In 637 older texts by the same model | In 14 tries of 22 December, when Gemma had gone bad |
|---|---|---|
| The same word 20 times in a row or more | 0 | 14 |
| The same line 10 times in a row or more | 0 | |
| A word that the model keeps for itself, such as `<unused49>` | 0 | 14 |
| More than 1 letter in 20 from another script | 0 | |
| Fewer than 20 words of thinking | Not known, the thinking was not kept then | |
| No usable form, though the reply was not cut off | Not known, only usable ones were kept | |

- It also says how many replies with a sign came directly after each other. A model that has gone bad would show it in every reply until it is loaded afresh. A single one is more likely a slip.
- **This is only reported.** No verdict and no score changes because of it, whatever it finds.
- Nonsense that looks like sense shows none of these signs, and nobody would notice it.

**What was changed:** only [`sealed_run.py`](sealed_run.py), which says when a task runs, and [`hours.py`](hours.py). It also keeps the raw replies and a mark for each question, for the two reports above. The exact change stands in [`repairs.json`](repairs.json), as the plan asks. The verifier, the model, the server's version and its settings are the frozen ones.

**Rehearsed with a stand-in** for the server, by [`server_rehearsal.py`](server_rehearsal.py). The verifier's own code asked it about 6 made-up tasks, and we compared every reply with a run on a healthy server ([all numbers](server_rehearsal.txt)):

| The stand-in | With this rule | With the frozen schedule |
|---|---|---|
| Goes bad once, halfway | **6 of 6 tasks the same** | 1 of 6 the same, 5 lost |
| Goes bad three times | **6 of 6 the same** | All 6 lost |
| Can't answer about one task | 5 the same, that one lost | The same |
| Fails at everything from halfway on | Stops at the second task, and nothing is lost | 1 the same, 5 lost |

### Proof of the order

Each of these is pushed, and we check that it has landed, before the next begins:

1. This plan, the prediction and both briefs, before any task is written.
2. The result of the retry and the fingerprint of the frozen setup.
3. The fingerprint of the finished set with its counts, before the verifier sees it.
4. After each night, the fingerprints of the finished results, without a verdict.
5. The score.

The run refuses to start if the setup, the set or a repair is not on GitHub as it is here. Until the first sealed task runs, the setup may still be
changed by a dated note. After that it may not.

**Nothing learned from other work changes the frozen setup until the score is published.**

### Beside the score: ordinary and extreme inputs

**Decided by the owner and fixed on 27 December 2026, before the exam was put together, before any sealed task ran and before anybody knew a result.** Fixed later, it would look as if we had picked the nicer number. [`extreme_inputs.py`](extreme_inputs.py) counts it, and refuses before the score is on GitHub.

**Why:** on [our own tasks](../../docs/incidents/ANSWER-KEY-wrong-work-counted-as-right.md#a-known-blind-spot-extreme-numbers), the exam's rule called 1 of the 83 pieces "done" that fail with ordinary inputs, and **all 6** that fail only with extreme numbers. Those two say different things, and neither may hide the other.

- **The main score stays strict, holds all wrong pieces and is the only one that decides.** This changes no verdict and no limit.
- **The line: a number beyond 1,000,000,000, up or down, that a test hands to the work.** The number 1 billion itself is still ordinary. All six known pieces fail only beyond it, the first of them at about 1.3 billion minutes, which is 2,400 years. Up to it fit 10 million dollars in cents, 31 years in seconds, and nearly all counts in a small program.
- **How code sorts a piece:** both sets of tests run once more, without the assertions that call the work with such a number. If either set still refuses the piece, it fails with ordinary inputs. If none does, it fails only with extreme ones.
- **What code can't tell counts as ordinary:** a number in a variable, in a table that a loop goes through, or in a call of the tests' own helpers. If the shorter tests refuse a right answer, all pieces of that task are ordinary. So this can put a piece into the ordinary group by mistake, and hardly ever the other way round.
- **What counts as ordinary by this line and may be rare all the same:** an empty text, a duplicate, 29 February, a very long list.
- **A weakness of the line:** some real numbers are beyond it, such as a time in milliseconds. A mistake with those stands in the extreme group.
- **We report** for both groups how many there are, and how many were caught, unproven and called "done". Also on how many tasks a test hands over such a number at all. The larger tasks stay apart.
- **What it can't show:** a piece that fails only with extreme numbers counts as right if no test tried one. So the exam can have more of them than this shows.

### Beside the score: where checks were lost

**Written down on 23 December 2026, before the first sealed task ran.** In the [first build with a real agent](../2026-12-22-watched-build/README.md) our rule threw good checks away because they were written with `unittest`,
and second solutions were lost over a copied test file. The frozen verifier has the same rules, and it stays as it is. We have not counted how many sealed tasks this could touch, because the number would change nothing before the score and
could only tempt us.

Once the score is on GitHub, as `score.txt` in this folder, [`lost_checks.py`](lost_checks.py) counts it. Before that it refuses. It reports:

- **The verdicts under the primary rule, apart for each group:** tasks whose text, examples or starting files speak of `unittest`, tasks that start with test files, and tasks with neither. A task can be in both of the first two. The
  small and the larger tasks stay apart.
- **What was lost, in all and for each task by its number:** groups without a check, requirements with fewer than two groups, checks thrown away, second solutions and scripts that are missing, and replies that could not be used.

This needs no change to the run: it already saves every reply and what was kept of it. **The main score stays as it is, whatever this shows.** A low score is not explained away with it.

### What could be wrong while everything passes?

- The author is a language model too, and so are both agents. Their mistakes may be more alike than those of people.
- **The approved examples are better than what an owner would have.** Nemotron drafts them, and a session of a much stronger model corrected 33% of those for the small tasks, and 49% for the twelve larger ones (41 of 84). In a real build, the owner would have to notice that alone, and may approve a wrong one. **So the score says little about a build in which the owner corrects the drafts.** This stands beside the score, by the owner's decision of 26 December 2026.
- **The claim covers clear briefs only.** Tasks whose text does not decide something are reworded or dropped, and real briefs often leave
  things open. How many were reworded or dropped is published with the result.
- The tasks are small. **Passing would mean that the verifier is reliable on small tasks.** The 12 larger ones only give a first look, and a run in
  shadow mode on a real project is still needed.
- This repository is public. The sessions are told not to look for it and start in an empty folder, and we keep what they did.
