# Driving a whole build: from the idea to "what is still missing?"

**Status: a short design, written on 24 December 2026 at the owner's request. Most of it is not built.** The [aggregator](aggregator.md) says which model does each job. This page says what the jobs are, in which
order, and when the tool has to ask the owner. Nothing here touches the frozen verifier or the sealed run.

**The rule behind all of it:** plain code holds the state and decides what comes next. A model answers one narrow question at a time, and its answer is a proposal. The owner signs what the project commits to.

## The stages

| | Stage | What happens | Who decides | What exists today |
|---|---|---|---|---|
| 1 | **The idea** | The owner writes what they want, in any form: a few lines or a long document | The owner | Nothing is needed |
| 2 | **Questions** | A model reads it and asks at most 10 questions about what it leaves open. They come in one batch, each with a suggested answer | The owner answers | [Intake](../src/facilitator/core/intake.py) drafts from a document. It asks no questions yet, and was never tried with a real model |
| 3 | **The charter** | Code lays out what the project commits to: requirements, standing rules, what must never happen, what the agent may choose. Each line names the sentence of the owner's that it comes from | **The owner signs.** Later they see only what changed | The [charter](../src/facilitator/policy/charter.py) and its signature are built |
| 4 | **The plan** | A model proposes steps. Code checks that every signed requirement is in exactly one step, that each can be tested, and that no step is larger than a set size. A model drafts one example for each requirement | **The owner signs each step** and corrects the examples | Signing is built. No planner exists: the plans so far were written by hand |
| 5 | **Before the start** | The tool checks that a build can start: models, money, the container, no secrets in the project. It gives an estimate for each mode | Code. The owner picks the mode once | The search for secrets. The other checks come [too late today](https://github.com/mmccarney370/agent-facilitator/issues/38) |
| 6 | **A step** | The agent works in the container. At every stop the tool freezes it, checks a copy, and commits, sends back or asks | Code, from the checks. In shadow mode the verdict is recorded and changes nothing | Built, and run once with a real agent |
| 7 | **After each step: what is missing, and what could be better?** | Two readings of the finished step against the charter. *Gaps:* what the step should do and does not. *More:* what the feature could give with little extra work, in function, ease of use and reliability | **Notes for the owner.** They never change a verdict | Not built. Its [bar](research-plan.md#5-find-what-is-missing) is set |
| 8 | **The full pass** | After the last step, every step's checks run again on the last commit, with the project's own tests | Code | Built. Not used in shadow mode |
| 9 | **The report** | What was built, what is proven, what is in doubt, what it cost, and the notes from stage 7 in order of value | The owner | The record holds it. No command shows it |
| 10 | **The next round** | The owner turns notes into new requirements. Those go back to stage 3: a changed charter, new steps, new signatures | The owner | Changing one requirement without touching the others is [designed and not measured](research-plan.md#2-keep-track-of-the-project-next) |

**"Finished" is only said after stage 8,** and only by code. A note from stage 7 that the owner has not looked at does not hold that back: the project then is finished as signed, with open notes.

## Stage 7, the part that makes work better

The owner's goal for the tool is to catch errors, find voids, and get the most out of each feature as it was intended. Errors are stages 6 and 8. This stage is the other two.

- **It reads against the charter, and not against taste.** A gap is a signed line that no code serves. "Could be better" needs a reason that names a signed line too, such as "the charter says that a cashier uses it all day, and each sale takes four inputs".
- **Each note has a fixed form:** what, where, which line of the charter, how large the change would be, and how one would test it. A note without a line of the charter or without a test is dropped by code.
- **Notes never go to the agent by themselves.** Otherwise the tool would grow the project past what the owner signed. The owner picks, and what they pick becomes a requirement with an example.
- **Trust is measured like everything else:** the share of notes that the owner acts on, and on fixed projects the share of removed features that it finds. Until that passes its bar, the notes are marked "not yet proven useful", and at most five are shown for a step.
- **The model that built a step never writes its notes.**

## When the tool has to ask the owner

It stops and asks. It never guesses, and pressing Enter is never a yes.

| Always | Why |
|---|---|
| The charter, each step and each example, before anything is built | They are what "right" means |
| A change to an older test, to the files that steer the tests, or a new dependency | Each can hide a mistake |
| Anything that the charter marks as the owner's, and every blocked area | Money, logins and safety are never a model's call |
| A step that failed again after the next-best model tried it, or when no allowed model is left | Trying on would only cost |
| A step that stays unproven | Accept it, try again, or withdraw it |
| Money: the limit is reached or would not cover the next step. A provider or a mode has to change | Only the owner spends |
| The record contradicts its sources | It is never repaired in silence |
| Two requirements contradict each other, or the brief does not say what should happen | The agent would otherwise guess |
| Whether finished work is right, where a blind judgement is planned | The verdict stays hidden until the owner has judged |

**It does not ask** which model to use, whether to try again within the fixed number of tries, or about anything that a signed line already answers. Before it asks, it looks for an earlier answer that covers the case.

**How it asks:** questions that do not block each other are collected and asked together. Each shows what is asked, what happens with each answer, and a suggestion with its reason where a fixed rule gives one. A notice
tells the owner that a build waits, without any detail of the project. Work that does not depend on the answer goes on.

## What could be wrong while every check passes?

- **The charter says what the owner wrote and not what they meant.** Only the owner's reading can find that, so the charter stays short and shows where each line comes from.
- **The plan covers every requirement and is still a bad plan,** for example by building the hardest part last. Only whole builds show that.
- **Stage 7 finds only what the charter names.** What the owner never thought of stays missing. The questions of stage 2 are the only place for it.
- **The owner signs without reading,** because there is too much to sign. So the tool counts what it asks, and a plan with more than a set number of lines to sign is split.

## What can be built when

| Before the sealed score, without the card | After it |
|---|---|
| The start checks of stage 5 | The questions of stage 2 and the planner of stage 4, with a real model, and their tests |
| Questions in one batch, and the notice | Acting on a verdict in stage 6 |
| The report of stage 9 | Stage 7 with a real model, and its bar |
| The fixed form of a note, and the code that drops a note without a line of the charter | The estimate of stage 5 for quality |

**Order of the experiments** stays as in the [research plan](research-plan.md#order): understanding the brief, then planning, then finding gaps. Each has its prediction and bar there. Stage 7's second reading, "what could be better", has no bar yet. Its measure would be the share of
notes that the owner acts on, with at least 59 notes from at least 10 projects before anything is claimed.
