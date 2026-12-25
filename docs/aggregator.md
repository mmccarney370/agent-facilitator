# The aggregator: the best proven model for each job

**Status: a design, written on 24 December 2026. Nothing in it is built, and nothing was run for it.** It used no graphics card, no money and no login. The frozen verifier, the sealed run and its prediction stay as they are.

The owner's decision: the tool drives whole builds. It finds every coding agent and model on the user's setup and picks one for each task by itself. **Output quality comes first.** This page says how, what has
to be measured before each part may act, and which older decisions it changes. It is written for any project, any model and any user.

- [The short answer](#the-short-answer)
- [1. Inventory](#1-inventory) · [2. Jobs](#2-jobs) · [3. Assignment](#3-assignment) · [4. After a failure](#4-after-a-failure) · [5. Two candidates](#5-two-candidates-on-hard-steps) · [6. Limits](#6-limits)
- [7. Cost modes](#7-cost-modes) · [8. Quality of life](#8-quality-of-life)
- [9. Experiments](#9-experiments-with-a-prediction-and-a-bar) · [10. Order](#10-order) · [11. Older decisions this changes](#11-older-decisions-this-changes) · [12. Open questions](#12-open-questions-for-the-owner)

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
| Hardware | Nvidia cards and memory | Cards of other makers. Whether a model fits is judged from its file size alone, without its context |
| Cloud models | Three fixed names of one provider, if its key is in the environment | **The names are out of date,** and all other providers are missing. A key saved with `facilitator key` is not noticed. A cloud model chosen here is refused at the start, because paid models go through `--paid` |
| Plans that the user pays for | Nothing | Whether a program is signed in. We would only ask the program itself, and never read a login file |

So today's list promises more than a build can use. **The first fix is one column: "a build can use it", or why not.**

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
| **Reviewing** | On the same pieces: what it finds that the checks missed, and its false alarms. It gives notes and decides nothing | The pieces that the checks called "done" and that are wrong | Very little at first. The checks missed 1 of 81, so there is hardly anything left to find. It needs pieces that were chosen because the checks missed them |
| **Finding gaps** | Features taken out of finished projects: how many it notices, and how many of its reports are true ([bar](research-plan.md#5-find-what-is-missing)) | 20 gaps from at least 10 projects | 10 or fewer found shows that it is below 7 in 10. A pass takes 78 of 100 |

- **Understanding the brief** is a sixth job for a model. It has a [bar of its own](research-plan.md#3-understand-the-brief) and nothing here changes it. Keeping track of the project is plain code and needs no model.
- **None of these jobs has a model that is proven today.** One setup met the limits for writing checks on our own small tasks, and that is not yet confirmed.

## 3. Assignment

### What counts as evidence

- **Only results that the building model could not influence:** hidden tests of fixed tasks, older tests that the owner or an earlier step wrote, examples that the owner approved, and later the verdicts of a verifier that has passed its bar.
- **Never:** what the model says about its work, tests that it wrote itself, or another model's opinion.
- **Public benchmarks only set the starting order.** They sit in a table with source and date. They use other agents and tasks, and a model may have seen them.
- **Results of real builds can count against a model, and never for it.** Hard steps go to strong models, so the shares cannot be compared. If a model does badly in real builds, it is tested again on fixed tasks.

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
    if the new model is proven better:       it becomes the holder
    else if they are proven to be tied:      the cheaper one, and if they cost the same, the faster one
    else:                                    nothing changes
```

A model that can call no tools, has too little context or fails to start is not a candidate. **Between two models without results, only the starting order decides,** and the record says so.

**Kinds of task.** At first there is one kind for each job. "Coding" is split, for example into new code and changes to old code, only after the split is shown to help on fixed tasks that were not used to find it. Each split halves the evidence,
and in RouteMatrix the routers learned how often to use a model, not which task needs it.

### Better, tied or not known

Both models do the same tasks. Only tasks count where one is right and the other is wrong.

| Result | Meaning | Who gets the job |
|---|---|---|
| **Better** | An exact test on those tasks gives less than 5% for luck. The 5% are shared among all models that are tested against the same holder: with five, each has 1% | The better one |
| **Tied** | The whole 90% range of the difference lies within 5 points either way | The cheaper, then the faster |
| **Not known** | Everything else | **The holder. Cost plays no part** |

### How many results it takes

Worked out exactly for "better" and with the usual approximation for "tied", if the two differ on 20% to 30% of the tasks:

| True gap | Tasks to notice it in 8 of 10 tests | The same, if five models share the 5% |
|---|---|---|
| 20 points | 50 | 80 |
| 15 points | 75 | 115 |
| 10 points | 170 | 265 |
| 5 points | 530 | 830 |
| **To prove a tie within 5 points** | **about 690** | |
| To prove a tie within 10 points | about 170 | |

- **The least that can replace a holder** is 5 tasks that only the new model gets right and none that only the old one does. With 1 the other way it takes 7, and with 2 it takes 9.
- **So the plan is 60 tasks first, then 150.** The 60 can end a test early only against the new model. The decision falls once, on a number that was fixed ahead. Looking after each of 100 tasks would crown an equal model in about 1 of 10 tests, not 1 of 20.
- **The best raw score is not used.** Of five equal models that get 60% right, the luckiest looks like 72% after 20 tasks.
- **In practice nothing ties at first.** Under "best quality", cost will hardly ever decide, and that is what the owner asked for.

### Trying other models without harm to a real build

1. **Fixed tasks, while the computer is idle.** This is the only way to become a holder.
2. **Finished steps, done again in a copy.** A new model gets the step as it was, and its work is judged and thrown away. This shows whether the fixed tasks resemble the project. It never enters the build.
3. **Never as a trial inside a real build.** The older design let the router [sometimes pick another agent](design.md#outer-loop-mechanisms) to learn from it. That would lower the quality of real work, so it is dropped.

Trying a paid model costs money. That has a limit of its own, 0 until the owner sets it. As a rough guess from our one build, about $0.25 for a tiny step, 150 fixed tasks would cost about $40 for a model of that price.

### New and changed models

- **What counts as new:** another digest, dated name, compression, setting, prompt or agent version. This is the [rule for scorecards](decisions.md) already. A new model starts without results and does not inherit any.
- **Found** at setup and at the start of each build. Then it waits for idle time, and it is not used on real work before it has won.
- **If the old version is gone,** nothing proven is left. The next-best allowed model takes over, and the record says why.
- **A provider can change a model under the same name,** and we cannot see that. A few fixed questions are asked again now and then. A change in the answers starts a new test. No change proves nothing, and the page that explains a choice says so.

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
3. It then stays for the rest of the build. Going back would be a second loss of memory. In the balanced mode it hands back at the next verified commit, because there the strong model is the exception.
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
- **The limit is never raised by the tool or by starting again.** Only the owner can set a new one, as a signed decision.
- Before a step starts, the money has to cover it by the estimate, with enough left to check it. Otherwise the tool asks, and does not stop halfway.
- We cannot see the account. Our count was $1.99 where the provider's was $1.12, because a cut-off request keeps its highest possible cost. That errs on the safe side and has to be [shown](https://github.com/mmccarney370/agent-facilitator/issues/39).

### Hardware

- One local model on the card at a time. The plan puts tasks for the same model together, because each change costs a load from disk.
- A model that does not fit is not chosen on its rank alone. If it is so slow that a step would not end within the time limit, it is not a candidate.
- Checking is the bottleneck today, not the agent. A faster agent saves seconds.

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

So for now a plan is shown as "you have this, and the tool does not use it", with the reason. The owner's own order for a paid agent (credits, then the plan, then paid use) stays, and its second place is empty until this is settled.

## 7. Cost modes

One setting for each project. It answers the owner's two questions, "may cloud models be used?" and "how much may it cost?", in one go: the two modes that can cost money ask for the limit, and all others are off.

| Mode | What it picks | After a failure | May cost money |
|---|---|---|---|
| **Free only** | The best measured free model for each task | The next free one, then the owner. Never a paid one | Never |
| **Balanced** | A free one where it is proven good enough, else the best paid one. Hard or risky steps go to the best | The best allowed one | Up to the limit |
| **Best quality** | The best measured one, free or paid | The next best | Up to the limit |

- **"Proven good enough" for the balanced mode** has two parts, on the same fixed tasks: it surely gets more than half right (37 of 60, or 86 of 150), and it is surely less than 10 points behind the best allowed model. The second takes about 125 to 185 tasks if the two are equally good. Until then, paid models do the work.
- **Quality first and a balanced mode pull in different directions.** The rules of part 3 hold in full only under "best quality". "Balanced" is the owner's choice to give up some quality for money, and the tool says so.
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

### The default for a new user

**"Free only", with local models alone.** At that point the user has allowed nothing. Any other default could send their code away or cost money because somebody did not read a question. A disappointing first result can be repaired, and those cannot.

This costs quality, and setup has to say it at once. Our free agent got [31 of 64](../experiments/2026-12-21-second-solution/README.md) pieces of small work right, and [11.4% of the tests](../experiments/2026-12-22-agent-alone/README.md) of three large projects. So setup shows the three modes side by side
with what is known about each. **As soon as cloud models and a limit are allowed, "best quality" is suggested.**

## 8. Quality of life

Work: **small** is one command or file with its tests; **medium** touches several parts; **large** needs a new part and an experiment. "Before" means before the sealed score. In order of value for a new user against the work:

| | Feature | What exists | Work | Before the score? |
|---|---|---|---|---|
| 1 | **Notices** when the tool needs the owner, ends or is stuck | Nothing in the tool. In our first build an hour was lost because nobody noticed a question | Small | **Yes** |
| 2 | **A summary after each run:** built, proven, in doubt, cost | All of it is in the record, and `status` shows a part | Small | **Yes** |
| 3 | **Quiet mode** that gives the computer back | [Works in our experiments](../experiments/2026-12-22-sealed-set/hours.py), not in the tool. A build does not give way today | Medium | **Yes** |
| 4 | **Set hours** for heavy work | The same script, with fixed hours | Small, after 3 | **Yes** |
| 5 | **"Why?"** for each choice and verdict | The record holds the reasons. No command shows them | Small | **Yes,** for what is recorded today |
| 6 | **Pause and resume,** also after a restart | `stop` and `start` go on from the last commit. Work and checks since then are lost | Medium | **Partly.** Finished work can be kept now. Keeping the checks that a model wrote waits, because it can change a verdict |
| 7 | **Questions in one batch,** each with a suggested answer | `start` asks all open questions of the last stop, one after the other. No suggestions | Medium | **Yes** |
| 8 | **Undo** to any verified step | Each step is a commit, and the record knows undone steps. No command | Medium | **Yes** |
| 9 | **An estimate** for each mode before a build | Times and costs of one small build | Medium, then data | **Partly.** Time and cost as a wide range. Quality has to say "not known" |

**The first three to build: notices, the summary and quiet mode.** The first two are small and would have saved the lost hour. The third matters most to somebody who runs this on the computer that they work on, since checking a step held the card for 12 to 29 minutes.

What each has to get right:

- **Notices** hold a fixed text: "A build needs your answer", without the project's name, the step or anything that an agent wrote. Details are only on the computer. The default is a desktop notice. A message to a phone goes through another company, so it is off until the owner turns it on.
- **The summary** keeps "the checks passed" and "proven" apart, as long as the verifier is in shadow mode. **It must not spoil blind judging.** `facilitator status` already shows the verdicts, while the rules want the owner to judge a stop first. For a step that waits for a blind judgement, both should hide the verdict.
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
| **5** | Does the whole aggregator beat the best single model for everything? | At least 20 projects of several steps, with the same money and time. Hidden tests | A gain of 0 to 5 points, and "not shown" is the likeliest result | At least 5 points, with the whole 95% range above zero, no more broken older requirements, and no more wrong work called "done" |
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
| One paid model for one build, with a sum that cannot be raised | One limit for the project over several models. Only the owner can set a new one |

## 12. Open questions for the owner

1. **Default mode:** is "free only, local models" right for a new user, although our free agent is weak? We suggest yes.
2. **The size of a tie:** 5 points either way? With 10, ties could be proven with about 170 tasks and not 690, but cost would then decide between models that may be up to 10 points apart. We suggest 5.
3. **"Good enough" in the balanced mode:** more than half right, and less than 10 points behind the best? We suggest starting there.
4. **After a takeover,** does the new model stay for the rest of the build? We suggest yes, except in the balanced mode.
5. **The project's limit:** may the owner raise it later, with a new signed decision? Today a build's sum can never be raised.
6. **Money for tests:** may the tool ever pay to test a cloud model, and how much? Without it, cloud models only have public benchmarks behind them and can never be proven better.
7. **Plans:** should somebody ask Anthropic and OpenAI in writing whether a user's own plan may be used in an open tool like this? Until there is an answer, it stays off.
8. **Verdicts in `status`:** should they be hidden until the owner has judged a step? We suggest yes, where a blind judgement is planned.
