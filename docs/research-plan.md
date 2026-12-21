# Research plan for the reasoning side

The part of the tool that reasons will coordinate all work on a project. It has five jobs. So far we have measured one
of them. This plan gives each job a question, a prediction and a bar, **written on 21 December 2026, before any score
for the four new ones.** It was amended later that day, also before any score: every share must be proven with 95%
confidence, each bar needs a number of projects, and the project record is also tested with random errors.

## Where each job stands

| Job | Measured? | Latest result | Bar |
|---|---|---|---|
| Understand the brief | No | None | Below |
| Keep track of the project | No | None | Below |
| Plan and instruct | No | None | Below |
| Verify the work | **Yes** | **Missed.** 4 of 39 wrong pieces called "done" | [The four limits](../README.md#roadmap), then the sealed set |
| Find what is missing | No | None | Below |

## Rules for all five

- **Plain code coordinates.** It holds the project's state and makes the decisions. A model answers one narrow
  question at a time, and its answer is a proposal.
- **A model qualifies for each job on its own**, with a scorecard for that job. If none passes, the job stays in shadow
  mode. The bar is never lowered. The owner may choose a stronger model for that job, and it must pass too.
- **"95% sure" means** that a result this good would come up less than 1 time in 20 if the true rate were at the limit.
  For a limit of 1 in 20 that takes no miss in 59 cases, 1 in 93 or 2 in 124. Two misses in 40 also look like 1 in 20,
  but the true rate could then be 15%.
- **A share such as "7 in 10" is a bar on the true rate, and also has to be proven with 95% confidence.** For 7 in 10
  that takes 41 of 50, 78 of 100 or 152 of 200. For 9 in 10 it takes 58 of 59 or 96 of 100.
- **Cases from one project are not independent**, so each bar also needs a number of projects, and no project gives
  more than a tenth of the cases. We also report the result with each project left out in turn.
- Bars for tests that are already committed do not change. The stricter bar is for the sealed sets, which are used once.
- Models are tuned on one set of cases and judged on another. One model never writes the cases, plays the owner and
  judges the answers. Where a model has to judge, we label a sample by hand and publish how often the two agree.
- One study at a time, and each part is kept only if it earns its place.

## 1. Verify the work (now)

**Question:** do second solutions find the wrong work that no check catches? The [plan, predictions and
rule](../experiments/2026-12-21-second-solution/README.md) are committed.

**From the literature:** in a [study of faulty programs written by models](https://arxiv.org/abs/2609.09315), test
suites with full branch coverage triggered 39% of the faults, and their own assertions caught 1 to 2%. The faults were
picked for being hard. Writing the expected answers without seeing the code raised that from about 1.8% to 8.5%, but
only for one of three kinds of suite. So knowing the right answer is the hard part. We do not take coverage or mutation
scores as proof. The study did not test a second program, or whether models share mistakes, so we measure both.

**Bar:** the four limits, then on a sealed set 95% sure that under 1 in 20 wrong pieces are called "done". The
sealed set has at least 124 wrong pieces from at least 30 tasks, which leaves room for two misses.

## 2. Keep track of the project (next)

**Question 1:** does plain code catch a wrong project record before the next action uses it?

At every stop, code works the record out again from its sources: the signed charter, the approved steps, the commits
and the check results. It also checks that the next action follows from the record. We plant these errors, one at a time
and in pairs that hide each other, and mix in records without any:

- a step count that is one too high or too low, and an event that is missing;
- a step marked approved that was only received, and an approval of an older version;
- something withdrawn that is still shown as valid;
- work that was done and not recorded, or recorded and never done;
- a wrong commit, a check result on the wrong commit, and a failed check recorded as passed;
- charter text that differs from the signed text.

Catching these would only show that it finds the mistakes we thought of. So **a second group is made by code that
knows nothing about the checker**: it takes a random field of a random record and changes, removes, repeats or swaps
its value. A change that leaves the record equal is drawn again. The two groups are reported apart.

We also make random changes to the sources and report them, without judging them. They show which sources need
protection.

**From the literature:** in [one study](https://arxiv.org/abs/2612.11030), an agent took a planted wrong record into
its next action in 23 of 30 cases. That was office casework, one kind of error and one model that had been told to check
"when needed". Asking models to check helped little. Nobody measured a check by code, which is our idea to prove.

**Prediction:** code catches every error whose source is kept. It misses those where the record is the only source,
which shows us what else to store.

**Bar:** no miss in at least 59 planned errors with at least 5 of each kind, **and** no miss in at least 59 random ones,
and no false alarm in 59 clean stops. The records come from at least 10 projects with different histories. A random
change to a field that has no source counts as a miss.

**Question 2:** does a change to the requirements ever silently drop or alter another one?

Each requirement has a fixed id, a status (active, deferred or removed), a scope, open questions, and evidence. A model
proposes one change to one id. Code applies it, keeps the rest as it was, and clears the evidence of what changed.
Nothing is deleted, only marked removed.

**From the literature:** in [a test of six setups](https://arxiv.org/abs/2611.07307), none ever got the touched
requirements exactly right, on 312 changes each. But the models had to write the state out again from a long chat, and
exact match punishes small differences. It is a reason to let code hold the state, and not a drop rate.

**Prediction:** code never drops one. The model picks the wrong requirement, or misses that a message changes one, in
1 in 10 to 1 in 3 changes.

**Bar:** no requirement dropped or altered without a proposal in 59 changes, and 95% sure that under 1 in 20 changes
are applied to the wrong requirement without the owner being asked. The changes come from at least 10 projects.

## 3. Understand the brief

**Question:** how many of the owner's unstated requirements does our intake bring up, with at most 10 questions?

We also report 5 and 20 questions, to see whether the limit or the model holds it back. Only 10 is judged.

Three conditions on the same cases: no questions, our questions, and all requirements given. The intake's result is
frozen before it is scored. A simulated owner answers only what is asked. [SWE-Clar](https://arxiv.org/abs/2610.31854)
has 100 tasks with 512 requirements, and its paper says that data and code are under the MIT licence. We still have to
check in its repository that the hidden requirements are marked.

**From the literature:** there, asking questions took one weak model from 6% to 49% of tasks passed, and to 75% with
every requirement given. Nine models fully uncovered 34% to 54% of what was hidden. They could ask as much as they
liked, so our result will not be directly comparable.

**Prediction:** with our local models, between 1 in 5 and 2 in 5 are uncovered. Many of the rest are noticed by nobody,
and not asked about badly.

**Bar:** more than 7 in 10 of the hidden requirements uncovered, on at least 200 of them from at least 40 projects. That
takes 152 of 200. And 95% sure that under 1 in 20 of the stated requirements were invented or got wrong. This is far
above what the paper's best model reached, so we expect to miss it at first. Until it is met, the owner's signature on
the charter covers the gap.

## 4. Plan and instruct

**Question:** given the state of a project, is the next decision right, and does the instruction carry all that applies?

We write states with a known right decision: go on, send back with reasons, restart, ask the owner, or stop. Code
checks that an instruction names every requirement and charter rule that applies, and adds none.

**From the literature:** an [8B model trained on one kind of coordination](https://arxiv.org/abs/2606.21740) beat the
model that had taught it, on planning puzzles, and stayed behind a stronger one. It had help from fixed rules, and
trained on eight large GPUs. Nothing was shown for coding. So training is a later option, and not a plan.

**What we do now:** record every decision in full. That means the state as shown, the options, the choice and who or
what made it, the raw answer, the settings, the checks before and after, how it ended and who confirmed that, and the
cost. Failed runs are kept and marked. This has to be in place before the
first shadow run on a real project, because that history cannot be made again. Before any training we check that the terms of the model that made the decisions
allow it.

**Prediction:** plain rules make most decisions right. The mistakes are in telling "send it back" from "ask the owner".

**Bar:** no case in 59 where it goes on when it must ask or stop. More than 9 in 10 decisions right, on at least 100 from
at least 20 projects, which takes 96 of 100. No requirement left out in 59 instructions.

## 5. Find what is missing

**Question:** if features are taken out of a finished project, how many does the proofreader notice, and how many false
gaps does it report?

Features are removed cleanly from public projects, with their tests and mentions, while the vision document stays.
Untouched projects are mixed in.

**From the literature:** none of the five papers covers this. We search for more before we start.

**Prediction:** it finds more than half of the features that the document names, and few that it only implies. More
than half of its reports on untouched projects are false.

**Bar:** more than 7 in 10 removed features found, and more than 7 in 10 of its reports true. Each is judged on at least
100, from at least 20 projects, which takes 78 of 100.

## Order

1. Finish "[predict, then run](../experiments/2026-12-21-predict-then-run/README.md)", then the second solution.
2. The project record, because it is mostly plain code.
3. Understanding the brief.
4. Planning and instructing, then finding gaps.

If a job misses its bar, we look for the cause, search for a method that addresses it, and test that next.
