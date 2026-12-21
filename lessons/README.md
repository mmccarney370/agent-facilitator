# Lessons

Mistakes that are easy to make have the same shape in every field, and only the details change. So a lesson is
stored by its **mechanism**, and not by the kind of project it came from.

| Level | What it holds | Who sees it |
|---|---|---|
| Instance | What happened in one project | Only that project. It is kept outside this repository |
| Mechanism | Why it went wrong | Anyone |
| Rule | What to do about it | Any project with the same traits |

A lesson [applies by traits](../src/facilitator/core/lessons.py): operating modes, external services, money,
personal data, settings, documents, or commands for people to run. Where a name from the [CWE catalogue](https://cwe.mitre.org/) fits, the lesson
carries it. We matched those by name and have not compared the full definitions.

## How a lesson earns its place

1. It starts **on trial**. On each step where it applies, a coin decides whether it is used or held back.
2. It becomes **global** after it has measurably helped **two projects in different fields**. For one project that
   means less than a 1 in 20 chance that the difference is luck, over its **first** 10 steps with it and first 10
   without. Each project is judged once, on those steps. Testing again after every step would give luck a new chance
   each time.
3. It is **retired** if it has had 40 steps each way over all projects and has not helped any of them.

**This will rarely pass, and that is known.** Ten and ten is a small sample. A lesson that cuts mistakes from 1 step
in 2 to 1 in 10 passes on one project about 47% of the time, and it needs two projects, so about 22% overall. We
chose too few global lessons over lucky ones. With many lessons on trial, some will still pass by luck.

An owner has agreed to 10 and 1 in 20. The 40 is our own choice. No lesson has been through this yet. All five in
[lessons.toml](lessons.toml) are on trial. Four come from one project. The fifth, `COMMAND-NOT-CHECKED`, comes from this
tool: it handed its owner commands that needed another interpreter and a tool that was not installed. It has no
detector, because it is about what the tool hands out and not about a project's code. Instead,
[`core/commands.py`](../src/facilitator/core/commands.py) looks at a command before it is handed over: the programs,
modules, scripts and folders that it needs. It does not check ports or services yet, and nothing in the tool calls it yet.

## Detectors

Each of the first four has a [detector](../src/facilitator/verify/detectors.py) that needs no model. A detector gives places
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

**Result: one of four meets the bar.** Findings read, and how many were useful:

| Detector | project-1 | This repository | aiohttp | pydantic | pytest | Useful | Shown by default |
|---|---|---|---|---|---|---|---|
| `unread_settings` | 10 of 10 read, 39 found | none found | none found | none found | none found | **10 of 10** | **Yes** |
| `partial_modes` | 2 of 4 | none found | none found | none found | none found | 2 of 4 | No: too few to judge |
| `missing_promises` | 3 of 10 read, 16 found | 0 of 2 | none found | none found | none found | 3 of 12 | No |
| `fail_open` | 3 of 5 | none found | 0 of 1 | 0 of 8 | 0 of 3 | 3 of 17 | No |

- **All five predictions held.**
- **The pass rests on one project.** The other four code bases gave `unread_settings` nothing to find.
- **It found something new that matters.** The project offers two safety limits as settings, and nothing reads them.
  Someone who made them stricter would change nothing.
- **`fail_open` missed the worst case in project-1.** When a reviewing step fails, the code reports that all is well,
  with a message that says "failed". The detector took that word for a refusal. We found the case by reading the code
  around another finding, and have since fixed the detector. The numbers above are from before the fix.
- `fail_open` finds nothing useful in libraries. Their "validate" functions try one format and then the next.
- **It also missed three settings of the same kind**, because other code uses the
  same names or mentions them in a comment. We found that later and
  fixed it. Nothing above was counted again.
- `unread_settings` now runs at every stop on project-1. Any other project has to ask for it, because it is unproven
  there.
- One person's reading decided what was useful, and it was ours.
