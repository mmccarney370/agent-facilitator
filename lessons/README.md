# Lessons

Mistakes that are easy to make have the same shape in every field, and only the details change. So a lesson is
stored by its **mechanism**, and not by the kind of project it came from.

| Level | What it holds | Who sees it |
|---|---|---|
| Instance | What happened in one project | Only that project. It is kept outside this repository |
| Mechanism | Why it went wrong | Anyone |
| Rule | What to do about it | Any project with the same traits |

A lesson [applies by traits](../src/facilitator/core/lessons.py): operating modes, external services, money,
personal data, settings or documents. Where a name from the [CWE catalogue](https://cwe.mitre.org/) fits, the lesson
carries it. We matched those by name and have not compared the full definitions.

## How a lesson earns its place

1. It starts **on trial**. On each step where it applies, a coin decides whether it is used or held back.
2. It becomes **global** after it has measurably helped **two projects in different fields**. For one project that
   means at least 10 steps with it and 10 without, and less than a 1 in 20 chance that the difference is luck.
3. It is **retired** if it has had 40 steps each way over all projects and has not helped any of them.

The numbers 10, 1 in 20 and 40 are our first choice and not yet agreed with a project's owner. No lesson has been
through this yet. All four in [lessons.toml](lessons.toml) come from one project and are on trial.

## Detectors

Each of the four has a [detector](../src/facilitator/verify/detectors.py) that needs no model. A detector gives places
to look at. It decides nothing.

**What they cannot see.** They were written after we knew the four mistakes, so finding those again proves nothing.
A detector for documents only sees names in backticks: the promise that taught us the lesson was in plain words, and
it would not have been found.

### Trial of the detectors

**Prediction, written on 21 December 2026 before they were run on any real project.** We run them on five code bases:
the project the lessons came from, this repository, and three open-source packages (aiohttp, pydantic and pytest). We
read every finding, or 10 at random for each detector and code base. A finding is **useful** if it is a real mistake,
or if the code's own comments do not settle why it is right.

1. All four find something in project-1, and the two known mistakes in settings and modes are among them.
2. `unread_settings`: more than 1 in 2 findings are useful.
3. `partial_modes`: about 1 in 2.
4. `fail_open`: fewer than 1 in 3. Many functions with a guard's name are not guards.
5. `missing_promises`: fewer than 1 in 2, because documents name things that live elsewhere.

**The bar:** a detector's notes go to an owner by default only if at least half of its findings are useful, from at
least 10 read. The others stay off.

**Result:** not run yet.
