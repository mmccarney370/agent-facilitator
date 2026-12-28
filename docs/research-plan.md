# Research plan for the reasoning side

The part of the tool that reasons will coordinate all work on a project. It has five jobs. So far we have measured one
of them. This plan gives each job a question, a prediction and a bar, **written on 21 December 2026, before any score
for the four new ones.** It was amended later that day, also before any score: every share must be proven with 95%
confidence, each bar needs a number of projects, and the project record is also tested with random errors.

## Where each job stands

| Job | Measured? | Latest result | Bar |
|---|---|---|---|
| Understand the brief | No | None | Below |
| Keep track of the project | **First question** | **Missed.** The fourth version found every error, but gave 5 false alarms in 177 clean stops, and 14 of 33,533 orders of answers were wrong. All have one cause, and none is a false "finished". Reopened only for a fault in real use | Below |
| Plan and instruct | No | None | Below |
| Verify the work | **Yes** | **In doubt** since 27 December 2026, because our answer key [had mistakes](incidents/ANSWER-KEY-wrong-work-counted-as-right.md). Wrong pieces called "done" by the rule in the exam: 7 of 89 strictly counted, 1 of 83 without numbers that nobody would enter, and 0 of 81 as published. By "two agree": 8 of 89, 2 of 83 and 1 of 81 | [The four limits](../README.md#roadmap), then the sealed set |
| Find what is missing | No | None | Below |

### How large can things get?

**The owner's idea of 27 December 2026. It is built after the sealed score, and the frozen verifier stays as it is until then.** The verifier has a [known blind spot](incidents/ANSWER-KEY-wrong-work-counted-as-right.md#a-known-blind-spot-extreme-numbers): it called all 6 pieces "done" that fail only with extreme numbers.

1. **The tool asks.** The questions or the charter say how large things can get, for example "amounts up to 1 million". The owner signs it, so it is clear what has to work, and what doesn't.
2. **The checks always try the edges of that range:** the smallest and the largest value, and the ones next to them. Code does that, without waiting for a model to think of it.

How well it works has to be measured with a prediction and a bar, on new pieces and not on these six.

## The main study: does supervision help?

Added on 21 December 2026. Five passed scorecards would not show that a project turns out better with the tool. This
study asks that, and its result is published either way.

**Question:** with the same coding agent, the same projects and the same time and tokens, does the tool give better
projects than the agent alone?

| Arm | What the agent gets |
|---|---|
| A. Alone | The brief, and one go |
| B. Alone with the same extras | As much more time and as many more tokens as C used, and a plain "check your work" |
| C. Supervised | The tool |

**B is the arm that counts.** Without it, any gain could come from the extra time alone.

**Measured on every project:** the share of requirements met at the end, by hidden tests; requirements that were met
once and are broken at the end; the owner's minutes and questions; tokens and hours. The tool never sees the hidden
tests, and nothing it writes comes from them. Each project is run at least twice in each arm, because single runs
differ a lot.

**Prediction:** C meets 5 to 15 more in 100 requirements than A, and 0 to 10 more than B. It breaks fewer earlier ones
than both. It costs the owner time that A and B do not.

**Rule:** supervision helps if C beats B by at least 5 in 100 requirements, and the 95% interval over projects stays
above zero, and C does not break more earlier requirements. If the interval includes zero, the answer is "not shown".
If B is as good as C, we say that extra time does the same.

**Pilot first:** 8 projects, twice in each arm. It only gives the spread, so that we can work out how many projects the
study needs, and its projects are not used again. It starts once the verifier meets its bar.

**Tasks:** the first choice was [FeatureLoop](https://arxiv.org/abs/2610.35488), with 61 tasks whose requirements come in
stages. **We found no released tests, code or licence for it**, so we cannot use it now. Of the other three we named, one fits:

| Benchmark | Fits? | Licence of the tasks | Why |
|---|---|---|---|
| [SlopCodeBench](https://github.com/gabeorlanski/scb-problems) | **First candidate** | Apache 2.0 in the repository, MIT on its data page | 36 projects of 3 to 8 steps, with tests for each step that also run the older ones |
| [EvoCode-Bench](https://github.com/UniPat-AI/EvoCodeBench) (2026) | No | CC BY-NC 4.0, not for commercial use | Has steps, but mostly in Go and none in Python |
| [EvoCodeBench](https://github.com/seketeam/EvoCodeBench) (2024) | No | None stated for the data | Single functions |
| [FeatureBench](https://huggingface.co/datasets/LiberCoders/FeatureBench) | No | MIT, plus those of 24 projects | One request for each task, no steps |

From SlopCodeBench we would leave out 11 projects, which leaves 25. Four contain data from a game whose terms allow only
non-commercial use. Six do not run the older tests at some steps, and that is what we want to measure. In one, the
authors say that their own solution fails tests. We follow the Apache terms, the stricter of the two.

**They run without a network.** On 21 December 2026 we ran the authors' own solutions for these 25 projects in a container
with every package built in, 2 GB of memory, one processor and 5 minutes for each step. 129 of 142 steps pass, 124 of
them the first time. No failure that is left comes from the missing network:

| Projects | Result |
|---|---|
| 20 | Every step passes |
| `pwd_manager` | Passes, but 3 to 5 tests that depend on timing failed on a busy machine |
| `env_manager` | 1 step fails the same 3 tests each time, also with a network |
| `dynamic_buffer` | 1 step fails the same 2 tests each time, also with a network. 2 more also run out of time |
| `mocked_http`, `test_translator` | 2 and 7 steps run out of time. No test that ran failed |

We would use the 20 projects, with 112 steps. Not known: whether the tests that ran out of time would pass. The image has
to be kept, because the benchmark does not fix all versions. An agent can only use the packages that are in it.

**What the pilot would cost.** An estimate, and nothing has been spent. Eight projects have about 45 steps. Two runs in each
arm give 90 steps for A. We guess that C needs twice the work of A, and B gets as much as C. That makes about 450 steps'
worth of work, and between 360 and 540 if C needs 1.5 to 2.5 times as much.

| Agent | Money | Agent's time | Our verifier, on the local card |
|---|---|---|---|
| Local, Qwen 3.5 9B | None, apart from power | 90 to 360 hours, on the same card | 20 to 80 hours |
| Claude Opus 5.6 or Sonnet 5.6 | About $580, between $300 and $950 | 40 to 130 hours, and several can run at once | The same |

- **Money:** the [benchmark's paper](https://arxiv.org/abs/2603.24755) measured $2.17 a step for Opus 4.7 and $1.96 for Sonnet
  4.6. At [today's prices](https://platform.claude.com/docs/en/about-claude/pricing), and if the newer models use as many
  tokens, that is $0.85 to $1.75 a step for either. Single steps differed a lot, by about as much as the average itself.
- **Local time:** a guess of 15 to 40 minutes a step, from 54 tokens a second. Qwen has only done small tasks for us.
- **Verifier:** 8 minutes for each stop with three sets of checks, and 20 to 26 with second solutions too, measured on small
  tasks. Larger projects may take longer.

**To make the guesses smaller first**, the owner has agreed to the free one ([plan and
limits](../experiments/2026-12-22-agent-alone/README.md)): run arm A once on three projects, about 17 steps. That is free with the local agent
and takes 4 to 11 hours. With a stronger one it costs $15 to $30. It shows whether the agent is good enough for the study to mean
anything, and those projects are not used again. **Done on 22 December 2026: the free agent is too weak.** On average, 11.4% of the tests passed at the end. The limit was 20%. So the
study needs a stronger agent, and the owner decides about that.

**Options for a stronger agent,** gathered on 22 December 2026. Nothing has been started or spent. The cost is for the pilot's 450 steps, between 360 and 540:

| Agent | Cost of the pilot | Agent's time | How it would run | How good it is |
|---|---|---|---|---|
| Local, [Qwen3.6 35B A3B](https://huggingface.co/Qwen/Qwen3.6-35B-A3B), 23 GB | None, apart from power | A guess of 150 to 300 hours, on the card that the verifier also needs | Our server, partly from the computer's memory | Its maker says 73.4% on SWE-bench Verified. No result on this benchmark |
| Claude Opus 5.6, through a plan that somebody already has | No extra money, but part of the plan's weekly limit | 40 to 130 hours | A login in our container. That was never tried ([#19](https://github.com/mmccarney370/agent-facilitator/issues/19)) | Opus 5.5 solved the core tests of 74% of the steps, and every test of 14% |
| Claude Opus 5.6, on the **monthly API credits** of a Max or Ultra plan | About $450 of credits: 5 months of Max ($100 a month) or 2 to 3 of Ultra ($200) | The same, but spread over those months | A key that the container never holds, as now | The same |
| Claude Opus 5.6, paid by use | About $450, between $350 and $540 | The same | The same key, with money behind it | The same |

- **The $450:** the [leaderboard](https://snorkel.ai/leaderboard/slopcode-bench/) measured $0.99 a step for Opus 5.5 at medium effort, and Opus 5.6 has the [same prices](https://platform.claude.com/docs/en/about-claude/pricing).
  At its highest effort it was $4.17, so about $1,900, and it did no better. This replaces the $580 above.
- **The credits cover the way we start Claude.** They pay for the Agent SDK [with a key from the linked Console organization](https://support.claude.com/en/articles/17154008), and not for Claude Code in a terminal
  or an editor. Our container starts it through the Agent SDK, and it reports itself to the provider as `sdk-ts, agent-sdk/0.3.347`. A test checks that. Only a first paid request can prove how it is billed.
- **The owner's order, 22 December 2026:** monthly credits first, then the plan, then paid by use. No option is decided.
- **A hard limit, in the tool.** Every model that is not on this machine now needs [one](../src/facilitator/workspace/spending.py), or it does not start. Before each request, the most that it can cost is set aside. If that does not
  fit, nothing is sent. The work also stops when the provider says that the credits are used up, or when the file with the sum is gone.
- **What stays unused of it:** at first, each byte counts as a token, which is far too much. Once that does not fit any more, the tool asks the provider for its own count, which is free, and adds a tenth. With Opus 5.6 and replies of
  at most 32,000 tokens, about $0.90 stays unused if the last request has 50,000 tokens, $1.20 at 100,000 and $1.75 at 200,000. So of the $15 for the first test, about $1 to $2. The limit for it has to be that much higher.
- **A run that the limit cuts off is a fault of ours.** It does not count as a failure of the agent, and it is run again.
- **What the tool cannot see** is the account: with bought credits or automatic top-up there, only our own limit holds. So
  top-up stays off, no credits are bought, and the limit is never above the credits that are left. A second limit can be set in the Console, for a workspace of its own.
- **Local speed:** people report 24 to 47 tokens a second for this model on a desktop card with 12 GB. We have not measured it here. Qwen3-Coder-Next is larger, with 52 GB, and does not fit beside other work.
- **Every option first needs the test that Qwen 3.5 9B failed,** on three projects that nobody has used: about 15 steps, so about $15 with Opus. An agent can also be too strong, and nobody has published
  the share of tests that these models pass.
- **The projects run short.** Of the 20 that work offline, 3 are used. See the next part.

**Which projects, decided on 22 December 2026, before any run** ([the sums](../experiments/2026-12-22-pilot-size/README.md)):

- The first test takes 3 public projects. If the agent passes, **the pilot uses these 3 again and 5 more,** each run anew. That leaves 9 public projects, and not 6. Using them again changes the spread by 3% at most.
- **The pilot keeps 8 projects.** With 6, the study would need 16% more projects of our own to be equally safe.
- All arms of a project run in the same month, also if the credits make a break necessary.

**Projects of our own.** The tests and solutions of the benchmark are public, so a strong model may have seen them. **So the study's answer rests on projects that were never published.** The 9 public ones are reported apart.

- **How many: we plan 20.** With a spread of 10, that shows a true gain of 8 in 9 of 10 cases. The pilot sets the final number, from 15 to 30. If it asks for more than 30, the owner decides before anything is written.
- **What it costs to run them:** about 1,120 steps, so roughly $1,100 with Opus. That is far more than the pilot, and more than half a year of either kind of credits. It is the owner's decision, after the pilot. The report on the
  pilot gives the chance of a clear answer next to the cost, and a cheaper version if there is one.
- **Who writes them:** as for the [sealed set](../experiments/2026-12-22-sealed-set/README.md), a fresh session that knows nothing of the tool writes the brief in steps, an answer and hidden tests. A second one writes its own answer from
  the text alone. If the two disagree, that is settled before any agent sees the project. The owner reads some of the briefs, to say whether they are like real work.
- **The weak point:** if the author and the agent are the same kind of model, they may read a brief in the same way. That is equally so in every arm, but it can make projects too easy. So at least 5 should come from another maker's model or from a
  person. Who that can be, without extra cost, is open.
- **They stay secret:** only their fingerprints are published before the study, and the projects after it.
- **What it takes to write them is not known.** The 2 larger sealed tasks, which come next, will show it. None is written before that.

Not settled yet:

- How hard they are for our agent. The best published agent passes every test at 14.8% of the steps, so we would count
  the share of requirements met. If the agent is too weak, no arm can matter, and only the pilot shows that.
- The tests and solutions are public, so a model may know them. Projects of our own that were never published are added
  and reported apart.

**From the literature:** FeatureLoop supports checking old work again: of 642 requirements that had passed once and were
checked later, 73 (11.4%) failed. Its correction step raised success by 12.4 points, but its messages came from the same
tests that gave the score, and it used 47% more tokens. So that is not evidence for a tool like ours. Of 119 projects
that it "rescued", 57 had never received a message, which shows how much single runs differ.

**What could be wrong while every check still passes?** The hidden tests miss what the owner cares about, so the owner
also judges a sample without knowing the arm. The simulated owner is more helpful than a real one. We tuned the tool on
similar projects. The agent is too weak or too strong for any arm to matter, so the pilot also drops projects that every
run passes or fails.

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
- **A live score needs another rule.** The numbers above hold for one look at a number of cases fixed ahead. If we look
  after every case, a lucky pass becomes far more likely: at a true rate of 1 in 20 the usual test is passed at some point
  in 12% of runs by case 200, and not in 5%. So shadow mode uses a [test by betting](https://arxiv.org/abs/2010.09686),
  `watched` in `core/bars.py`, which holds however often one looks. For under 1 in 20 it takes 74 cases without a miss,
  123 with one and 167 with two. It is used within one project, on faults planted in copies of its own verified work.
  The cases need not be independent. The test holds if, given all that came before, the next case would be missed at least
  as often as the bar says ([section 2](https://arxiv.org/abs/2010.09686)). An average at the bar is
  [not enough](https://arxiv.org/abs/2611.40028), so easy planted faults are never mixed with real ones. It starts again
  for each version of a model and only uses cases whose truth is known. The sealed sets keep their fixed size, cover many
  projects and are looked at once. *Corrected on 21 December 2026: it used to count each project once, so one user could
  never have reached it.*
- One study at a time, and each part is kept only if it earns its place.
- **Before a job is scored, its plan says what could be wrong while every check still passes.** Each answer becomes a
  group of cases, a number we report, or a stated limit. Added on 21 December 2026, before any score for the four new
  jobs.

## 1. Verify the work (the sealed set comes next)

**Question:** do second solutions find the wrong work that no check catches? The [plan, predictions and
rule](../experiments/2026-12-21-second-solution/README.md) are committed.

**From the literature:** in a [study of faulty programs written by models](https://arxiv.org/abs/2609.09315), test
suites with full branch coverage triggered 39% of the faults, and their own assertions caught 1 to 2%. The faults were
picked for being hard. Writing the expected answers without seeing the code raised that from about 1.8% to 8.5%, but
only for one of three kinds of suite. So knowing the right answer is the hard part. We do not take coverage or mutation
scores as proof. The study did not test a second program, or whether models share mistakes, so we measure both.

**Bar:** the four limits, then on a sealed set 95% sure that under 1 in 20 wrong pieces are called "done". The
sealed set has at least 124 wrong pieces from at least 30 tasks, which leaves room for two misses.

**What could be wrong while every check still passes?**

- The checks, the examples and the second solutions all misread the brief in the same way. We report how often the
  second solutions share a mistake. Only the owner's approved examples stand against it.
- An approved example is itself wrong. Nothing here can find that.
- The work does something nobody asked for, such as deleting a file or adding a slow or unsafe step. No requirement
  mentions it, so no check looks. Only the charter's rules and the limit on changed lines cover part of this. It is a
  limit of this test, and the sealed set needs a group of such cases.
- No trial reaches the fault. We report the branches reached and the faults that no trial showed.
- The work is right for its own step and breaks an earlier one. The project record has to cover that (job 2).

**Next to it: second solutions from different models.** Added on 21 December 2026, before any score. The committed run
stays as it is. The [plan and rule](../experiments/2026-12-21-second-solution/README.md) of this arm are in its README.

The result of 22 December 2026 makes it inconclusive by its own rule before it starts, so it is not run.

**Next idea: one short question where the brief is silent.** Asked for by the owner on 22 December 2026. **It is not built.**

- **Why:** second solutions held back 9 correct pieces only because the brief left a case open. Those were 149 different
  cases, but [only 7 questions](../experiments/2026-12-21-second-solution/README.md#how-many-questions-the-owner-would-have-had).
- **What the owner sees:** the shortest case, what the work gives and what the other solutions give. The answers are "this
  one", "the other one", "either is fine" and "this never happens".
- **What the tool does with it:** "this one" and "the other one" become an approved example. The last two cannot be an
  example, because there is no single right result. They become a line in the brief that the owner approves.
- **The hard part is the kind.** An answer about one case settles only that case. Only 1 of the 9 pieces would have been
  released by it. So the question has to name the kind, such as "a letter followed by 0". A model may propose the
  wording. Code then sorts the cases that differ by it, and the owner sees one that fits and one that does not.
- **First ask the brief.** 4 of the 7 questions were already answered in it. Such cases should be dropped before the owner
  hears of them, and only on a line of the brief that is shown with it. A wrong drop would hide a real fault, so
  dropped cases are kept and counted.
- **Test before use:** the same trials with 71 real faults and 9 silent cases. **It must not drop or release one of the 71
  faults.** Prediction: at most one question for each two tasks, and at least 7 of the 9 released.
- **What could be wrong while every check passes?** The owner says "either is fine" to a case that hides a real fault of
  another kind. So after each answer the rest of the cases are compared again.

**Does sending work back help?** Added on 21 December 2026, before any run.

- **Question:** after a send-back, how often is the work fixed, unchanged, or worse?
- **How:** the checks that ran before the send-back run again after it. "Fixed" is a failed check that now passes.
  "Worse" is a check or hidden test that passed and now fails, even if something else was fixed.
- **The best version is always kept.** New work replaces it only if it fixes a check that failed and breaks none that
  passed. Plain code decides that.
- **Prediction:** half or more of the first send-backs fix the work, fewer than 1 in 5 of the third ones do, and 1 in 20
  to 1 in 5 make something worse.
- **Rule:** we keep sending work back for as many rounds as fix more than they make worse, in at least 59 send-backs from
  at least 10 projects. After that round, the tool starts again or asks the owner.
- **In shadow mode nothing is sent back.** There we record what would have been sent back, and what the agent did next by
  itself. The effect itself can only be measured where the tool acts, first in the pilot of the main study.
- **From the literature:** [one study](https://arxiv.org/abs/2607.17641) saw correct answers fall from 70% to 12% in five
  forced rounds. But there the repairer was given a **deliberately corrupted problem**, every round was forced, and a
  small model judged by vote. Without that, the same model rose from 74% to 88%. In FeatureLoop, 15% of failed stages
  recovered within two rounds, and half of the replies changed nothing. So the harm is possible and not shown for real
  failing checks. Keeping the best version was the safest rule in that study when the judge was poor.

**Next idea: a doubt tree.** Designed by the owner on 21 December 2026. **It is not built.** The
second-solution test had to be scored first.

Today every stop gets the same checks. A doubt tree puts the effort where the work is most likely to be wrong.

- **The tree.** The root is the claim "this step is done". Its branches are the requirements, then the ways in which each
  could be wrong. Every leaf is an experiment that code runs. Its result settles the doubt, finds a fault, or adds new
  doubts.
- **Where to look next.** Plain code picks the next leaf by risk, how unsure we are, and cost, within a fixed budget. It
  starts with a simple rule. A better one is only learned from recorded trees.
- **What it may do.** A fault must be shown by runs that fail, and one alone is not enough. An open doubt on a requirement makes the work
  "unproven". The tree can never turn "not done" or "unproven" into "done". `settle` and `_choose` keep the final say.
- **How deep.** Plain rules set the smallest tree for each kind of change. A model may ask for more and never for less. A
  random share of the small trees is grown further, to show what they miss.
- **What is kept.** Every tree goes into the decision history. The interface shows it live later.

**What exists already? Most of it.** We read the papers on 21 December 2026.

| Part of the idea | Already in |
|---|---|
| A tree of a claim, the doubts about it and the evidence, where an open doubt counts against the claim | [Eliminative argumentation](https://kilthub.cmu.edu/articles/report/Eliminative_Argumentation_A_Basis_for_Arguing_Confidence_in_System_Properties/6573413) (2015), built by people for safety-critical systems |
| Models that propose the doubts | [CoDefeater](https://arxiv.org/abs/2407.13717): it fully matched more than half of the doubts that people had listed, on two cases |
| Models propose, code works out the verdict, and what is uncertain never passes | [Agent-as-a-Verifier](https://arxiv.org/abs/2611.34132), the closest system. Its agent solved 73 of 87 tasks and not 63, in one run each, and took about ten times as long |
| Choosing what to check within a budget | [BAVAR](https://doi.org/10.3390/digital6040095), mostly in simulation. It won when checks were scarce |
| Depth by risk | [RAVE-Code](https://doi.org/10.32604/cmc.2026.084639) |
| Branching fixes | [SWE-Search](https://arxiv.org/abs/2410.20285), [PSearch](https://arxiv.org/abs/2507.01827) and others |
| Fresh tests for a winner | Good practice. In [one study](https://arxiv.org/abs/2511.16858), 14 of 22 patches refined until they passed the visible tests failed the hidden ones |

**What may be new:** we found no system that combines these parts at every stop of a coding agent, with a next leaf
chosen by plain code within a fixed budget, and small trees grown further at random to measure what they miss. Our search
was limited. We claim no more than that anywhere, and name the closest work next to it. A fair test of adaptive checks against fixed ones, with equal computing time, would be useful
even if the tree loses.

**What the papers change in the design:**

- **A leaf for "something nobody thought of" is always there** and never closes. It is shown to the owner and does not by
  itself make the work "unproven", or nothing would ever be done.
- **Doubts are written down before any experiment runs.** In [one study](https://arxiv.org/abs/2611.02950) trying to refute
  gained 5.6 points when the suspicions were written first, and 0.1 when they were not.
- **An experiment can be doubted too.** In [another](https://arxiv.org/abs/2607.28871), 46% of the agents' passing checks
  said nothing about the bug, and 27% of the tests that failed before a fix and passed after it also failed the
  developers' own fix. So each experiment also runs on the code before the step. One failing experiment makes the work
  "unproven" and can never reject it alone. The present rule for votes stays.

**Test:** the tree against the same checks at every stop, on new tasks, with equal computing time. Everything counts
towards that time, also the doubts that led nowhere. A flat list of the same doubts and a random order of leaves run next
to it, to show whether the tree and the choice of the next leaf add anything. We test a small and a large budget. The
prediction, the number of cases and the exact rule are committed before any run. We keep it only if it misses fewer
wrong pieces, and neither rejects nor holds back more correct work.

**The tree must also beat the flat list at the same budget. If the two tie, we build the list,** because it is simpler.
A difference that could be luck is a tie.

**What could be wrong while every check still passes?**

- No model thinks of the right doubt, so the tree looks settled. We count the known faults that never became a doubt.
- An experiment that crashes, or that would pass on any code, seems to settle a doubt. A crash settles nothing. Where it
  can, code also runs the experiment on a copy with that very fault, and it has to fail there.
- The rule for "risky" is wrong, so a risky change gets a small tree. The random share that is grown further shows this.
- Every doubt comes from one model, so all share its blind spot.

**A separate study: a tree of fixes.** When a step is stuck, the tool tries up to three different fixes, each from the
last verified commit. Weak ones are dropped early, and one is kept only if it passes everything. The checks that chose
the winner cannot also prove it, because the best of three may only fit those checks. In [one
study](https://arxiv.org/abs/2609.19526) the agent that came first in the search, with 19 of 50, scored no better than the
starting one when it was measured again. So fresh checks, written without seeing any of the three, have to pass on it.
It is compared with one more ordinary restart, given the same computing time.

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

**Amended on 21 December 2026, before any score.** The errors above all make the record differ from its sources. A
review found four cases where the two agree and the project is still not finished, and we found two more. The study now
has two parts, with a result for each:

1. **The record matches its sources.** The groups above.
2. **The sources support the claim.** This matters more, because "finished" is what the owner acts on.

What could be wrong while every check still passes? Each of these is a group of cases in part 2:

| Case | What the record must say |
|---|---|
| Later work changed the files that an earlier step was checked on | Not "finished" until one full pass on the last commit: every step's checks, the approved examples and the standing rules. A step that fails there has to be fixed |
| The owner signed a changed charter | Finished steps are checked again under it, and rebuilt only if that fails |
| A step was withdrawn after its code went in | Ask the owner whether to keep or remove the code, and record the answer |
| The same, after its text was changed | The same. The old code is still there |
| An undo commit holds other files than the undo gives, or was never checked | A problem. We work out the files that the undo should give and compare |
| An undo or a removal breaks a step that stays | The steps that stay are checked again with it |
| A step is called done, and its own checks failed or are missing | The state is worked out from the checks, and every requirement needs its approved example |
| A full pass ran fewer or other checks than the step had | A problem |
| A removal changed no files | A problem |
| A removal left some of the step's lines | Show them to the owner and ask |
| A step is still unproven at the end | Ask the owner whether to accept it or to try again, for exactly this full pass |
| A step was tried again | Its second commit needs that answer, a change in the files and proof. Otherwise it is a problem |

Until evidence can be followed by function, any later commit makes the full pass necessary again.

**Still not covered:** a full pass whose checks are too weak, which is job 1; a source that was changed together with
everything that rests on it; what a removed step had deleted or somebody else has rewritten since; and a working folder that differs from the last commit.

**From the literature:** in [one study](https://arxiv.org/abs/2612.11030), an agent took a planted wrong record into
its next action in 23 of 30 cases. That was office casework, one kind of error and one model that had been told to check
"when needed". Asking models to check helped little. Nobody measured a check by code, which is our idea to prove.

**Prediction:** code catches every error whose source is kept. It misses those where the record is the only source,
which shows us what else to store.

**Bar:** no miss in at least 59 planned errors with at least 5 of each kind, **and** no miss in at least 59 random ones,
and no false alarm in 59 clean stops. The records come from at least 10 projects with different histories. A random
change to a field that has no source counts as a miss.

**Bar for part 2:** in at least 59 cases, with at least 5 of each kind and from at least 10 projects, never "finished" or
any other wrong next action. And "finished" in every project that really is.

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

**What could be wrong while every check still passes?** The change goes to the right id and says something else than the
owner meant. Or it contradicts a requirement that it does not touch. Or the owner changed two, and one was proposed. We
report each as its own group, judged by hand.

## 3. Understand the brief

**Question:** how many of the owner's unstated requirements does our intake bring up, with at most 10 questions?

We also report 5 and 20 questions, to see whether the limit or the model holds it back. Only 10 is judged.

Three conditions on the same cases: no questions, our questions, and all requirements given. The intake's result is
frozen before it is scored. A simulated owner answers only what is asked. [SWE-Clar](https://arxiv.org/abs/2610.31854)
has 100 tasks with 512 requirements under the MIT licence, and its data marks 300 of them as hidden. It is public, so models may
know it. **The bar is judged on briefs of our own, with gaps put in on purpose.** The
[draft of that test](../experiments/2026-12-22-understanding/README.md) is waiting for the owner.

**From the literature:** there, asking questions took one weak model from 6% to 49% of tasks passed, and to 75% with
every requirement given. Nine models fully uncovered 34% to 54% of what was hidden. They could ask as much as they
liked, so our result will not be directly comparable.

**Prediction:** with our local models, between 1 in 5 and 2 in 5 are uncovered. Many of the rest are noticed by nobody,
and not asked about badly.

**Bar:** more than 7 in 10 of the hidden requirements uncovered, on at least 200 of them from at least 40 projects. That
takes 152 of 200. And 95% sure that under 1 in 20 of the stated requirements were invented or got wrong. This is far
above what the paper's best model reached, so we expect to miss it at first. Until it is met, the owner's signature on
the charter covers the gap.

**What could be wrong while every check still passes?**

- A vague question gets a generous answer, and counts as uncovered. The simulated owner answers only what is asked, and
  we check a sample by hand.
- The requirement was uncovered and then written down wrong. So we score what the charter says, not what was asked.
- The ten questions went to small things, and the one that mattered was missed. We mark which hidden requirements would
  make the result useless, and report those apart.
- The list of hidden requirements is itself incomplete, or the model saw the public tasks in training. We add projects
  of our own that were never published, and report them apart.
- Two requirements contradict each other, and nobody said so. A group of such cases is added.

## 4. Plan and instruct

**Question:** given the state of a project, is the next decision right, and does the instruction carry all that applies?

We write states with a known right decision: go on, send back with reasons, restart, ask the owner, or stop. Code
checks that an instruction names every requirement and charter rule that applies, and adds none.

**From the literature:** an [8B model trained on one kind of coordination](https://arxiv.org/abs/2606.21740) beat the
model that had taught it, on planning puzzles, and stayed behind a stronger one. It had help from fixed rules, and
trained on eight large GPUs. Nothing was shown for coding. So training is a later option, and not a plan.

**What we do now** (the history itself was built on 21 December 2026): record every decision in full. That means the state
as shown, the options, the choice and who or what made it, the raw answer, the settings, the checks before and after, how
it ended and who confirmed that, and the cost. Failed runs are kept and marked. This has to be in place before the first
shadow run on a real project, because that history cannot be made again. Before any training we check that the terms of
the model that made the decisions allow it.

**Prediction:** plain rules make most decisions right. The mistakes are in telling "send it back" from "ask the owner".

**Bar:** no case in 59 where it goes on when it must ask or stop. More than 9 in 10 decisions right, on at least 100 from
at least 20 projects, which takes 96 of 100. No requirement left out in 59 instructions.

**What could be wrong while every check still passes?**

- The decision fits the state it was shown, and the state was wrong. Job 2 covers this.
- Asking the owner is always safe, so a model that always asks looks careful. We report needless questions, and they
  count as wrong decisions.
- The instruction names every requirement by id and changes what one of them says. Code compares the text too.
- Each decision is right, and together they go in circles. Single states cannot show that, so we add whole runs.
- The right decision for a wrong reason. We keep the reasons and read a sample.

## 5. Find what is missing

**Possible material, kept since 22 December 2026:** the three projects that [Qwen left unfinished](../experiments/2026-12-22-agent-alone/README.md). They are real, incomplete work with known hidden tests. They
have been seen: we read their results, and ran one of them by hand. So they can help to build this job, but cannot be its final test. They are never used to tune the verifier.

**Question:** if features are taken out of a finished project, how many does the proofreader notice, and how many false
gaps does it report?

Features are removed cleanly from public projects, with their tests and mentions, while the vision document stays.
Untouched projects are mixed in.

**From the literature:** none of the five papers covers this. We search for more before we start.

**Prediction:** it finds more than half of the features that the document names, and few that it only implies. More
than half of its reports on untouched projects are false.

**Bar:** more than 7 in 10 removed features found, and more than 7 in 10 of its reports true. Each is judged on at least
100, from at least 20 projects, which takes 78 of 100.

**What could be wrong while every check still passes?**

- The feature exists and nothing uses it, or it only looks finished. Removing features does not test this, so we add
  features that are present but disconnected or hollow.
- The removal left traces, and the proofreader found those and not the gap. We search for traces before a case is used.
- The model remembers the public project. We report projects of our own apart.
- A report is true and of no use. The share that the owner would act on is reported too.
- The vision document never mentions what is missing. That belongs to job 3.

## Order

1. "[Predict, then run](../experiments/2026-12-21-predict-then-run/README.md)" is done and not kept. Now the second
   solution.
2. The project record, because it is mostly plain code.
3. Understanding the brief.
4. Planning and instructing, then finding gaps.
5. The pilot of the main study, as soon as the verifier meets its bar.

The doubt tree and the tree of fixes are designed and have no place in this order yet. The second-solution test comes
first.

If a job misses its bar, we look for the cause, search for a method that addresses it, and test that next.
