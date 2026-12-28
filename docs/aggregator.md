# The aggregator: the best proven model for each job

**Status: a design, written on 24 December 2026 and amended the same day after the owner's answers and a review. The first parts are being built; each says so where it is described. Nothing was run for the design.** It used no graphics card, no money and no login. The frozen verifier, the sealed run and its prediction stay as they are.

The owner's decision: the tool drives whole builds. It finds every coding agent and model on the user's setup and picks one for each task by itself. **Output quality comes first.** This page says how, what has
to be measured before each part may act, and which older decisions it changes. It is written for any project, any model and any user.

- [The short answer](#the-short-answer)
- [1. Inventory](#1-inventory) · [2. Jobs](#2-jobs) · [3. Assignment](#3-assignment) · [4. After a failure](#4-after-a-failure) · [5. Two candidates](#5-two-candidates-on-hard-steps) · [6. Limits](#6-limits)
- [7. Cost modes](#7-cost-modes) · [8. Quality of life](#8-quality-of-life) · [Driving a whole build](driving-a-build.md), a page of its own
- [9. Experiments](#9-experiments-with-a-prediction-and-a-bar) · [10. Order](#10-order) · [11. Older decisions this changes](#11-older-decisions-this-changes) · [12. The owner's answers](#12-the-owners-answers)

## The short answer

1. **The baseline is hard to beat.** [RouteMatrix](https://arxiv.org/abs/2612.09311) tried 28 routers with real coding agents. Leaving the best model of a pool lost tasks, and the routers solved fewer than that model alone, at no lower cost.
   [ACRouter](https://arxiv.org/abs/2606.22902) reports a gain, 62.5% against 57.1%, but a newer single model then got 75% on the same tasks. So we expect "the best single model for everything" to win at first, and the tool starts there.
2. **"Not shown to differ" is not a tie.** With few results almost no two models can be told apart. If each such case were a tie, cost would decide nearly everything. A tie has to be proven like a win. Until then the model that has the job keeps it.
3. **The checking models are different.** A model that checks must pass a bar, and its trust ends when it changes. So it is chosen once for a build and never task by task.
4. **After a failure, a stronger model should start the step again,** from the last verified commit, with notes written by code. The best evidence we found says that carrying on from the failed attempt solves fewer tasks.
5. **Most of the plumbing can be built before the sealed score.** Whatever acts on the verifier's verdict has to wait, and so does every test that needs the card.

**The words used here.** A *worker* is an agent program, its version, a model and its settings, taken together, because the [same model does better or worse in another program](https://arxiv.org/abs/2609.32213).
A *fixed task* has a brief and hidden tests that no worker sees. *Proven* means with 95% confidence, as in our [other bars](research-plan.md#rules-for-all-five).

## 1. Inventory

### What `facilitator setup` finds today, and what it misses

| | Found today | Missed |
|---|---|---|
| Agents | Ten programs by name on the PATH, with their versions | **Only Claude and Codex run in our container.** The other eight are offered and then refused at the start. The version shown is the one on the computer, and the container uses its own |
| Local servers | Ollama, llama.cpp, LM Studio and vLLM at their usual ports, running servers on other ports, and any address that the owner names | **A build can only use Ollama.** The others are offered and then refused |
| Local models | Name, size and digest | The context size, whether it can call tools or think, how it was compressed, and how fast it is here. Model files on a disk that no server has loaded |
| Hardware | Nvidia cards and memory. Since 25 December a model that would [overload the machine](#hardware) is refused | Cards of other makers. How much context a server gives a model by itself, unless the model's settings say so |
| Cloud models | Three fixed names of one provider, if its key is in the environment | **The names are out of date,** and all other providers are missing. A key saved with `facilitator key` is not noticed. A cloud model chosen here is refused at the start, because paid models go through `--paid` |
| Plans that the user pays for | Nothing | Whether a program is signed in. We would only ask the program itself, and never read a login file |

So that list promised more than a build can use. **The first fix was one line for each entry: "a build can use it", or why not.**

**Built on 24 December 2026,** in [`setup.py`](../src/facilitator/core/setup.py) and [`providers.py`](../src/facilitator/core/providers.py): that line, with the same reasons that `facilitator start` refuses for; only usable entries in the menus; no cloud name fixed in the code;
the four providers below asked for their lists, with a kept copy if one does not answer; what Ollama says about context, compression and abilities; and the start checks before the first question. **Not built:** speed, privacy and licence for each entry, a test start of each agent in the container,
cards of other makers, and model files that no server has loaded.

### Asking the providers

If the project allows cloud models, setup asks each provider for its list, outside the container, with the key that the user stored for it. Asking sends no project data and uses no tokens. If the project does not allow cloud models, nothing is asked.

| Provider | Its list gives | Its list does not give |
|---|---|---|
| [Anthropic](https://platform.claude.com/docs/en/api/models/list) | Name, date, longest input and output, abilities, and whether it is being retired | The price |
| [OpenAI](https://developers.openai.com/api/reference/resources/models/methods/list) | Name, date, owner, and a date on which it ends | The price, the context size |
| [Google](https://ai.google.dev/api/models) | Name, longest input and output, whether it thinks | The price |
| [OpenRouter](https://openrouter.ai/docs/guides/overview/models) | Name, price, context size, abilities | Which provider will answer. That has to be fixed for each request |

- **Prices stay a table in our code,** each with its source and date, except where the list gives them. A model without a known price is refused, as today.
- **If a provider does not answer,** the last list is shown with its date. A model that is not in a fresh list is not used.
- **No fixed names in the code any more,** also not as a fallback: an old name that looks current is worse than none.

### What is kept for each entry

| Field | Where it comes from | If it is not known |
|---|---|---|
| Identity | Name, digest or dated name, agent and its version, settings | Never "proven" |
| Cost | The price table or the list. 0 for local models, with a note that power is not counted | Refused |
| Speed | Measured here on a fixed text: time to load, tokens a second | "Not measured", and it only counts in a proven tie |
| Context size | The server or the provider | The task is not given to it if it might not fit |
| Privacy | One of: this computer; the owner's own network; cloud that does not train on it; cloud that may; not known | Treated as "may train on it" |
| Runs in our container | Tested by a start with a scripted model, not taken from a table | Not offered |
| Licence or terms | A link, with the date on which we read it | Shown as "not checked" |

**More agents need a new container image.** The present one is part of the frozen setup, so a new one gets another name and the old one is not rebuilt.

## 2. Jobs

A model is measured for each job apart. "Smallest test" is the smallest one that can say anything, and it is mostly a "no". Every test uses fixed tasks outside of any project.

| Job | How we measure a model | Smallest test that says something | What it can show |
|---|---|---|---|
| **Planning** | Is the next decision right, and does the instruction name all that applies? ([bar](research-plan.md#4-plan-and-instruct)) For the split into steps: code checks that each signed requirement is in exactly one step and can be tested | 59 states where it must ask or stop | No wrong "go on" in 59 proves under 1 in 20. Whether a plan is *good* only shows in whole builds, so it stays unproven for long |
| **Coding** | The share of fixed tasks that pass all hidden tests. Beside it: how often it says "complete" about wrong work | **30 tasks, the same for both models** | Only a large gap: 20 points are noticed in about half of such tests. [More below](#how-many-results-it-takes) |
| **Writing checks** | The [four limits](../README.md#roadmap) on work that is known to be right or wrong, then a sealed set | 20 wrong and 20 right pieces | A clear fail. A pass needs a sealed set with at least 59 wrong pieces and no miss, or 93 with one |
| **Reviewing** | On the same pieces: what it finds that the checks missed, and its false alarms. It gives notes and decides nothing | The pieces that the checks called "done" and that are wrong | Very little at first. The checks missed 1 of 81 as published, and [8 of 89](incidents/ANSWER-KEY-wrong-work-counted-as-right.md) with our answer key corrected, so there is little to find. It needs pieces that were chosen because the checks missed them |
| **Finding gaps** | Features taken out of finished projects: how many it notices, and how many of its reports are true ([bar](research-plan.md#5-find-what-is-missing)) | 20 gaps from at least 10 projects | 10 or fewer found shows that it is below 7 in 10. A pass takes 78 of 100 |

- **Understanding the brief** is a sixth job for a model. It has a [bar of its own](research-plan.md#3-understand-the-brief) and nothing here changes it. Keeping track of the project is plain code and needs no model.
- **None of these jobs has a model that is proven today.** One setup seemed to meet the limits for writing checks on our own small tasks. That is [in doubt](incidents/ANSWER-KEY-wrong-work-counted-as-right.md).

## 3. Assignment

### What counts as evidence

- **Only results that the building model could not influence:** hidden tests of fixed tasks, older tests that the owner or an earlier step wrote, examples that the owner approved, and later the verdicts of a verifier that has passed its bar.
- **Never:** what the model says about its work, tests that it wrote itself, or another model's opinion.
- **Public benchmarks only set the starting order.** They sit in a table with source and date. They use other agents and tasks, and a model may have seen them.
- **Results of real builds can count against a model, and never for it.** Hard steps go to strong models, so the shares cannot be compared. If a model does badly in real builds, it is tested again on fixed tasks.

### Quality is more than passing the checks

Added on 24 December 2026, after a review found this gap. Two versions can both pass every check, and one can still be the better work. Passing stays first: nothing below can make failed work count. The measures are for telling
passing work apart, and for the standing of a model. **None of them is used until it has shown that it predicts something,** in [experiment 7](#9-experiments-with-a-prediction-and-a-bar).

| What | How it is measured | Who could bend it |
|---|---|---|
| **It can be built on** | On fixed tasks of several steps, a standard agent builds the next steps on top of the work. The measure is how often those steps then pass their hidden tests, and how much work they took | Nobody who built it: the later steps are hidden from the builder. This is the measure that we trust most, because it is a result and not an opinion |
| **Odd cases** | Code makes inputs that no check tried: empty, very large, at each boundary that the step names, and at random. Where two passing versions differ, the case is settled as today: by second solutions that agree, or by the owner's answer to one short question. Also counted: crashes that nobody asked for | Not the builder. The inputs are made after the work is frozen |
| **No unneeded changes** | Plain code on the difference to the last commit: files touched that no requirement names and no check runs; changed lines that no check and no trial ever ran; code or tests removed; lines that changed only in spacing | The builder writes the change, but cannot change what our checks run |
| **Simplicity** | Plain code: lines added for the step, the deepest nesting and longest function added, new lines that repeat old ones, new dependencies | **The builder can bend this,** by writing short and dense code. So it is never the only measure, and never one number |
| **Readability** | A reader who did not build it compares two versions, without knowing which model made which, in both orders. That is the owner on a sample, or a model of another maker | A model's taste is not a measurement. It counts only after its choices have been compared with the owner's on at least 59 pairs, and agree in more than 7 of 10 |
| **It holds** | In real builds: how often a later full pass finds the step broken, and how often it is undone | Nobody, but it comes late and is rare |

**How they are used.**

- **Between two passing candidates on one step:** first the one with fewer odd cases settled against it, then the one with fewer unneeded changes, then the holder's. Simplicity and readability are only shown.
- **For the standing of a model:** the share of fixed tasks that pass comes first. If two models are proven tied there, "it can be built on" and the odd cases decide before cost does, each by the same rule for better, tied and not known.
- **A model is never told its numbers,** and the page that explains a choice shows them to the owner.

**What stays open:** nothing here measures whether the design of the code is good in a way that only shows after months. And every measure that a builder knows of can be aimed at. That is why the one we rest on is whether later work succeeds.

### The rule, in plain code

For each job there is one model that has it, the *holder*. At first that is the strongest all-rounder: the first in the starting order that the project's limits allow and that can do the job.

```text
choose(job, project):
    allowed = entries that the mode, the privacy setting, the money left and the context size permit
    if the job checks work:
        return the setup chosen when this build began       # never changed during a build
    holder = the holder of this job, if it is allowed
             else the allowed entry with the best standing
    return holder, with the evidence for it                 # also "no evidence, first in the starting order"

after a test on fixed tasks:
    mark = the best model ever proven for this job           # kept with its results, also when it is gone
    if the new model is proven better than the mark:         it becomes the holder and the new mark
    else if it is proven better than the holder:             it becomes the holder; the mark stays
    else if it is proven to be tied with the MARK:           the cheaper of it and the holder, then the faster
    else:                                                    nothing changes
```

**Ties must not add up.** Added on 24 December 2026, after a review. If B replaced A within 5 points, and C then replaced B within 5 points, C could be almost 10 points behind A, and after three swaps almost 15.
So a tie is always proven against **the mark**, the best model ever proven for the job, and never against whoever holds the job now. However many swaps follow, the holder is proven to be within 5 points of the best one that we ever measured.

- The mark's results on each fixed task are kept. So a later model can be compared with it on the same tasks, even if the mark is no longer offered or allowed.
- If the fixed tasks have changed since, there is nothing to compare with. That is "not known", and the holder keeps the job.
- Before any model was proven better, the mark is the first holder.

A model that can call no tools, has too little context or fails to start is not a candidate. **Between two models without results, only the starting order decides,** and the record says so.

**Kinds of task.** At first there is one kind for each job. "Coding" is split, for example into new code and changes to old code, only after the split is shown to help on fixed tasks that were not used to find it. Each split halves the evidence,
and in RouteMatrix the routers learned how often to use a model, not which task needs it.

### Better, tied or not known

Both models do the same tasks. Only tasks count where one is right and the other is wrong.

| Result | Meaning | Who gets the job |
|---|---|---|
| **Better** | An exact test on those tasks gives less than 5% for luck. The 5% are shared among all models that are tested against the same holder: with five, each has 1% | The better one |
| **Tied** | The whole 90% range of the difference **to the mark** lies within 5 points either way | The cheaper, then the faster |
| **Not known** | Everything else | **The holder. Cost plays no part** |

### How many results it takes

**The assumption, stated on 24 December 2026 after a review:** what matters is on how many tasks two models disagree, one right and the other wrong. The first version of this table took 1 task in 5 for some rows and up to 3 in 10 for others, without saying so.
Two models that each get 6 of 10 right, independently, disagree on about half of the tasks. **So "2 in 5" is the likelier column for models of similar strength,** and "1 in 5" fits models that mostly fail on the same tasks.

Tasks needed to notice a true gap in 8 of 10 tests. "Five models" means that five are tested against the same holder and share the 5%:

| True gap | Disagree on 1 in 5 | Disagree on 2 in 5 | Five models, 1 in 5 | Five models, 2 in 5 |
|---|---|---|---|---|
| 20 points | 40 | 70 | 50 | 105 |
| 15 points | 65 | 125 | 90 | 190 |
| 10 points | 140 | 265 | 210 | 415 |
| 5 points | 530 | 1,030 | 830 | 1,645 |
| **To prove a tie within 5 points** | **about 690** | **about 1,370** | | |
| To prove a tie within 10 points | about 170 | about 345 | | |

- **What 50 shared tasks can show,** if the models disagree on 2 in 5: a gap of 30 points nearly always, one of 20 points in 7 of 10 tests, one of 10 points in 1 of 4.
- **What 150 can show:** a gap of 15 points, and one of 10 points in about half of the tests. Gaps under 10 points stay "not known" for a long time, and ties are out of reach.
- **The least that can replace a holder** is 5 tasks that only the new model gets right and none that only the old one does. With 1 the other way it takes 7, and with 2 it takes 9. That holds whatever the models are.
- **So the plan is 50 or 60 tasks first, then 150.** The first look can end a test early only against the new model. The decision falls once, on a number that was fixed ahead. Looking after each of 100 tasks would crown an equal model in about 1 of 10 tests, not 1 of 20.
- **The best raw score is not used.** Of five equal models that get 60% right, the luckiest looks like 72% after 20 tasks.
- **In practice nothing ties.** Cost will hardly ever decide between two models, and that is what the owner asked for. It also means that the tool will rarely move away from its first all-rounder, and only for large gaps.

### Trying other models without harm to a real build

1. **Fixed tasks, while the computer is idle.** This is the only way to become a holder.
2. **Finished steps, done again in a copy.** A new model gets the step as it was, and its work is judged and thrown away. This shows whether the fixed tasks resemble the project. It never enters the build.
3. **Never as a trial inside a real build.** The older design let the router [sometimes pick another agent](design.md#outer-loop-mechanisms) to learn from it. That would lower the quality of real work, so it is dropped.

Trying a paid model costs money. **The owner's answer: none yet.** After the sealed score we propose a first test with 50 shared tasks and a fixed highest price. As a rough guess from our one build, about $0.25 for a tiny step, that is about $13 for a model of that price.

### New and changed models

- **What counts as new:** another digest, dated name, compression, setting, prompt or agent version. This is the [rule for scorecards](decisions.md) already. A new model starts without results and does not inherit any.
- **Found** at setup and at the start of each build. Then it waits for idle time, and it is not used on real work before it has won.
- **If the old version is gone,** nothing proven is left. The next-best allowed model takes over, and the record says why.
- **A provider can change a model under the same name,** and we cannot see that. A few fixed questions are asked again now and then. A change in the answers starts a new test. No change proves nothing, and the page that explains a choice says so.

### A new model while the money for tests is 0

Added on 24 December 2026, after a review. A new model has to win a test before it is used, and a cloud model cannot be tested without money. So with a test budget of 0, a better model could come out and the tool would never use it. The tool must not hide that, and it must not solve it by switching on its own.

**The starting order: who, how often, from what.**

- **Who:** the maintainers of this tool. It is a dated table in the repository, and it reaches a user with a release. The tool never rewrites it from the internet by itself.
- **How often:** with every release, and at least once a month while the project is kept up. Each row has the date on which it was last checked. A row older than 90 days is shown as old.
- **From what:** public results for agents that write code, with the agent and the date named. A model moves up only if two sources that do not depend on each other agree, and neither is its own maker. A maker's own numbers move nothing.
  The sources and the exact rule are written into the table's header before the first update. As everywhere here, such results only order models that we have not measured.
- **For local models** the same table holds, and they can be tested in idle time without money.

**When a promising model appears,** the tool tells the owner and lets them decide. Promising means: a provider's list names a model that the table places above the holder of a job, or one that the table does not know at all.

- The tool says so at setup, in the summary after a run, and with a notice of fixed words: "A newer model is available."
- It shows the model's name and price, the table's sources and dates, and what a test would cost at most.
- **The owner chooses one of three,** and the choice is an entry in the history: test it, with a sum set for that; use it without a test, which is recorded as "chosen by the owner, no evidence of ours"; or leave it.
- **The tool never switches by itself,** and it never spends on a test that the owner did not allow.
- With a budget of 0, every setup and summary also says how many listed models are untested for that reason, so that "the best proven one" is never read as "the best one".

### The checking models

- One setup for a whole build, because [any change starts its count of trust again](two-shapes.md#shadow-mode-comes-first). Another one can only come in between two builds.
- To act, a setup has to pass a **sealed set of its own that was never used**. Ours has 150 tasks and is used once. So "the best checker" cannot be found by trying many. We compare them on open tasks and take one to a sealed set.
- The builder and the checker may share blind spots. We [saw two model families write the same wrong checks](discoveries/SHARED-MISTAKES-two-model-families-wrote-the-same-wrong-checks.md). If both jobs would go to the same model, that is shown, and it is a separate group in the test.

### Always show why

Each choice becomes one entry in the project's history, which already has a [form for it](../src/facilitator/core/history.py): state, options, choice, who chose, reasons. New are:

- the job, the model with its version, and the agent;
- the evidence: which fixed tasks, how many, the result and its range, or "no results, first in the starting order";
- who else was allowed, and why each of the others was not;
- what it cost: money, tokens and time, with the part that is only an upper limit shown apart.

## 4. After a failure

### What was decided on 21 December, and what really conflicts

The [decision](two-shapes.md) was one long session for the whole build, because a new worker for each step loses its memory. It already lets a stuck session be restarted from the last verified commit, and the design's
[ladder](design.md#recovery-ladder) names a "stronger worker" as a later rung. So **a change after a failure fits. A new model for each step does not.** With one kind of coding task, all steps have the same holder, and the long session stays.

| | One session for the whole build | A new session, or another model |
|---|---|---|
| Memory of the build | Kept, and it may drift | Lost, except for what code writes down |
| After a mistake | It defends or repeats its own idea | It starts without that idea |
| Another model | Not possible | Possible |
| Cost | Reads less again | Reads the project again |
| Built today | Yes | A restart with the same model, once for a step |

**What others measured.** [The Handoff Tax](https://arxiv.org/abs/2608.24358) moved real coding tasks from a weaker to a stronger model, 500 tasks in each setting, one run each. Share of tasks solved:

| | Claude models | GPT models |
|---|---|---|
| Weaker model alone | 60.7% | 58.7% |
| The stronger one takes over with the whole conversation | 69.2% | 67.5% |
| It takes over the files, without the conversation | 72.4% | 79.7% |
| **It starts again from the beginning** | **79.2%** | **83.7%** |

With the Claude models, starting again also cost less than a takeover with the conversation. [Another study](https://arxiv.org/abs/2606.02875) found that notes save a successor 20% to 59% of its actions, with a smaller and mixed effect on success.
[A third](https://arxiv.org/abs/2610.35959) agrees that weak to strong rarely pays, and strong to weak can. In all of them the switch came in the middle of a task. We found no test of a switch after a failed check.

### Proposal

1. The first "not done" goes back into the same session, as today.
2. If the step fails again, that session ends. **The next-best allowed model starts the step anew from the last verified commit.**
3. It then stays for the rest of the build, as the owner decided. Going back would be a second loss of memory. In the balanced mode it hands back at the next verified commit, because there the strong model is the exception.
4. If no allowed model is left, or the money does not suffice, the owner is asked.

**Which failure counts.** "Unproven" never leads to a change of model, and a single "not done" does not either. In our [first real build](../experiments/2026-12-22-watched-build/README.md) all four steps were right, three were left unproven and one was first
called "not done". A tool that switched on that would have thrown away right work. A provider that does not answer, a server fault, a limit or a sleeping computer is **our fault or nobody's**: the same model goes on later, or the next one takes over, and nothing is counted against the first.

**What the new agent is given,** all written by code from our records and never by the old agent:

- the step with its requirements and examples, the charter, and the owner's answers that apply;
- the project at the last verified commit, and one line for each finished step;
- which requirements failed, with an input that shows it, and **never the code of the check**;
- the commands that ran and failed, and which files were changed;
- that an attempt failed. Its changes lie in a separate folder that it may read. Whether that helps or misleads is part of the test.

**How we would measure it:** [experiments 2 and 3](#9-experiments-with-a-prediction-and-a-bar).

## 5. Two candidates on hard steps

The design [excludes several workers on one step](design.md#non-goals-for-version-1). The owner now wants two on hard or risky steps, with the checks choosing.

**What it costs.** The checks are written from the step's text, without seeing the work. So both candidates can share them.

| | One candidate | Two candidates |
|---|---|---|
| Agent | 1 | 2, and more if the second is dearer |
| Writing the checks, in our first build 12 to 28 minutes a step | 1 | 1 to choose, **and 1 more to prove the winner** |
| Running the checks, about 1 minute | 1 | 3 |
| Graphics card | One model at a time | Local models take turns, so nothing gets faster |

So on local hardware it doubles the time of a step, mostly through the second set of checks. That set is needed: the better of two may only fit the checks that chose it. If fresh checks fail the winner, the step is not done.

**When it is worth it.** It helps only if one candidate is right where the other is wrong, and the checks can tell.

- **The first part can be large.** In [one study](https://arxiv.org/abs/2605.14163), one attempt solved 67% of the tasks, one of eight was right on 79%, and choosing got 76%.
- **The second part can make it worse.** In [another](https://arxiv.org/abs/2609.09133), weak tests lowered an agent from 61.2% to 57.3%, and strong ones raised it to 65.3%.
- **Two models or the same one twice?** The second try alone brings some of the gain, so this is always the comparison.

**Which steps are hard or risky, by plain code:** the step touches an area that the charter marks, changes older tests or many files, a step of this kind has failed in this build, or the owner marked it. A model's opinion of the difficulty is not used.

**The rules:** both start from the same commit in separate containers and know nothing of each other. If only one passes, it wins. If both pass, the holder's work is kept. **If none passes, neither is taken,** and the step goes on as a failure. The other work is kept for the record and
never mixed in. Older tests and the charter count before any other check.

**Not before the sealed score,** because the checks do the choosing.

## 6. Limits

### Money

- One limit for the project over all paid models, jobs and tests. Today there is one paid model for one build. The [present method](../src/facilitator/workspace/spending.py) stays: before each request, the most it can cost is set aside, or it is not sent.
- **The limit is never raised by the tool or by starting again.** Only the owner can set a new one, with a new signed decision. The old limit and what was spent under it stay in the record.
- Before a step starts, the money has to cover it by the estimate, with enough left to check it. Otherwise the tool asks, and does not stop halfway.
- We cannot see the account. Our count was $1.99 where the provider's was $1.12, because a cut-off request keeps its highest possible cost. That errs on the safe side and has to be [shown](https://github.com/mmccarney370/agent-facilitator/issues/39).

### Hardware

- One local model on the card at a time. The plan puts tasks for the same model together, because each change costs a load from disk.
- A model that does not fit is not chosen on its rank alone. If it is so slow that a step would not end within the time limit, it is not a candidate.
- Checking is the bottleneck today, not the agent. A faster agent saves seconds.
- **No model may overload the machine.** Built on 25 December 2026, after the owner asked for it. Setup doesn't offer a model that needs more than the card and half of the memory together, so the other half stays for the owner's
  own work. A build also doesn't start if too little is free at that moment.
  - **What it needs is worked out with its context:** the file, what each layer keeps for each token, and 1 GiB to work in. The check writer counts with the context that we ask for. For the agent's model, the server decides, and it only says
    so if the model's own settings name a number. Otherwise we count the longest context that the model can take.
  - **If a model doesn't say enough about itself, it is refused,** and the list says why.
  - If the checks and the agent use two models, they count together, because a server may keep both loaded.
  - Compared with two real cases on one card, both with 65,536 tokens: `gemma4:12b` took 9.5 GiB, and we work out 10.4. `qwen3.5:9b` took 8.2 GiB, and we work out 9.1. Their files alone are 7.5 and 6.1. A model that is larger than the card has not been compared.
  - Not known: whether the server was told to answer several requests at once. Each one then takes a context of its own.

**Settings for each device.** *Asked for by the owner on 25 December 2026. A design, not built.* The tool should find the models, choose the best one for each job and set it up for the device that it runs on. Finding is built, and the rule for
choosing is [above](#the-rule-in-plain-code). The settings are still the same everywhere: 32,768 tokens of context, with thinking, one answer.

1. **Read the device:** its card, its memory, and what is free. Built, for Nvidia cards only.
2. **Work out what fits:** for each model, the settings that a job needs and that this device can carry. The context follows from the longest task of the job, and not from the most that the model can do.
3. **Measure it briefly:** how fast it is here, how much of it is really on the card, and how much memory stays free. A setting that is too slow for the time limit of a step is out.
4. **Prove it on fixed tasks.** A model with other settings counts as [another model](#new-and-changed-models), so it needs results of its own. Without them it stays in shadow mode, as today.
5. **Choose by quality.** Speed only decides between two that are proven to be tied.
6. **Do it again if the device changes,** such as a new card. Never in the middle of a build.

Steps 2 and 3 load models, so they come after the sealed score. The tool only looks at models that a server on this machine offers. It doesn't search disks or load files by itself.

**Models on another drive.** *Asked for by the owner on 25 December 2026. A design, not built.* The tool finds model files in folders that the owner names, and nowhere else.

| | Rule |
|---|---|
| **Allowed folders** | None at first. The owner names each one in setup, for this computer. We keep its path together with the drive's own number, so another drive at the same place isn't taken for it. Links that lead out of the folder aren't followed |
| **Looking** | Only names, sizes, dates and the first part of each file, where it says its kind, layers, compression and longest context. That is enough for the memory limit above. Nothing is started, copied, moved, renamed or written there |
| **Which file it is** | Name, size, date and a fingerprint of that first part. A fingerprint of the whole file is made once, when a model is chosen, because results only count for exactly that file |
| **Using one** | Our present server, Ollama, copies a file into its own store. That needs as much space again on the laptop's disk, so it would only happen after a yes from the owner, with the size shown. A server that opens the file where it is needs no copy, but a build can't use one yet. **That comes first,** or large models stay on the drive unused |
| **Asleep or slow** | A drive may need seconds to wake up and minutes to read a model. That time doesn't count against a step |

**If the drive is unplugged during a build:**

1. Before a build starts, and before each step, code checks that the drive and the file are there and unchanged.
2. If they are gone, the build pauses, as it does when a server stops. The owner gets a notice that names the drive. The clocks stand still.
3. An answer that was being written is thrown away and asked for again. It never counts as a fault of the agent, and nothing is judged with half of an answer.
4. **No other model takes over by itself,** local or paid. That would change what the results stand for. The owner can choose one, and then it counts as a new model.
5. When the same drive is back, with the same file, the build goes on where it stopped. A changed file is a new model without results.

To try before it is built: what the server really does when the file disappears while it is loaded. It may go on from the card, or crash. That needs a small model on a stick, and not the owner's drive.

### Privacy

- Each project says where its files may go: this computer only; also cloud that does not train on them; also cloud that may. The middle one is never read as the last one.
- The first project to use a provider asks the owner for that provider by name. The [search for secrets](api-key.md) runs before anything is copied, as today.
- **Fixed tasks that are still sealed never go to a cloud model.** Used ones may, and then they count as seen by that provider.

### Using a plan's login in a tool like this

Read on 24 December 2026. **This is our reading and no legal advice.** Terms change, so the tool would keep the date and the link.

| Provider | What the terms say | What we do |
|---|---|---|
| [Anthropic](https://code.claude.com/docs/en/legal-and-compliance) | Developers of products "should use API key authentication", including those with the Agent SDK. They may not offer Claude.ai login, send requests through a plan "on behalf of their users", or "collect, store, or intermediate" its logins. A user may sign in to the unmodified Claude Code | **No plan login.** We start Claude through the Agent SDK, and our proxy would stand between the login and the provider. Only a written answer from Anthropic would change this |
| [OpenAI](https://developers.openai.com/codex/auth) | "Use API key authentication for programmatic Codex CLI workflows." A plan's login on trusted runners is described as an advanced way | API key. The plan is a question for later. We would not copy its login |
| [Google](https://github.com/google-gemini/gemini-cli/blob/main/docs/resources/tos-privacy.md) | Using the services behind Gemini CLI with other software through its login is "a violation" and can end the account | **Never.** API key only |
| All others | Not read | Refused until somebody has read them |

So for now a plan is shown as "you have this, and the tool does not use it", with the reason. The owner's own order for a paid agent (credits, then the plan, then paid use) stays, and its second place is empty until this is settled. **The owner will ask Anthropic and OpenAI in writing.** Until one of them answers yes, nothing changes.

## 7. Cost modes

One setting for each project. It answers the owner's two questions, "may cloud models be used?" and "how much may it cost?", in one go: the two modes that can cost money ask for the limit, and all others are off.

| Mode | What it picks | After a failure | May cost money |
|---|---|---|---|
| **Free only** | The best measured free model for each task | The next free one, then the owner. Never a paid one | Never |
| **Balanced** | A free one on easy steps, if it is proven close enough. Hard and risky steps always go to the best model | The best allowed one | Up to the limit |
| **Best quality** | The best measured one, free or paid | The next best | Up to the limit |

- **The balanced mode, as the owner decided:** a free model may do a step only if both hold. The step is easy, which means that none of the [fixed rules for hard or risky steps](#5-two-candidates-on-hard-steps) applies. And on easy fixed tasks, the free model is proven to be less than 10 points behind the best allowed model.
  "More than half right" is not enough, and was dropped.
- **Quality first and a balanced mode pull in different directions.** The rules of part 3 hold in full only under "best quality". "Balanced" is the owner's choice to give up a little quality on easy steps for money, and the tool says so.
- **How often the balanced mode could really use a free model: at first never, and the tool says that openly.** The reasons:
  - The proof needs the free model and the best paid one on the same easy tasks. If the two are truly equal, that takes about 60 tasks where they disagree on 1 in 10, 125 at 1 in 5, and 250 at 2 in 5. If the free one is truly 5 points behind, it takes four times as many.
  - After the sealed score we will have two local agents on 150 small tasks, and no paid model on any of them. The owner has allowed no money for tests yet. So the earliest proof is after a first paid test, and 50 tasks will not be enough for it.
  - What we have seen so far points the other way. Our free agent got 31 of 64 small pieces right, and 11.4% of the tests of three large projects. A paid one got four small steps of four right. That is no comparison, but it gives no reason to expect "less than 10 points behind" on this hardware.
  - **So until it is proven, the balanced mode does what "best quality" does, and it says:** "No free model is proven close enough to the best one, so paid models do every step." With a stronger local model, or on a computer with more memory, that can change, and only a test can show it.
- **If "free only" is not enough,** the tool says: "No free model could do this step. It is not finished." It then offers to change the step, to do it by hand, or to change the mode. The step is never committed as done.

### What "free" means

**Free: the request cannot lead to a bill, whatever happens.** Three kinds are kept apart, each with its own switch:

| Kind | In "free only" | Its price |
|---|---|---|
| **Local models** on this computer or one that the owner named | On | Power and time. Not counted, but said |
| **Free cloud tiers** | **Off, until the owner allows this provider for this project** | Often the code itself. Google [uses content from its unpaid service](https://ai.google.dev/gemini-api/terms#unpaid-services) to improve products, people may read it, and it says not to send anything confidential. On OpenRouter it [depends on the provider](https://openrouter.ai/docs/guides/privacy/provider-logging) |
| **Plans already paid for** | **Off.** They are "already paid", not free | Usage limits that the owner needs for other work, and the [terms above](#using-a-plans-login-in-a-tool-like-this) |

A free cloud model is only used if the provider's own list says that this exact model costs 0. A key with billing behind it can turn from free to paid without a word when the quota ends. **Where the tool cannot rule that out, the entry counts as paid.**

### Where it is enforced

- **In the proxy, outside the container.** It is the only way out, and it already holds the key, fixes the model's name and the limit. It would also get the list of what this project's mode allows, and refuse all else.
- **The mode is in the tool's own folder,** which the container never sees, and each change is an entry in the history. It is read again before each request.
- **Three locks that do not rely on each other:** the choice leaves the entry out, the proxy refuses it, and in "free only" no paid key is even loaded.
- **Tests:** a scripted agent asks for a paid model by name, by another name, and after a failure. Nothing may go out. The same for a free model whose price changes during a build.

**Built on 24 December 2026, for "free only":** [`modes.py`](../src/facilitator/core/modes.py), the proxy's own lock in [`credential_proxy.py`](../src/facilitator/workspace/credential_proxy.py), and tests in [`test_modes.py`](../tests/test_modes.py) that fail if any one lock is taken out.

- **The choice:** `facilitator start` refuses a paid model before its first question, also one that was allowed for the build earlier.
- **The proxy:** it does not start unless the server is on this machine, one local model is named, there is no spending limit and no key. It asks the same again at each request, and passes on nothing that names another model.
- **The key:** a free build never reads the stored key, and hands the container only a placeholder.
- **After a failure** nothing switches to a paid model. The build ends with "N of M steps are not proven, so they are not finished", and `facilitator status` repeats it.
- **Whatever is missing, unknown or half allowed in the saved choice counts as free only.**

**Closed after a review on 24 December 2026:**

- **The mode is read again before each request.** A change to free only holds at once, and ends a paid run. A change to a looser mode holds from the next start. A paid run that has once seen free only stays blocked until the next start, even if the mode is switched back at once.
- **Each change of the mode is an entry in the history:** old, new, the time, and by whom. A change that was not made with `facilitator setup` is recorded as "not known" and said at the next start.
- **The local model is asked about again during a build,** at most a minute apart: the same digest, and no remote host. The proxy also cuts off a reply that names a remote host or model, and then passes nothing more on.
- **Closed after a review on 25 December 2026:** a request that arrives while the model is being asked about waits for that answer; two at once both got through before. And a reply is judged only by the fields that the server itself sets: the model's name and Ollama's `remote_host` and `remote_model`. What the model writes, such as a tool call with those words, is never looked at. For that a reply is held back until it has been read, a stream line by line and any other reply whole. What is held back has limits: 64 MiB, 10 minutes for one line of a stream, and 30 minutes for a reply that is not streamed. A server that sends nothing at all is given up after 10 minutes. At a limit only that reply is cut off: nothing is closed, the agent's turn is asked again and not counted, and after three such replies in a row the build ends with the server named as the reason.
- **A server that does not answer clearly is refused.** An error, a timeout, a redirect, an answer that is not Ollama's, or a model without a size no longer count as "fine". A review found that a 503 let a remote model pass.
- **The model that writes the checks has the same guard.** Our own code asks it, around the proxy: this machine only, one model, no redirect, and no reply that names a remote host or model.
- **Setup says if Ollama's own cloud is turned on,** and never changes that setting.
- **No test can read the owner's key or reach another machine.** A review found a test that ran setup with cloud models allowed and no stand-in, so a stored key would have gone to its provider. [`conftest.py`](../tests/conftest.py) now points every test at an empty folder for the key and refuses each connection and each name lookup beyond this machine; [`test_guard.py`](../tests/test_guard.py) tries both. Programs that a test starts are not covered by the connection guard.
- **Approvals, judgements and the choices of setup need a real terminal.** Input from a pipe or another program is refused. That stops accidents. It does not stop a program that pretends to be a terminal.

**Not built:** the other two modes still mean "the one paid model that you name does every step", and say so. A free cloud tier and a plan's login are not used at all.

### The default for a new user

**"Free only", with local models alone, is preselected, as the owner decided. At the first start all three modes are shown side by side, with what each costs and what is known about its quality.** At that point the user has allowed nothing. Any other preselection could send their code away or cost money because somebody did not read a question. A disappointing first result can be repaired, and those cannot.

This costs quality, and setup has to say it at once. Our free agent got [31 of 64](../experiments/2026-12-21-second-solution/README.md) pieces of small work right, and [11.4% of the tests](../experiments/2026-12-22-agent-alone/README.md) of three large projects. So setup shows the three modes side by side
with what is known about each. Where nothing is measured it says "not known", and never a guess. **As soon as cloud models and a limit are allowed, "best quality" is suggested.**

## 8. Quality of life

Work: **small** is one command or file with its tests; **medium** touches several parts; **large** needs a new part and an experiment. "Before" means before the sealed score. In order of value for a new user against the work:

| | Feature | What exists | Work | Before the score? |
|---|---|---|---|---|
| 1 | **Notices** when the tool needs the owner, ends or is stuck | Nothing in the tool. In our first build an hour was lost because nobody noticed a question | Small | **Yes** |
| 2 | **A summary after each run:** built, proven, in doubt, cost | All of it is in the record, and `status` shows a part | Small | **Yes** |
| 3 | **Quiet mode** that gives the computer back | [Works in our experiments](../experiments/2026-12-22-sealed-set/hours.py), not in the tool. A build does not give way today | Medium | **Yes** |
| 4 | **Set hours** for heavy work | The same script, with fixed hours | Small, after 3 | **Yes** |
| 5 | **"Why?"** for each choice and verdict | The record holds the reasons. No command shows them | Small | **Yes,** for what is recorded today |
| 6 | **Pause and resume,** also after a restart | `stop` and `start` go on from the last commit, or with the check of work that was finished. Unfinished work and what was written for a check are lost | Medium | **Partly.** Finished work is kept since 26 December. Keeping the checks that a model wrote waits, because it can change a verdict |
| 7 | **Questions in one batch,** each with a suggested answer | `start` asks all open questions of the last stop, one after the other. No suggestions | Medium | **Yes** |
| 8 | **Undo** to any verified step | Each step is a commit, and the record knows undone steps. No command | Medium | **Yes** |
| 9 | **An estimate** for each mode before a build | Times and costs of one small build | Medium, then data | **Partly.** Time and cost as a wide range. Quality has to say "not known" |

**The first three to build: notices, the summary and quiet mode.** The first two are small and would have saved the lost hour. The third matters most to somebody who runs this on the computer that they work on, since checking a step held the card for 12 to 29 minutes.

**Built on 24 December 2026: the notices and the summary,** in [`notices.py`](../src/facilitator/core/notices.py), [`build.py`](../src/facilitator/core/build.py) and [`test_notices.py`](../tests/test_notices.py).

- **Notices:** a desktop notice when a question starts to wait, and when a run ends, is stuck or was stopped by something other than the owner. The function that sends one takes a kind and no text, so nothing of a project can get into it. `facilitator start --no-notices` turns them off.
- **The summary** after each run and in `facilitator status`: built, judged, checks passed, proven, in doubt, waiting, time and cost. "Proven" needs both the verifier's checks and the owner's own "right".
- **Hidden verdicts:** a new command, `facilitator judge`, shows each built step and asks "right, wrong or unsure". Only then is the verifier's verdict shown. Until then `status` and the summary give the number of steps that wait, and nothing that would give a verdict away. Enter and "yes" are not judgements. A judgement cannot be changed after the verdict was seen.
- **Reminders,** added after a review: while a question waits, one after 10 minutes, one after 30, and then one each hour until the owner has answered. `facilitator start --no-reminders-between 22-7` sets hours without reminders, and is kept with the project. One that fell into those hours comes once when they end.
- **Not built:** a message to a phone, which stays off until the owner turns it on; and the summary does not yet say which checks protect a step. `judge` shows the command for the step's changes and does not show the changes themselves.

**Built on 24 December 2026, and experimental: quiet mode,** `facilitator start --quiet`, in [`quiet.py`](../src/facilitator/core/quiet.py) and [`pause.py`](../src/facilitator/pause.py), tested with made-up load in [`test_quiet.py`](../tests/test_quiet.py).

- **It only looks, and only holds the tool's own work.** It stops no other program and changes no setting.
- **The gate is asked before every single request to a model,** by the agent and by the model that writes the checks, and before every run of checks.
- **How long until the computer is free.** A request to a local model that is still out 3 minutes into a pause is taken back and asked again later; for the model that writes the checks that is 1 minute. So the models are quiet after 3 minutes at most.
  A command that the agent has already started in its container may run for 10 minutes into a pause. Then the container is frozen, and it goes on where it was when the build goes on. Nothing is ended, so it cannot count against the agent. The agent's own timer for that command keeps running, so the agent may see its command time out and run it again.
  Only a run of checks that is under way is not cut off. It has 10 seconds for each check.
- **It frees the graphics memory in a pause,** but only of a model that this build loaded itself and that nobody else used during half a minute of watching. If it cannot be sure, the model stays loaded and it says why.
  It cannot know that no other program will want that model later. A wrong guess costs that program one loading of the model.
- **A pause counts against nobody.** The agent's turn, the step, the day and the project are measured with a clock that stands still in a pause.
  **A long pause may make an agent give up a request, Codex above all;** for Claude that time was raised. A turn that ends with an error after a pause is asked again and is not counted as the agent's failure.
- **It goes on only after a calm stretch:** plugged in, nobody else on the card, and the processors calm for 5 minutes at night and 15 by day.
- **Its own load is not other work.** The processor time of the tool, its containers and its model server while it answers us is taken off before the processors are judged. For containers that works on Linux with cgroups of version 2; elsewhere they count as other work.
- **After three pauses in a row soon after going on, it stays paused,** sends a notice and waits for `facilitator resume`. It does not end the build.
- **The graphics card,** after a review on 25 December 2026:
  - It asks for every program on the card, and not only for those that compute, since that list leaves games out. A program that only computes counts as soon as it is there. One that draws, or that draws and computes as a browser can, counts while it uses a fifth of the card or more, so the desktop causes no pause. `facilitator start --quiet-card-percent` sets that share. It has not been measured against a real game.
  - A model server of our own account is known by its port. One that runs under its own account, as the standard installation on Linux does, is known if it is the only model server on the machine.
  - With several model servers of other accounts, or none to be seen, it cannot tell its own from others without more rights. Then it says at the start that it does not watch the card, and watches only the processors, the plug and sleep.
  - One case stays wrong: a model that is reached through a tunnel on this machine, next to one other model server here. That server is then taken for ours.
- **What it waits for is always said,** at the start and in `facilitator status`.
- **Not tested on a real server:** freeing the card was tested with a stand-in only, because the sealed tries use the real one.

What each has to get right:

- **Notices** hold a fixed text: "A build needs your answer", without the project's name, the step or anything that an agent wrote. Details are only on the computer. The default is a desktop notice. A message to a phone goes through another company, so it is off until the owner turns it on.
- **The summary** keeps "the checks passed" and "proven" apart, as long as the verifier is in shadow mode. **It must not spoil blind judging.** `facilitator status` already shows the verdicts, while the rules want the owner to judge a stop first. The owner decided: the verdict is hidden until they have judged the step.
- **Quiet mode** must not count the pause against the agent, and it must not start again in the middle of somebody's work. It needs a separate clock for the agent and for the checks, which is [open](https://github.com/mmccarney370/agent-facilitator/issues/39).
- **"Why?"** quotes the record and never asks a model to explain itself afterwards.
- **Suggested answers** come from fixed rules, with the reason. There is none for a question about whether work is right, and pressing Enter is never a yes.
- **Undo** is a new commit, so nothing is lost. Later steps that rest on the undone one are checked again.
- **The estimate** is a range from similar steps on this computer, with their number. With fewer than 10, it says that it is a guess.

## 9. Experiments, with a prediction and a bar

Written on 24 December 2026, before any run and before any of our sealed tasks was judged. We have seen graded counts from the first 10 of those tasks. From the others we only know how many tries ended by themselves. Each experiment needs the owner's go, and a full plan with its exact numbers. One at a time.

| | Question | How | Prediction | Bar for using it |
|---|---|---|---|---|
| **1** | Does choosing by kind of task beat the best single model? | **No card needed.** After the sealed score is published, use the graded work of its two local agents on 150 tasks. Code sorts the tasks into kinds by rules fixed before. The choice is made on one half and judged on the other | A gain of 0 to 3 points, not shown | Proven better than the best single one, **and** at least 5 points |
| **2** | One long session, or a new one with notes for each step? | The same model on projects of several steps. A project is one case. Requirements met at the end | Within 5 points of each other, the new session slower | A new session for each step is only allowed if it is surely less than 5 points worse. Otherwise the long session stays |
| **3** | Who should continue after a failure? | At least 60 pieces of wrong work from used sealed tasks. Four ways: the same session with the reasons; a new session of the same model; the next model on the old files with notes; the next model from the last commit with notes | From the last commit is best, at least 10 points above the same session. The last two are close | The way that is proven better than the same session becomes the rule. If two are not proven different, starting from the last commit, because it is simpler |
| **4** | Are two candidates worth it? | **Mostly no card.** The graded tries and the sealed verdicts exist by then. Compare: the better model once, the same model twice, two models | One of two models is right on 10 to 20 points more tasks than the better one alone. Our checks recover half of that. Two models beat the same one twice by under 5 points | Proven better than one candidate, at least 5 points, **and not more wrong work called "done"** |
| **5** | Does the whole aggregator beat the best single model for everything? | At least 20 projects of several steps, with the same money and time. Hidden tests. [Too small as it stands](#what-experiment-5-can-and-cannot-show) | A gain of 0 to 5 points, and "not known" is the likeliest result | **Helps:** at least 5 points, with the whole 95% range above zero, no more broken older requirements, and no more wrong work called "done". **Does not help:** the whole 95% range below 5 points. **Not known:** everything else |
| **7** | Do the measures of quality beyond the checks say anything? | Fixed tasks of several steps. For pairs of passing versions of a step, a standard agent builds the next steps on each | Fewer unneeded changes predicts later success weakly. Size and nesting predict nothing that can be shown | A measure is used for choosing only if the version that it prefers is proven to do better in the later steps. Otherwise it is only shown |
| **6** | Are the estimates honest? | Note the range before each of 12 builds | The first ranges are too narrow: 6 to 9 of 12 hold the true cost | 10 of 12. A first look and no proof |

**If experiment 5 fails, the tool uses the best single model for everything.** It still gives the user the choice of that model, the takeover after an outage, the limits and the record.

**What could be wrong while every check passes?**

- **The fixed tasks are small and the projects are large.** A model that wins at one may lose at the other. Finished steps done again in a copy show this, and experiment 5 uses whole projects.
- **The tasks were written by one family of models,** which may read briefs as their author did. Results are also given without that family, and tasks by others are needed.
- **The sealed tasks favour our two local agents:** wrong work was kept because they made it. Experiments 1 and 4 use all of their tries, not only the ones in the set.
- **The best of several is lucky.** Every winner is judged on tasks that did not choose it.
- **The checks have the same blind spot as the builder,** so wrong work wins twice. Hidden tests decide the experiments, and never our own checks.
- **A model learned the tasks.** Each use on a cloud model is written down, and used-up tasks are replaced.
- **The tool always asks the owner,** and so never fails. Questions are counted.

### What experiment 5 can and cannot show

Added on 24 December 2026, after a review. Both ways of working build the same projects, and the measure is the share of a project's hidden tests that pass. What decides is how much the difference between the two varies from project to project.
**We do not know that number.** The table takes 15 points for it, and shows 10 and 20 beside it.

| The difference varies by | Smallest gain that 20 projects notice in 8 of 10 runs | Projects needed to notice 5 points |
|---|---|---|
| 10 points | about 7 points | about 35 |
| **15 points** | **about 10 points** | **about 75** |
| 20 points | about 13 points | about 130 |

So with 20 projects the experiment notices a gain of about 10 points, and we expect 0 to 5. **It would most likely end without an answer, also if the aggregator helps.** An experiment that cannot tell must not be read as a no. Three results are kept apart:

| Result | When | What happens |
|---|---|---|
| **Proven to help** | The gain is at least 5 points and the whole 95% range is above zero, with no more broken older requirements and no more wrong work called "done" | Choosing by measured results is turned on. The best single model stays the baseline, and is measured again with each new mark |
| **Proven not to help** | The whole 95% range lies below 5 points. With 20 projects and 15 points of variation, that needs a measured result of about minus 2 points or worse | Choosing between models stays off, and the README says "tested, and it did not help". The inventory, the modes, the notices and the summary stay, since they do not depend on it |
| **Not known** | Everything else. The likeliest result | The tool uses the best single model, as the rule without proof says. The README says "not known", with the range, and never "does not help". Then the owner decides whether to go on |

**To get an answer at a price that is known before:**

- **First measure the variation,** on the first 5 projects, before any result is compared. That gives the number of projects for a 5-point gain, and its price, before the rest is paid for.
- **Grow in steps fixed ahead:** 20, then 40, then 75 projects, each with the owner's go and a highest price. The 5% for luck are split over the three looks, so that looking three times does not make a win likelier.
- **Stop at 75** whatever it shows. If it is still "not known" then, the gain is small enough that the best single model is the right choice for now.
- **Less variation is worth more than more projects:** the same projects for both, each built twice, and steps of similar size.
- **Any harm ends it at once:** more broken older requirements, or more wrong work called "done".

## 10. Order

Nothing below touches the separate frozen copy, the present container image or any verdict. "Before" needs no card and is tested with scripted agents.

| The owner's seven points | Before the sealed score | After it |
|---|---|---|
| 1. Quality decides | The rule and its tests, with made-up results | Real results, so any choice that rests on them |
| 2. No picking by the owner | The mode, the limit, and starting with the best all-rounder. Choosing by hand stays | – |
| 3. Only measured quality | The form in which results are kept, and what is refused as evidence | The results |
| 4. Too little data | The rule for better, tied and not known | Tests on fixed tasks, which need the card |
| 5. Takeover, two candidates | Takeover if a provider or server fails. The notes for a new agent | Takeover after a "not done", and two candidates |
| 6. New models | Finding them, lists of the providers, marking a changed version as new | Testing them, and using them |
| 7. Always show why | All of it | – |

**Before the score, in this order:**

1. An honest inventory: "a build can use it", or why not. No fixed cloud names. The start checks from [#38](https://github.com/mmccarney370/agent-facilitator/issues/38).
2. Notices and the summary.
3. The mode with its three locks. "Free only" is the first, because it can only refuse.
4. The record of each choice, and "why?".
5. Quiet mode with set hours, and the separate clocks from [#39](https://github.com/mmccarney370/agent-facilitator/issues/39).
6. The rule for choosing, with made-up results. With no real ones it always gives the best all-rounder.

**After the score:** first the speed of checking, as decided before. Then experiments 1 and 4, which need little or no card. Then experiment 3, the takeover, and a first test of new models. Experiments 2 and 5 need projects of several steps, so they come with the
[main study](research-plan.md#the-main-study-does-supervision-help), and its cost is the owner's decision. **If the sealed set does not confirm the verifier,** everything that acts on a verdict stays off: takeover after "not done", two candidates, and checks as evidence.

## 11. Older decisions this changes

Nothing is changed until the owner agrees. The rest of the [decisions](decisions.md) stands.

| Older decision | What this design does |
|---|---|
| One long session for the whole build (21 December) | Kept while it goes well. After a second failure, another model may take over |
| No several workers on one step ([non-goal](design.md#non-goals-for-version-1)) | Two on hard or risky steps, if experiment 4 supports it |
| The owner sees the scorecards and [decides on a swap](design.md#qualification) | The tool decides by fixed rules. The owner sets the mode and can still choose by hand |
| Routine steps start on the [cheapest worker with a good record](design.md#recovery-ladder) | Only in the balanced mode |
| The router [sometimes tries others](design.md#outer-loop-mechanisms) on real steps | Dropped |
| Local models are the default for checking | Kept. In every mode, a setup that has not passed stays in shadow mode |
| One paid model for one build, with a sum that cannot be raised | One limit for the project over several models. Only the owner can set a new one, with a new signed decision, and the old one stays in the record |

## 12. The owner's answers

Given on 24 December 2026. They are worked into the parts above.

| | Question | Answer |
|---|---|---|
| 1 | Is "free only" the default? | It is preselected. At the first start all three modes are shown with their cost and quality |
| 2 | Is a tie 5 points either way? | Yes |
| 3 | Is "more than half right" good enough for a free model in the balanced mode? | **No, too low.** A free model may only do easy steps, and only if it is proven less than 10 points behind the best. Hard and risky steps always go to the best model. If that cannot be proven yet, the tool says so openly |
| 4 | Does a new model stay after a takeover? | Yes, except in the balanced mode |
| 5 | May the limit be raised later? | Yes, only by the owner, with a new signed decision. The old limit stays in the record |
| 6 | Money for testing cloud models? | None yet. After the sealed score, a first test with 50 shared tasks and a fixed highest price is proposed |
| 7 | Ask Anthropic and OpenAI about plans? | Yes. The owner sends the messages |
| 8 | Hide verdicts in `status` until the owner has judged? | Yes |

**Still open:** which model writes the notes on "what could be better" if only one model is allowed, since the builder never writes its own; and who writes fixed tasks that are not from one family of models.
