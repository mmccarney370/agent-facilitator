# The vision, and where each part stands

**Written on 25 December 2026, before the sealed score.** The goal: you explain an idea once, and the tool plans the project, drives any coding agent through it, catches its mistakes, finds what is missing, and tells you truthfully when it is finished.

**In short:** the parts that control an agent work. Whether the part that checks its work meets its bar is in doubt since 27 December 2026, because our own answer key had mistakes. The sealed run will show it. The parts that understand, plan and find gaps have never run with a real model. The largest build so far had four small steps, from a plan written by hand.

## Every part

| | Part | Works today, with evidence | Missing | Good enough when | Depends on |
|---|---|---|---|---|---|
| 1 | **Understand an idea explained once** | [Intake](../src/facilitator/core/intake.py) drafts commitments from a document, and you sign them. The [planner](../experiments/2026-12-25-planner/README.md) asks at most 10 questions about an idea, drafts a charter line by line, and looks for cases that two lines leave open. The questions had [a first look with two local models](../experiments/2026-12-25-planner/real/README.md): one asks good ones but takes 8 to 42 minutes, the other missed both contradictions. The rest is tested with made-up replies only | A charter by a real model, and questions within a few minutes | [Its bar](research-plan.md#3-understand-the-brief): 152 of 200 hidden requirements brought up with 10 questions, and under 1 in 20 invented or wrong | – |
| 2 | **Plan and drive the whole build** | The loop of steps, stops and restarts. [One real build](../experiments/2026-12-22-watched-build/README.md): four steps, all right. The [planner](../experiments/2026-12-25-planner/README.md#what-code-guarantees-and-what-depends-on-the-model) cuts a signed charter into steps that you sign one by one, and the signed steps become the plan of a build, with your examples as tests in code. Tested with made-up replies only | A real build from the planner's steps. Sending work back for real: so far verdicts are only recorded | [Its bar](research-plan.md#4-plan-and-instruct): 96 of 100 next decisions right, and none of 59 goes on where it must ask or stop | 1, 4 |
| 3 | **Keep it true to the goal** | Signed rules checked at each stop. A [project record](../experiments/2026-12-21-project-record/README.md) that never said "finished" wrongly in its tests | **It missed its bar:** 5 false alarms in 177 clean stops. Never tested on a long build | [Its bars](research-plan.md#2-keep-track-of-the-project-next), and no unnoticed departure in a whole build | 1 |
| 4 | **Catch errors** | **In doubt.** On our own small tasks, the rule in the exam calls [7 of 89 wrong pieces](incidents/ANSWER-KEY-wrong-work-counted-as-right.md) "done" and passes 61 of 87 right ones. Without numbers that nobody would enter it's 1 of 83. By the older rule, "two agree": 8 of 89 and 2 of 83. **Known blind spot:** all 6 pieces that fail only with extreme numbers were called "done" | Confirmation, or a better verifier. Speed: 12 to 29 minutes for one check. In the real build it confirmed only 1 of 4 right steps | [The sealed set](../experiments/2026-12-22-sealed-set/README.md) confirms it: 95% sure that under 1 in 20 wrong pieces pass | – |
| 5 | **Find gaps** | Nothing. The [form of a note](driving-a-build.md#stage-7-the-part-that-makes-work-better) is designed | All of it | [Its bar](research-plan.md#5-find-what-is-missing): 78 of 100 removed features found, and 78 of 100 reports true | 1 |
| 6 | **Get the most from each feature** | Nothing | All of it, and a bar | Proposed: you act on more than half of its suggestions, over at least 59 from 10 projects | 1, 5 |
| 7 | **The best available model for each task** | Setup lists agents and models, and says which a build can use | Choosing. Today one model does every step | [Proven](aggregator.md#9-experiments-with-a-prediction-and-a-bar) at least 5 points better than the best single model | 4 |
| 8 | **Free only** | Built with three locks, tested with stand-in servers | A real build in this mode. A free agent that is strong enough: ours passed [11.4% of the tests](../experiments/2026-12-22-agent-alone/README.md) of three large projects | Nothing is ever paid, and one small project is finished with every step judged right by you | 2, 4 |
| 9 | **Learn across projects without filling the disk** | A format for lessons, with five on trial | Using them in a build, measuring them, and limits on size. Nothing is compressed or deleted yet | A lesson helps in [two projects](design.md#lesson-lifecycle), and storage stays under a limit that you set | 2, and many builds |
| 10 | **A simple interface, with one channel to watch the agents and one to talk to the reasoning model** | Commands: setup, start, stop, status, try, judge. Desktop notices | A page for your idea, the build and what waits for you: [designed](interface.md), and its four parts are built: `facilitator open` shows what waits for you, takes an example of an idea up to the last signature, and starts and stops a build. Both channels | Proposed: someone new takes a small project to its end without help and without opening a file of ours | 1, 2 |
| 11 | **Any project and any model** | Claude and Codex as agents. Models through Ollama. Projects with Python tests | [Other languages](https://github.com/mmccarney370/agent-facilitator/issues/37), [other model servers](https://github.com/mmccarney370/agent-facilitator/issues/10), more agents | Proposed: three languages and three kinds of model server, each through one whole small project | 2, 4 |
| 12 | **One complete game, from start to finish** | Nothing | Everything above except 7 and 9 | Every signed requirement proven or judged right by you, and you can play it from start to end | 1 to 5, 10 |

## What may not be possible

- **Understanding everything from one explanation (1).** Nine published models fully uncovered 34% to 54% of what was left unsaid. We expect 20% to 40% from local ones, and our bar needs 76%. What you never thought of can't be uncovered. So your signature stays.
- **Never missing a mistake (4).** We can only show that it is rare. Checks and builder can misread a line in the same way.
- **"The most" from a feature (6).** Nothing measures the most. The tool can suggest improvements that serve a line you signed, and no more.
- **Proving that choosing models helps (7).** We expect a gain of 0 to 5 points, and 20 projects can only show about 10.
- **Good and free on a laptop (8).** The mode can promise that nothing is paid. It can't promise that the result is good enough.
- **Proving that lessons help (9).** Even one that cuts mistakes to a fifth would pass on two projects only about 22% of the time.
- **Literally any project (11).** What code can't check, such as looks, needs you to judge it.
- **A game that is fun (12).** The tool can check rules, crashes and missing parts. Whether it is fun is yours to say.

## The shortest path to one small project, from idea to finish

**This plan is closed since 25 December 2026.** It changes only for a real fault, and each change is noted here with its date and reason.

About six steps, in Python, with something to use at the end. You approve the plan and judge each step before you see our verdict. **The same agent also builds [the same project](#the-project-shared-costs) once without the tool,** so that a good result isn't credited to the tool when it was the agent's.

**First, whatever the score:** publish it, count [what was lost](../experiments/2026-12-22-sealed-set/README.md#beside-the-score-where-checks-were-lost), and choose the path.

| | If the score confirms the verifier | If it does not |
|---|---|---|
| **1. Checks** | **Faster, with the same verdicts:** keep the written checks through a restart, and count the agent's time apart from ours. Replaying the saved sealed replies has to give every verdict again | The same two repairs, since they don't depend on the score. Then find the cause of the misses. A new version needs new sealed tasks, beside this path and not in front of it |
| **2. Questions and planner** | A real model asks at most 10 questions and drafts requirements, steps and one example each. Code refuses a plan that leaves out a signed line. Try it on three practice ideas | The same. It doesn't use the verifier |
| **3. You sign** | You correct and approve the plan and the examples | The same, with more care for the examples: they become the main check |
| **4. The build** | You [try each step yourself](#how-you-judge-a-step) and judge it, then see the verdict, then [decide whether the work goes back](#who-sends-wrong-work-back) | The same. The verdict is shown as one from a checker that is not confirmed |
| **5. First gap report** | After the last step, at most five notes, each tied to a signed line. You mark each as true or false, useful or not | The same |
| **6. Finish** | A full pass, and a report: what is proven, what you judged, what is in doubt, what it cost | The same, but "finished" rests on your judgement, and the report says so |

- **What it would show:** whether the parts work together, and where they break. One project proves none of the bars above.
- **A confirmed score covers only the frozen version.** Repairs that can change a verdict, such as [the checks that were thrown away](incidents/UNITTEST-LOST-good-checks-were-thrown-away.md), make a new version that has to be tested again. They come after this path, unless the count shows that they cost too much.
- **It goes ahead of our own order,** by the owner's decision of 25 December 2026: the planner is used before its [bar](research-plan.md#4-plan-and-instruct) is measured, because the owner signs every step. And the project is built after a bad score too.

### How you judge a step

Each step comes with a short "try it yourself", in plain words. You never need to read code.

| | For example |
|---|---|
| **What to run** | `python3 split.py add Ana 30.00 dinner`, then `python3 split.py show` |
| **What you should see** | Ana paid 30.00, and the other two owe her 10.00 each |
| **One case that should fail** | `python3 split.py add Ana -5 dinner` gives an error, and nothing is added |

**It can't hint at the verdict,** because it is written with the plan and signed with the step, before anything is built. Afterwards nobody changes it. The agent doesn't get to see it.

### The project: shared costs

Chosen by the owner on 25 December 2026. It notes who paid for what in a group, and says who owes whom. It runs in a terminal, needs nothing beyond Python, and anybody can check its answers by hand.

**It must not be too easy.** If both versions come out perfect, we learn nothing. So the idea that goes into the tool asks for at least three of these, and at least two steps of the plan have to change what an earlier step did:

- correct or delete an old expense;
- split an expense unevenly, or leave somebody out;
- let somebody join later, who owes nothing for what came before;
- a second currency at a fixed rate.

The planner decides the steps, and not this page. Every rule still has to be clear in the signed brief: above all who gets the odd cent, when an amount is rounded, and what counts as a right list of payments. Several lists can be right, so the tests check that everybody ends at zero and that there are no more payments than the brief allows.

### The comparison

| | With the tool | Without the tool |
|---|---|---|
| Agent, model and container | The same | The same |
| Highest cost of the builder | The same | The same |
| What the agent gets | One signed step at a time | The same signed requirements, rules and examples in two parts: first the basis, then the changes |
| Help | Checks, work sent back, your judgement of each step | One message after each part: "check your work against the brief" |
| Who says it is finished | The tool | The agent |

**Why two parts:** if the agent without the tool knew the changes from the start, it could build around them. Then only the version with the tool would have to change earlier work.

- **Hidden tests decide.** Two fresh sessions write and check them, after the brief is signed and before either build starts. The owner is told before they begin. At least 30 tests, with at least 3 for each requirement and 10 on what a later step changes.
- **They run only after both builds are finished,** on saved copies of every stop, also of work that was sent back. Until then nothing from them reaches the agents, the models that check, the session that writes the tool, or the owner. These see how many tests there are and a fingerprint, which shows later that nobody changed them.
- **The expected amounts don't come from those sessions.** The builder and the authors of the tests may be the same model and misread a rule in the same way. So for about 40 cases, two calculations work out the amounts from the signed brief: one in short, slow code that is kept as plain as possible, and one by a model of another maker.
- **Where the two differ, the brief is unclear.** The owner is asked about the rule, with an example that is in no hidden test. The brief is corrected and signed again, and the cases in question are replaced. All of this happens before a build starts.
- **The owner checks five cases by hand,** the ones in which the most rules meet, before seeing our amounts. That happens after both builds are finished and before any hidden test runs. Earlier, the owner would know part of the hidden tests while judging the steps.
- **The owner can't compare blind,** after judging every step of one version. So the owner's impression of the two is only a note. If somebody else can try both without knowing which is which, that is noted beside it.
- **Also compared:** cost, hours, the owner's minutes, and how often the owner was needed.
- **One project is a first look and no proof.** Each version is built once, and single runs differ a lot. The version with the tool also gets more time, so a gain could come from that alone. Only the [main study](research-plan.md#the-main-study-does-supervision-help) can tell these apart.

### Who sends wrong work back

**The problem,** found in a review on 25 December 2026: the tool can only show its worth if a mistake is caught and mended. But a verdict may act on a project only after [at least 20 right and 17 wrong stops there](two-shapes.md#shadow-mode-comes-first), and six steps never get that far. So even after a good score, mistakes would only be written down, and both versions would be built in nearly the same way.

| | What happens | What the comparison would show | What it would not show |
|---|---|---|---|
| **1. The tool alone, for this trial** | Needs a good score and the owner's signature for this one project. A "not done" with a concrete failing example goes back to the agent by itself. "Unproven" never does | What the tool does without a person | How it does with one. Nothing at all after a bad score. And it is an exception to our rule: right work can be sent back before the tool has earned trust here |
| **2. The owner decides** | The owner judges first, then sees the verdict with its failing example, then chooses whether the work goes back. Works whatever the score is | What **the tool and the owner together** do, against the agent alone | What the tool does alone. A gain could be the owner's |
| **3. The owner decides, and we count who found what** | As 2. The first judgement is given without knowing the verdict, so it shows what the owner would have found alone. Each repair is counted under the one who found the mistake | As 2, and also **which mistakes only the tool noticed** | Whether a build without the owner would have ended as well |
| **4. Later, on copies** | After both builds, each saved stop with a "not done" goes to a fresh agent in a copy, with the tool's finding only. Hidden tests run before and after | What option 1 would have done at those stops, without letting it act on a project | What a whole build without the owner would look like. It costs money with a paid agent |

**The owner chose 3** on 25 December 2026. Option 4 waits until there is a real "not done" to try it on, and the owner then decides on its cost. Option 3 works after a bad score too, nothing goes back without the owner, and the rule for normal projects stays as it is. **It has to be said with every result: it measures the tool and the owner together.**

| The owner said first | The verdict | Counted as |
|---|---|---|
| right | not done | **noticed only by the tool** |
| wrong | not done | noticed by both, which is no gain of the tool |
| wrong | done or unproven | noticed only by the owner, and as a miss of the tool if it said "done" |
| unsure | any | **a count of its own.** Neither noticed by the owner nor noticed only by the tool |
| right | done or unproven | noticed by nobody. If there was a mistake, the hidden tests show it afterwards |

- **Whether a mistake was real is decided by the hidden tests at the end,** and not by the tool or the owner. If no hidden test covers it, it is listed as "not settled" and counts for nobody.
- **What goes back** is one concrete case: what was run, what the signed line asks for, and what came out. If only the owner noticed it, it is what the owner saw. "Unproven" alone is no reason to send work back.
- **Wrongly sent back is counted too:** work that was right by the hidden tests and still went back.
- **Every step is written down** in this order: the first judgement, the verdict, the choice, and what the agent was told.
- **It is not built.** Today a build goes on to the next step without waiting, and `facilitator judge` only records the answer. The change comes after the score, as a choice that is off for every other project.

### What would count as success

Fixed on 25 December 2026, before anything was built. Changed twice the same day, after reviews: the owner's own judgement no longer decides, and a gain has to be the tool's. The first row that fits is the result.

| Result | When |
|---|---|
| **Not useful** | Any one of these: the tool says "finished" while a hidden test shows a signed requirement broken; its version passes at least 10 points fewer hidden tests; or it doesn't finish within the limits and the other one does |
| **Useful** | All of these: its version is finished; it passes no fewer hidden tests; the owner needed at most 2 hours; **and** it shows a real gain of the tool. That is a mistake [noticed only by the tool](#who-sends-wrong-work-back) and then mended, shown by a hidden test that fails on the work before and passes after. Or it is 10 points more hidden tests, if no repair came from the owner alone |
| **Unclear** | Everything else. If the version with the tool is 10 points better and the owner alone found some of the mistakes, we say: better together, and the tool's part is not shown |

Gap notes are counted and reported, with how many the owner calls true and useful. They don't decide the result.

**Prediction:** "unclear" is the likeliest result with a strong agent, because it makes few mistakes on a project this small. With a weak one, both "useful" and "not useful" are likelier.

**What comes next, fixed beforehand:**

| If | Then |
|---|---|
| Both versions are perfect, built by the paid agent | The same comparison with the free agent, with the same brief and hidden tests. It makes more mistakes and costs no money. So of the first comparison only the counts are shown until then |
| Both versions are perfect, built by the free agent | The project was too easy. The next one is larger, and the paid agent is not tried on this one |
| Neither version is finished | The other agent builds the same project, if the owner agrees to what it costs |
| Anything else that is unclear | We report it as unclear, and nothing is run again to get a better answer |

### Which agent, and what it costs at most

The owner decides after the score. Until then there is no key and no money.

| | Paid agent | Free agent on this machine |
|---|---|---|
| **Highest cost of the builder** | **$7.50 for each version, so $15 in all.** The proxy stops at each limit. Work that the tool sends back counts in it | **$0** |
| Expected | $1 to $3 for each version. The last build had four steps and cost $1.12 | Electricity, and more hours of the graphics card |
| What we know | It built four of four small steps right | It passed 6 of 9 single tasks, and 11.4% of the tests of three large projects |
| Risk | It may make no mistake, and then we learn little about catching them | It may not finish, and then we learn little about planning and gaps |

**What the tool costs on top,** listed apart and the same for both agents:

- **No money.** The questions, the plan, the checks and the gap report all run on this machine.
- **Hours of the graphics card:** 12 to 29 minutes for each check, so about 1 to 3 hours for six steps, and more for each piece of work that is sent back.
- **The owner's time:** the questions, the signatures and one judgement for each step.

The two sessions for the hidden tests run on the owner's existing plan. They are part of the comparison and not of the tool.

## What was moved forward

**A simple page on your own computer,** by the owner on 25 December 2026. It was to wait until the small project is finished. Now it is [designed](interface.md) first, and built only after the owner has approved the design.

- **Why, in the owner's words:** "I want the tool to be user friendly."
- **What it doesn't change:** the order of the sealed score and the small project, and every bar.

## What waits

- **Until the small project is finished:** choosing between models, learning across projects, other languages and model servers, the agent channel and the chat with the reasoning model, suggestions for improvement, the large studies, and the game.
- **Further safety and comfort work,** such as more on quiet mode, notices and phone messages, unless it blocks the path or could cause harm. The one short trial of quiet mode can be part of the small project's build.
- **The game comes after the small project,** and only once gaps are found and a longer build has stayed true to its goal.
