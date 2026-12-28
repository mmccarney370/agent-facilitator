# Does a second solution find the odd cases that no check tried?

**Correction, 27 December 2026: whether the bar is met is in doubt.** Our answer key called eight pieces right that are wrong for at least one input that their task allows. Six of them only go wrong with numbers that nobody would enter. All eight are Qwen's or our own work.

| Wrong work called "done", at most 1 in 20 | "Two agree", the main rule here | "Strict", the rule in the exam |
|---|---|---|
| As published | 1 of 81 | 0 of 81 |
| `spans-0` and `clock-2` corrected | 2 of 83 (2.4%) | 1 of 83 (1.2%) |
| Also `grades-1`, `grades-2` and `grades-3` | 5 of 86 (5.8%) | 4 of 86 (4.7%) |
| **Also `shipping-control0`, `clock-control1` and `progress-control0`** | **8 of 89 (9.0%)** | **7 of 89 (7.9%)** |

The verifier caught 65 of the 89. It passes 69 of the 87 that are left as right, and 61 by the strict rule. It rejects none.

**A known blind spot:** both rules called all 6 pieces "done" that fail only with extreme numbers, beyond 1 billion. Of the 83 that fail with ordinary inputs, "two agree" called 2 "done", and "strict" 1.

[What happened](../../docs/incidents/ANSWER-KEY-wrong-work-counted-as-right.md),
and [the check with code](../2026-12-22-sealed-set/controls-checked.txt). Everything below stays as it was published.

