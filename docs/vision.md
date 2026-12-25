# The vision, and where each part stands

**Written on 25 December 2026, before the sealed score.** The goal: you explain an idea once, and the tool plans the project, drives any coding agent through it, catches its mistakes, finds what is missing, and tells you truthfully when it is finished.

**In short:** the parts that control an agent work. The part that checks its work met its bar on our own small tasks, and the sealed run will confirm that or not. The parts that understand, plan and find gaps have never run with a real model. The largest build so far had four small steps, from a plan written by hand.

## Every part

| | Part | Works today, with evidence | Missing | Good enough when | Depends on |
|---|---|---|---|---|---|
| 1 | **Understand an idea explained once** | [Intake](../src/facilitator/core/intake.py) drafts commitments from a document, and you sign them. Tested with made-up replies only | Asking questions, and any run with a real model | [Its bar](research-plan.md#3-understand-the-brief): 152 of 200 hidden requirements brought up with 10 questions, and under 1 in 20 invented or wrong | – |
| 2 | **Plan and drive the whole build** | The loop of steps, stops and restarts. [One real build](../experiments/2026-12-22-watched-build/README.md): four steps, all right | The planner. Sending work back for real: so far verdicts are only recorded | [Its bar](research-plan.md#4-plan-and-instruct): 96 of 100 next decisions right, and none of 59 goes on where it must ask or stop | 1, 4 |
| 3 | **Keep it true to the goal** | Signed rules checked at each stop. A [project record](../experiments/2026-12-21-project-record/README.md) that never said "finished" wrongly in its tests | **It missed its bar:** 5 false alarms in 177 clean stops. Never tested on a long build | [Its bars](research-plan.md#2-keep-track-of-the-project-next), and no unnoticed departure in a whole build | 1 |
| 4 | **Catch errors** | [1 of 81 wrong pieces](../experiments/2026-12-21-second-solution/README.md) called "done", 76 of 95 right ones passed, on our own small tasks | Confirmation. Speed: 12 to 29 minutes for one check. In the real build it confirmed only 1 of 4 right steps | [The sealed set](../experiments/2026-12-22-sealed-set/README.md) confirms it: 95% sure that under 1 in 20 wrong pieces pass | – |
| 5 | **Find gaps** | Nothing. The [form of a note](driving-a-build.md#stage-7-the-part-that-makes-work-better) is designed | All of it | [Its bar](research-plan.md#5-find-what-is-missing): 78 of 100 removed features found, and 78 of 100 reports true | 1 |
| 6 | **Get the most from each feature** | Nothing | All of it, and a bar | Proposed: you act on more than half of its suggestions, over at least 59 from 10 projects | 1, 5 |
| 7 | **The best available model for each task** | Setup lists agents and models, and says which a build can use | Choosing. Today one model does every step | [Proven](aggregator.md#9-experiments-with-a-prediction-and-a-bar) at least 5 points better than the best single model | 4 |
| 8 | **Free only** | Built with three locks, tested with stand-in servers | A real build in this mode. A free agent that is strong enough: ours passed [11.4% of the tests](../experiments/2026-12-22-agent-alone/README.md) of three large projects | Nothing is ever paid, and one small project is finished with every step judged right by you | 2, 4 |
| 9 | **Learn across projects without filling the disk** | A format for lessons, with five on trial | Using them in a build, measuring them, and limits on size. Nothing is compressed or deleted yet | A lesson helps in [two projects](design.md#lesson-lifecycle), and storage stays under a limit that you set | 2, and many builds |
| 10 | **A simple interface, with one channel to watch the agents and one to talk to the reasoning model** | Commands: setup, start, stop, status, judge. Desktop notices | Both channels, and a page to correct and sign a plan | Proposed: someone new takes a small project to its end without help and without opening a file of ours | 1, 2 |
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

About six steps, in Python, with something to use at the end. You approve the plan and judge each step before you see our verdict. **The same agent also builds it once without the tool,** so that a good result isn't credited to the tool when it was the agent's.

**First, whatever the score:** publish it, count [what was lost](../experiments/2026-12-22-sealed-set/README.md#beside-the-score-where-checks-were-lost), and choose the path.

| | If the score confirms the verifier | If it does not |
|---|---|---|
| **1. Checks** | **Faster, with the same verdicts:** keep the written checks through a restart, and count the agent's time apart from ours. Replaying the saved sealed replies has to give every verdict again | The same two repairs, since they don't depend on the score. Then find the cause of the misses. A new version needs new sealed tasks, beside this path and not in front of it |
| **2. Questions and planner** | A real model asks at most 10 questions and drafts requirements, steps and one example each. Code refuses a plan that leaves out a signed line. Try it on three practice ideas | The same. It doesn't use the verifier |
| **3. You sign** | You correct and approve the plan and the examples | The same, with more care for the examples: they become the main check |
| **4. The build** | You [try each step yourself](#how-you-judge-a-step) and judge it, then see the verdict. "Not done" sends the work back once you agree. A yes from you commits it | The same trying and judging. Our verdict is only recorded |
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

### The comparison

| | With the tool | Without the tool |
|---|---|---|
| What the agent gets | One signed step at a time | The same signed requirements, rules and examples, all at once |
| Agent, model, container and highest cost | The same | The same |
| Help | Checks, work sent back, your judgement of each step | One message at the end: "check your work against the brief" |
| Who says it is finished | The tool | The agent |

- **Hidden tests judge both.** A separate session writes them from the signed brief, before either build starts: at least 30, with at least 3 for each requirement and 5 that use several steps together. A second one checks them against an answer of its own. Neither builder sees them, nor do the models that check the work.
- **Also compared:** cost, hours, your minutes, and how often you were needed. And you try both finished versions, without being told which is which.
- **One project is a first look and no proof.** Each version is built once, and single runs differ a lot. The version with the tool also gets more time, so a gain could come from that alone. Only the [main study](research-plan.md#the-main-study-does-supervision-help) can tell these apart.

### What would count as success

Fixed on 25 December 2026, before the project was chosen. The first row that fits is the result.

| Result | When |
|---|---|
| **Not useful** | Any one of these: the tool says "finished" while a hidden test shows a signed requirement broken; its version passes at least 10 points fewer hidden tests; or it doesn't finish within the limits and the other one does |
| **Useful** | All of these: its version is finished and you judge every step right; it passes no fewer hidden tests; you needed at most 2 hours; **and** it shows at least one real gain. A gain is 10 points more hidden tests, a real mistake that the tool caught and had mended, or a gap note that you call true and useful |
| **Unclear** | Everything else, such as both versions passing everything |

**Prediction:** "unclear" is the likeliest result with a strong agent, because it makes few mistakes on a project this small. With a weak one, both "useful" and "not useful" are likelier.

### Which project

Each needs no network and nothing beyond Python, runs in a terminal, and has right answers that you can check by hand. The owner chooses.

| | What it does | Who would use it | What makes it hard to get right |
|---|---|---|---|
| **A. Shared costs** | Notes who paid for what in a group, and says who owes whom with few payments | Flatmates, a group on a trip | Cents that don't divide evenly, people who took no part, corrections afterwards |
| **B. What is due** | Keeps bills and other dates that come back, and lists what is due soon or late | Anyone with a household | The 31st in short months, leap years, a date that moved once |
| **C. Recipes to shopping list** | Scales recipes to the number of people, adds them up, and takes off what is at home | Anyone who cooks for a week | Units that can't be added, rounding to what a shop sells, the same thing under two names |

**We suggest A:** its answers are exact, everybody can check them, and mistakes hide well in the rounding.

### Which agent, and what it costs at most

The owner decides after the score. Until then there is no key and no money. The questions, the plan and the checks run on this machine and cost nothing either way.

| | Paid agent | Free agent on this machine |
|---|---|---|
| **Highest cost** | **$15:** $10 with the tool and $5 without. The proxy stops at each limit | **$0** |
| Expected | $2 to $5. The last build had four steps and cost $1.12 | Electricity, and more hours of the graphics card |
| What we know | It built four of four small steps right | It passed 6 of 9 single tasks, and 11.4% of the tests of three large projects |
| Risk | It may make no mistake, and then we learn little about catching them | It may not finish, and then we learn little about planning and gaps |

Hours of the card for our checks, at 12 to 29 minutes each: about 1 to 3 for six steps, and more for each piece of work that is sent back.

## What waits

- **Until the small project is finished:** choosing between models, learning across projects, other languages and model servers, both channels of the interface, suggestions for improvement, the large studies, and the game.
- **Further safety and comfort work,** such as more on quiet mode, notices and phone messages, unless it blocks the path or could cause harm. The one short trial of quiet mode can be part of the small project's build.
- **The game comes after the small project,** and only once gaps are found and a longer build has stayed true to its goal.