**Result as published on 22 December 2026: the bar is met on our own small tasks, not yet confirmed.** With second solutions, 1 of 81 wrong pieces was called "done". The checks
alone called 6 "done". 76 of 95 correct pieces pass, and none is rejected. Counted against the one task where the method
had nothing to say, 68 pass, which is still over half. **This is not yet proof of 1 in 20:** 1 in 81 also happens often
enough at a true rate of 5.7%. The [sealed set](#what-comes-next) has to show that. [All results](#result).

*What follows, up to the smoke test, was written before the score.*

**This prediction and rule were committed before any code for the method was written, and before any model saw a task for
it.**

In the [approved examples](../2026-12-21-examples/README.md) test, the verifier called 4 of 39 wrong pieces
"done", against a limit of 1 in 20. All four passed every check, because no check tried the inputs that break them.
The Roman numeral answer, for one, was wrong only for numbers that use "CD", such as 400. Better-written checks
will not find such inputs. Something has to go looking for them.

> **Read the [amendment](#amendment-21-december-2026-before-any-code-or-run) and the [second
> amendment](#second-amendment-21-december-2026-before-any-task-or-run) first.** They replace the voting rule, the rule
> for a step forward, the number of tasks, the predictions, and what happens when the work hangs. The first version is kept below as it was.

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

## Amendment, 21 December 2026, before any code or run

A review of the plan found that it contradicted itself. It predicted that 1 in 5 to 1 in 2 second solutions are
wrong, and it let any one of three make work "unproven". If their mistakes are independent, that hits 49% to 88% of
the correct work. We had predicted 10% to 33%, and called more than a third a failure. The voting rule could have
sunk the idea on its own. What follows replaces the parts it names.

**1. The main rule: two must agree.** Every trial runs on the work and on all of the second solutions. The work is
flagged only if, on some seed, at least two second solutions give the same result and the work gives another. With
independent mistakes, at least two of three are wrong 10% to 50% of the time. That is a ceiling on the cost, because
two wrong solutions must also be wrong in the same way.

**2. "Any one differs" is reported as a second row. It cannot win.**

**3. No second opinion.** A second solution that fails an approved example is not used. If fewer than two are left,
or no seed gives a result on which two agree, the work gets "no second opinion". The verdict of the checks then
stands, but this is never counted as agreement. We report how often it happens, and any miss among those pieces.

**4. Our own random numbers.** `rng` often returns the ends of the range it is asked for. It also often returns a
number written in the brief or in a second solution, or that number plus or minus one. It never uses numbers from the
work. Every version gets the same ones. We report how many branches of the work the trials reached. This counts both
ways out of each `if`, `while` and `for`, but not conditions inside an expression.

**5. What counts as a result.**

- The trial imports the code as the checks do, so it is `trial(rng)`.
- An exception from the code under test is a result, named by its nearest built-in type, so that a subclass of
  `ValueError` agrees with `ValueError`. A trial that breaks on its own says nothing.
- A run that times out says nothing.
- Everything runs twice, with different hash seeds. A result that changes between the two says nothing.
- The case shown to the owner is the one with the shortest list of calls, and not the shortest output.

**6. Where the brief is silent.** A difference on a point that the brief leaves open is not a fault in anything. Here
we can tell the two apart: **if our own four right answers do not all agree on a flagged case, the brief is silent on
it.** Each flagged piece goes in one of these groups, by its flagged cases:

| Work | Our right answers on the case | Counted as |
|---|---|---|
| Wrong | agree with each other, and the work differs from them | A real fault found |
| Wrong | agree with each other and with the work | Flagged for a wrong reason |
| Correct | agree with each other | The second solutions share a mistake |
| Either | do not agree | The brief is silent |

A piece with cases in more than one group goes in the highest that applies. All correct work that becomes "unproven"
counts against the bar, whatever the group. On a real project, a case that the owner settles becomes an approved
example.

**7. Sixteen new tasks instead of eight.** That gives 48 planted faults, plus whatever Qwen gets wrong. With about 40
wrong pieces, a single miss could decide the bar.

**8. When the result is inconclusive.** The rule for a step forward needs at least 2 fewer misses. **If the checks
alone miss fewer than 2 wrong pieces on the new tasks, the step forward is "inconclusive"**, neither passed nor
failed. The bar is still scored.

### Predictions, replacing the first set

A second solution counts as wrong if, on any seed where our four right answers agree, it gives something else.

1. **Smoke test:** at least 3 of the 4 known misses are flagged.
2. **Of the second solutions left after the approved examples, 1 in 5 to 1 in 2 are wrong.** Counted before that
   filter, more are. We report both.
3. **Two that agree cost less:** between 1 in 20 and 1 in 5 correct pieces go from "done" to "unproven". Under "any
   one differs" it is between 1 in 3 and 4 in 5.
4. **Of the wrong pieces that the checks call "done", at least half are flagged** for a real fault. In most of the
   others, the trials never reached the fault. Two solutions sharing it is the rarer reason.
5. **No second opinion** for at most 2 of the 16 tasks.
6. **The trials reach at least 9 in 10 of the branches** in the middle piece of work.
7. **At least 1 in 4 flagged correct pieces are flagged only where the brief is silent.**
8. **Wrong work called "done" at least halves.** Reaching 1 in 20 is close to even.

**The method fails if** it flags fewer than half of the wrong pieces that the checks call "done", or makes more than
a third of the correct work "unproven". Both are judged by the main rule. The first cannot be judged if the checks
miss fewer than 2.

## Second amendment, 21 December 2026, before any task or run

The comparison was built, but no task for it exists yet and no model has used it. A review ran it on work that hangs
on the input 0 and is right otherwise. **It answered "agrees", after comparing 24 of 100 cases.** A case that timed out
counted for nothing, and five of them ended the trial. Crashes and changing results were dropped in the same way.
This replaces "a run that times out says nothing" and "a result that changes between the two says nothing".

1. **The work must give the result that two second solutions share.** All of these are now differences:
   - it ran out of time, stopped early or ran out of memory (1 GB);
   - it raised an error at the call itself, for example because it takes other arguments;
   - it gave different results in the two runs. These are reported separately.
2. **Slow is not stuck.** A case that ran out of time (2 seconds) is run again alone with 10 seconds, twice. Only if
   that also runs out does it count. This stops after 3 stuck cases or 10 tries. If any are left and
   nothing else differs, the answer is "no second opinion" and never "agrees".
3. **A hang does not end the trial.** After 3 cases ran out of time, each later one gets 20 times the slowest that
   finished, and at least a tenth of a second. A trial has 45 seconds in each run. Cases that were not run are counted
   and reported.
4. **"Agrees" needs at least half of all cases compared.** Below that the answer is "no second opinion", with the
   reason. A difference needs only one case, because one is enough to ask the owner about.
5. **At least three planted faults hang**, each on one class of input, since agents make that mistake too.

6. **Reported, without changing the rules.** For each wrong piece: the share of cases that show its fault, and whether
   the trials never reached it or reached it and no two second solutions agreed there. Faults shown by under 1 in 4
   cases are also listed apart. A [study of 73,785 faulty programs](https://arxiv.org/abs/2609.09315) written by models
   found that knowing the right answer was the harder part, and warns against taking coverage or mutation scores as
   proof. So the count of branches reached is a description here, and never a reason to trust a result. Qwen's own
   mistakes are reported apart from the planted ones, because planted faults may not resemble real ones.

For second solutions themselves, nothing changes: one that hangs, breaks or changes its answer gives no result there.

The tasks are in [sixteen_tasks.py](sixteen_tasks.py). While writing them, a new test for task names showed that four
of them repeated ideas from our earlier task sets. Those four were replaced before the method or any model saw them.

## Third amendment, 21 December 2026, before any run

Still no model has seen a task or the method. This changes how "no second opinion" is treated.

1. **Work that may be stuck is never "done".** If any case ran out of time and was not settled, the work becomes
   "unproven". This is part of the main rule.
2. **For the other causes of "no second opinion", the main rule stays as committed:** the verdict of the checks
   stands. A new row turns every "no second opinion" into "unproven" and shows what that costs in correct work.
   **Real projects use this stricter rule**, unless the cost turns out to be too high.
3. **A gap in our own answer key is reported apart.** The table above assumes that work we call correct is correct. But
   our hidden tests may miss a fault in a run by Qwen. If all four right answers agree on a flagged case and "correct"
   work gives something else, it is listed to be read by hand. The scores keep the label from the hidden tests, and
   any label that proves wrong is reported beside them.

4. **Branches are counted in a separate run** of the first 100 cases of each trial. Following every line makes code many
   times slower. In a trial run with stand-in solutions, that made correct but slow work run out of time.

## Fourth amendment, 21 December 2026, during the smoke test and before the scored run

The smoke test had begun when this was written. Both trials written so far had been unusable, and we did not know why.

1. **The smoke test may change the script and nothing else.** It may fix faults in how the script asks, reads, runs or
   counts. It may not change the prompts, the voting rule or the thresholds. Every fix made between the smoke test and
   the scored run is listed here.
2. If it flags fewer than 3 of the 4 known misses and the script is sound, the scored test runs anyway, and we report
   both.
3. We also report how many of the 49 correct pieces the smoke test holds back.
4. **What comes next is decided now.** If second solutions meet the bar on the 16 new tasks, the setup is frozen and we
   prepare the sealed set at the size that the 95% rule needs. If they miss it, we first publish what the misses have in
   common, before we try anything else.
5. **A new row, which cannot win:** a requirement needs usable checks from at least two of the three sets, or it is
   "unproven". Under the committed rule, the approved example alone is enough when every check by the model crashed or
   is missing. Real projects use the stricter rule. The row shows what it costs in correct work. Worked out after this was
   first written: on the 88 pieces of the
   examples experiment it changes nothing: all 49 correct ones still pass and the same 4 are missed.

6. **A task where the method produced nothing counts against it.** This was added later on the same day, after five of the
   smoke test's 24 rounds and before any score. If a task is left with fewer than two usable solutions, or with no usable
   script of trials, it stays in every count:
   - its wrong pieces keep the verdict of the checks, so what they missed stays missed;
   - its correct pieces count as held back, although under the main rule they would pass.

   The bar has to be met under the main rule and also when counted this way. We name each such task. This can only make
   the result worse.
7. **The rejection rate and the reason for each rejected reply** are published with the score.

### Fixes made between the smoke test and the scored run

1. **A lone closing bracket after the code no longer spoils a reply.** Both trials that the smoke test had written were
   rejected, and the script did not keep why. Asked again, the same question gave a good script with one `}` after its
   last line, so Python could not read it. The script now drops lines at the very end that hold only closing brackets,
   quotes or a code fence, and only if the code cannot be read otherwise. The same goes for solutions.
2. **Rejected replies are kept,** so that we can say why. The scored run also counts how many replies were repaired and how
   many rejected.

No published result can change through this. Only second solutions and their trials are read this way, and none had been
scored. The models that write checks have their own reader, which is as it was.

The smoke test started again from the beginning after these. The prompts, the voting rule and the thresholds are as they
were.

3. **A code fence on the first line is dropped too,** under the same condition. The reader only dropped the closing one, and
   so rejected a `jobs` solution that was good code inside a normal fence. Found when the smoke test was over. It would
   not have changed its result: the task would have had one usable solution, and it takes two.
4. **The score counts as the fourth amendment says:** a row for tasks where nothing was usable, the bar under both ways of
   counting, and the reason for each rejected reply.

### A fix during the scored run, before any score

5. **Work that Python cannot read no longer stops the comparison.** `pages-3`, a run by Qwen that ran out of time, ends in
   the middle of an `else`. The count of branches could not read it, and the script stopped after 2 of the 16 tasks.
   That count is only a description and plays no part in a verdict. All checks, second solutions and trials were already
   written and stay as they are. The two finished tasks were kept. Nothing had been scored.

### The work and the examples of the scored run

- **The work:** 176 pieces, 112 written by us and 64 by Qwen3.5 9B. 95 are correct and 81 wrong. An earlier version of this
  line said 128 and 47, because it left out 48 right answers of ours.
- **The drafts:** we corrected 15 of the 64, by the rule of the approved examples experiment: only a draft that rejects
  correct work, does not test its requirement, or is missing. All 64 were there.
  - The 12 for `runs`, `coins` and `search` were right but lacked the import.
  - `pages` R1 and R2 put one None for each page left out, instead of one for the gap.
  - `maze` R2 had a wall that was not in the way, so walking through it changed nothing.
- **Some drafts test only half of their requirement,** such as `spans` R4, `playlist` R1 and `editor` R1. We left them,
  because the rule does not allow more. We wrote the faults ourselves and know them, so we must not aim an example at one.

Written before any check or second solution existed.

### What the smoke test showed

It ran to the end on the eight tasks and 88 pieces of the approved examples experiment, whose results we knew. **It is not
the score, and proves nothing about new tasks.** The full output is in [`smoke-results.txt`](smoke-results.txt). It was
stopped once because the machine ran low on memory, and went on from the ninth of 24 rounds.

| | Wrong pieces called "done", of 39 | Correct pieces that pass, of 49 |
|---|---|---|
| Checks alone | 4 | 49 |
| Two agree (the main rule) | 1 | 36 |
| With unusable tasks counted against it | 1 | 25 |

- **It flagged 3 of the 4 known misses, as predicted, and only 2 for the right reason.** `limiter-R1` was flagged where the
  brief is silent, and no case showed its real fault. `tree-K1` was missed: no case reached its fault either.
- **It holds back a lot of correct work:** 13 of 49, and 12 of those only because the brief leaves a case open. An example
  is what to raise for an input that makes no sense.
- **For two of the eight tasks it had nothing to say.** No solution for `jobs` or `fill` could be used. Four were wrong and
  the approved examples caught them. One could not be read, and one only because of fix 3.
- No usable second solution was wrong: 0 of 15.
- Of 24 solutions and 24 scripts of trials, 3 each were rejected. Six scripts were repaired, in the last 16 rounds. The
  first eight did not count repairs, because they had started before the counter was added.

The bar would be met here, but counted against unusable tasks by a hair: 25 of 49 correct pieces pass, and it takes half.
The prompts, the voting rule and the thresholds stay as they are.

## Result

22 December 2026. The output of the script is in [`results.txt`](results.txt), and the owner's extra rows are in
[`extra-rows.txt`](extra-rows.txt). The 176 pieces are 95 correct and 81 wrong ones.

| | Limit | Checks alone | **Two agree (the main rule)** | Unusable task counted against it | Stricter rule for real projects |
|---|---|---|---|---|---|
| Wrong work called "done" | at most 1 in 20 | 6 of 81, too many | **1 of 81** | 1 of 81 | 0 of 81 |
| Wrong work caught | at least half | 65 | 65 | 65 | 65 |
| Correct work rejected | at most 1 in 10 | 0 of 95 | 0 | 0 | 0 |
| Correct work called "done" | at least half | 86 of 95 | **76** | 68 | 68 |

The other wrong pieces, 10 without second solutions and 15 with them, are "unproven", which stops for the owner. By the
committed rule this is also a step forward: 5 of the 6 misses are gone, each because of its real fault.

### What it adds where the examples say nothing

The approved examples alone catch 60 of the 81. The method has to earn its place on the other 21:

| | Not caught by an example | Checks: caught | Checks: unproven | Checks: called "done" | With second solutions: called "done" |
|---|---|---|---|---|---|
| Faults we planted | 17 of 48 | 4 | 9 | 4 | **1** |
| Qwen's own mistakes | 4 of 33 | 1 | 1 | 2 | **0** |
| Both | 21 of 81 | 5 | 10 | 6 | **1** |

- **Flags on these 21 for the right reason: 16 of 17.** One was only flagged where the brief is silent, and the checks had
  already rejected it. Four were not flagged. Over all wrong pieces, 71 of 72 flags show the real fault.
- **So on the hard ones, the checks alone miss 6 of 21, and second solutions 1 of 21.** Four mistakes by Qwen are too few to
  say much about real mistakes.
- **The miss is `maze-R3`,** a planted one: it never ends if there is no way out. None of the three trials for `maze` could
  be used, so nothing was compared. The approved example for it has walls right around the start, where the fault does not
  show. It is the only piece called "done" that should not be, so there is nothing for misses to have in common.

### Our answer key missed a fault

`spans-0`, by Qwen, counts as correct because it passes our hidden tests. It is wrong: given the same span twice, it
returns neither. The checks called it "done", and the second solutions flagged it for exactly this. The committed scores
keep the label. With it put right, the checks alone miss 7 of 82, and the main rule still 1 of 82.

The other piece on that list, `cache-3`, is correct. It refuses a size of 0, which the brief rules out.

### What it costs

- **10 correct pieces were held back,** `spans-0` among them. **For the other 9, the brief leaves the case open.**
- **Rejected replies:** 2 of 48 solutions and 11 of 48 trials. One solution never came and one could not be read. Of the
  trials, 7 could not be read, 4 of them for a bracket too many, and 4 held a solution or something else instead of `trial`.
  17 replies were repaired. Almost 1 trial in 4 lost is a weakness, and it caused the one miss.
- **Time:** 2 hours 44 minutes to write the solutions and trials, on top of 1 hour 26 minutes for the checks, for 16 small tasks.

### How many questions the owner would have had

We ran the trials again on those 9 pieces to list every case ([`questions.json`](questions.json)). They differ on 149
different cases, and those are 7 questions:

| Question | Pieces it would release | Really open? |
|---|---|---|
| `unpack("Z0")`: an error, or nothing? | 1 | Yes |
| 9 from coins of 1, 3 and 4: is `[3, 3, 3]` as good as `[4, 4, 1]`? | 1 | Yes |
| `add_minutes("10-00", 5)`: an error, or "10:05"? | 1 | Yes |
| A month 13 | 2, and 1 more with the next | No, the brief says it is never asked |
| 30 February | 1, and the same one more | No, the same |
| A span whose start is after its end | 1 | No, the brief rules it out |
| An error of its own kind that is also a ValueError | 1 | No, the trial looked at the name of the error |

- **Answering all 7 releases all 9 pieces,** if each answer is "either is fine". Then 85 of 95 would pass.
- **An example of one case is not enough.** Only `add_minutes` differs on a single case. The other pieces differ on 7 to 58 of the same
  kind, so an answer has to cover the kind.
- **4 of the 7 should never reach the owner,** because the brief has answered them. That has to be checked first.

### Predictions

| | Predicted | Found |
|---|---|---|
| 1. Smoke test | At least 3 of 4 known misses | 3. Right |
| 2. Wrong among usable second solutions | 1 in 5 to 1 in 2 | 1 of 44. **Wrong, they are much better** |
| 3. Correct work held back, two agree | 1 in 20 to 1 in 5 | 10 of 86. Right |
| 3. The same, any one differs | 1 in 3 to 4 in 5 | 14 of 86. **Wrong, it costs less** |
| 4. Misses flagged for the real fault | At least half | 5 of 6, and the trials never reached the other. Right |
| 5. No second opinion | At most 2 tasks | 1. Right |
| 6. Branches reached | At least 9 in 10 | All, in the middle piece. Right |
| 7. Held back only where the brief is silent | At least 1 in 4 | 9 of 10. Right |
| 8. Wrong work called "done" halves | Yes, and 1 in 20 about even | 6 to 1. Right |

### What this does not show

- **We wrote the tasks, most of the faults and the answer key,** and the tasks are small. We also wrote 64 of the 95 correct pieces.
- **1 of 81 is a good result, not proof.** 11 pieces of work share each task, so they are not independent either.
- **All of it rests on approved examples,** and we stood in for the owner. A second solution that misreads the brief as the
  work does is not seen.

### What comes next

As decided before the run: the setup is frozen, and the sealed set is prepared at the size that 95% needs. Before the freeze
the owner made [three changes](../2026-12-22-sealed-set/README.md): one more try for a reply that cannot be used, the stricter
rule as the primary one, and checks from two groups. On the pieces above, that rule calls 0 of 81 wrong pieces "done" and
passes 68 of 95 correct ones.

**The added arm below is not run.** Its rule calls it inconclusive if Nemotron's solutions share a mistake in fewer than two
tasks. Only 1 of its 44 usable solutions was wrong at all, so no two can share one. The run would cost hours and could not
change anything.

## Added arm: solutions from different models, 21 December 2026, before any run

**Not run.** See [what comes next](#what-comes-next).

The run above stays as committed, and this arm cannot change its result.

**Question:** do three solutions from three different local models share fewer mistakes than three from one model?

**Setup:** the same 16 tasks, the same work and the same three trials, written by Nemotron. Only the solutions differ:

| Trio | Solutions |
|---|---|
| Nemotron | The three of the main run |
| Gemma | Three by Gemma 4 12B |
| Qwen | Three by Qwen 3.5 9B |
| Mixed | The first of each |

Qwen also did the work that is being checked, so a Qwen solution may share the mistakes of that work. We only have these
three models, so we report Qwen's own mistakes and our planted ones apart.

**Compared for each trio:** tasks with a shared mistake, which means that two usable solutions give the same wrong result
for the same input; wrong pieces found that the checks call "done"; correct pieces held back; tasks with fewer than two
usable solutions; and how often each model is right alone.

**Prediction:** the mixed trio shares mistakes in fewer tasks than the average trio of one model. It also has fewer usable
solutions than Nemotron alone, because Gemma and Qwen are weaker. In all, it finds no more faults than Nemotron.

**Rule:** the mixed trio replaces three by Nemotron only if it has at least two fewer tasks with a shared mistake and at
most half as many, finds at least as many wrong pieces, and holds back no more correct ones. If Nemotron shares a mistake
in fewer than two tasks, the result is inconclusive. A win has to be repeated on other tasks before it is used.

**From the literature:** in [one study](https://arxiv.org/abs/2607.02808) of 224 contest problems, different models failed
together less often than one model did, and were still far from independent. The same-model trios scored slightly higher,
0.92 against 0.90, but the authors say that this is inflated, because strong models gave more of them. That is why we also
report each model alone. [Another](https://arxiv.org/abs/2606.20158) saw 429 inputs where versions failed together, with
115 expected by chance, on a single specification. Neither measured how often two agree on the *same* wrong result, which
is what our rule depends on.

## How to run

```sh
cd experiments/2026-12-21-second-solution
python run_second.py collect       # Qwen does the 16 tasks, four times each
python run_second.py draft         # Nemotron drafts the examples
python run_second.py review        # then correct the drafts by hand into examples.json
python run_second.py examples      # run the examples on all work
python run_second.py write         # Nemotron writes three sets of checks
python run_second.py second        # and three second solutions and trials
python run_second.py compare
python run_second.py score
```

The added arm comes after that: `python run_mixed.py write`, then `compare`, then `score`.

The smoke test is `second`, `compare` and `score` with `--smoke`. It uses the work of the approved examples experiment.
