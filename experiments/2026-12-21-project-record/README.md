# Does the project's record tell the truth?

**Result: both parts meet their bar, on cases that we made ourselves.** Scored once, on 21 December 2026, with the code
frozen at commit `120d730`. The question, prediction and bars are in the [research plan](../../docs/research-plan.md).

| Part 1: the record matches its sources | Found | Of |
|---|---|---|
| Planned errors, 22 kinds | 1,499 | 1,499 |
| Random errors | 600 | 600 |
| False alarms on clean stops | 0 | 116 |

| Part 2: the sources support the claim | | Of |
|---|---|---|
| Not finished, and the right reason or next action given, 18 kinds | 392 | 392 |
| Really finished, and allowed to say so | 12 | 12 |

**How much this shows:** that the code does what we meant it to, and little more. We wrote the code, the projects and the
cases, and fixed the code on a practice project until it passed. Reviews had found seven of the ways to be wrong in part
2, and each became a case only afterwards. So the cases say nothing about ways that nobody has thought of. It has not
been used on a real project.

**A gap we knew of when we scored it:** a step counts as done with only the owner's example passed, even if every check by
the model crashed or is missing. No case covers that. It goes into the next version, which is tested again as a new
version.

**Random changes to the sources**, reported and not judged: 530 of 600 were noticed. Two of the others made the check
crash instead of naming a problem. The other 68:

| Where | How many | Why it was not noticed |
|---|---|---|
| Owner's decisions | 27 | The same decision twice, or an older one that a later one had replaced. The record is right either way. In real use they come from a chain where any such change shows |
| The starting commit | 23 | Nothing depends on its name, files or message. In real use they come from git |
| Later commits | 5 | An undo note where there is no undo, an extra copy of a commit, or a goal's text. Also from git |
| Check results | 13 | A result stored a second time under a name that nothing uses |

The full output is in [`results.txt`](results.txt).

**Two later versions are below. [The second](#second-version-result) and [the third](#third-version-result) both missed.**

**What the second version was for:** A later review found that a project could not go on after the owner answered,
or after a run was cut off: [STUCK-RECORD](../../docs/incidents/STUCK-RECORD-the-owners-answer-looked-like-a-wrong-record.md).
None of the cases above goes on from a kept record, so the score did not show it. The next version adds cases that do, and
is scored on made-up projects that it has not seen. Its code is frozen only once that fault is fixed.

**Since the score:** the gap is closed in the code, with three new kinds of case: every check by the model crashed, every
one is missing, and only one group of them is left. A crash inside the check now counts as a problem, so the owner is asked. And a full pass now names the files that the
project started from. A full pass also runs the project's own tests, and work whose tests fail is never "finished", which is a fourth new kind of
case. This version has only been run on the practice project, so the numbers above do not cover it.

**Which of the 68 could matter on a real project?** One kind: other files at the starting commit, 9 cases. A full pass
checks the charter by comparing the project with those files. With other ones, something that was changed against the
rules could look as if it had always been so. That is what the new field closes, once a full pass has been made. The
rest change nothing that the tool decides:

| Not noticed | How many | On a real project |
|---|---|---|
| Other files at the starting commit | 9 | **Could matter.** Now noticed once there is a full pass |
| Name, message or notes of the starting commit | 14 | Nothing is decided from them |
| A decision repeated, or one that a later decision replaced | 27 | The owner's last word is the same. The chained history shows any such change |
| A later commit's message, an undo note without an undo, a copied commit | 5 | Nothing is decided from the first two, and git cannot hold the same commit twice |
| A check result stored again under an unused name | 13 | Nothing uses it |

The study has two parts, each with its own result:

1. **The record matches its sources.** An error in the record is found before the next action uses it.
2. **The sources support the claim.** The project is never called finished when it is not.

The second was added on 21 December, before any score, after a review found four cases that the first cannot see.

## How it works

The code under test is `facilitator.core.record`. It works the project's record out again from the charter, the plan, the
owner's decisions, the commits, the check results and the full passes. Then it compares that with the stored record and
with the next action.

**Twelve projects** with different histories have 116 stops in all, and all of them end finished (`projects.py`). Their
true record is kept event by event by other code, so the check is not compared with itself.

Part 1:

- **Planned errors:** 22 kinds, about 1,500 cases (`planned.py`). Two kinds are pairs that hide each other or agree.
- **Random errors:** 600 cases, made by code that knows nothing about the record or the check (`mutate.py`).
- **Clean stops:** all 116, which must raise no alarm.
- **Random changes to the sources:** 600 cases, reported and not judged.

Part 2 (`unsupported.py`): 18 kinds of cases in which the record is up to date and somebody says "finished". The right next
action was written by hand for each. All twelve finished projects must also be allowed to say so.

`python run_record.py count` gives the exact numbers. Many cases are alike, so the bar of 59 is easily passed in number.
What counts is that no kind is missed. Every miss, crash and false alarm is listed.

## What we found before the score

One more project, `practice`, is for finding faults in this code and is never scored. All of these are fixed:

| Found by | The record said "finished" or "done", and | Now |
|---|---|---|
| Building it | the owner had approved a new text for a finished step | A result names the text it was checked against |
| The review | later work had changed the files that an earlier step was checked on | One full pass on the last commit |
| The review | the owner had signed a new charter | Results name the charter, and finished steps are checked again |
| The review | a withdrawn step still had its code in | The owner decides whether to keep or remove it |
| The review | an undo held other files than the undo gives | We work out the files and compare, and an undo needs a check result |
| Rereading it | a withdrawn step still had its code in, and had been reworded | Code is followed on every version of the text |
| Rereading it | a step was unproven and nobody had accepted it | The owner accepts it, for one full pass |
| The practice project | a withdrawn step had been rewritten since | A withdrawal counts for one text, like an approval |
| The second review | every step read as not done, because the history's line hid the step's | One function writes and reads all the lines, and one test runs everything together |
| The second review | a step's own listed check had failed, or it listed none | The state is worked out from the checks, and is not a field |
| The second review | a removal had changed no files | Refused. Git also finds the lines that are left, for the owner to see |
| Fixing that | an undo or a removal could break the steps that stay | They are checked again with it |
| The practice project | failed checks on a removal were ignored | A result with checks that do not fit its kind is refused |
| Writing the cases | the owner had accepted a step unproven under the older charter | Accepting names the full pass that the owner saw |

**Limits**

- The projects are made up and small, and we wrote both the cases and the code. The holes above were found by asking what
  could be wrong, and none by the planned errors. So a perfect score would not mean that there are no more.
- A full pass is only as good as its checks. It cannot run a project's own test suite yet.
- What a removed step had deleted, or lines of it that were changed since, are not found.
- A session writes its evidence, but does not yet read the record to choose what comes next.
- A change to a source leaves no trace if nothing rests on it. The owner's decisions and every choice can now be kept in
  a chain (`facilitator.core.history`), where a missing or changed entry shows.

## Second version, 21 December 2026, before its score

**What is new in the code under test:** the changes listed above under "Since the score", and going on from a kept record.
It is frozen at commit `6faeeef`.

**What is new in the test:**

- **Twelve projects that the code has not seen**, in [more_projects.py](more_projects.py). They were written after the freeze. Until the
  score, only our own bookkeeping has run on them, to make sure that each one can end "finished". Parts 1 and 2 are the
  same as before on these projects, with the four newer kinds of case.
- **Part 3: a project goes on.** The record is kept at one random stop, and the next run starts at the same stop or a later
  one, with a real history file. If nothing was changed, it must go on: 40 cases for each project. If the past was
  changed, it must stop: ten kinds of change, five cases of each for each project. They are changes to the kept record,
  charter or plan, a lost commit, check result or full pass, and a decision that was removed, added or altered.

**Prediction:** all three parts are met, with no miss and no false alarm. The code and these cases come from the same
people, so a failure would mean a plain mistake.

**Rule:** as before, for each part: no miss among the judged cases, no false alarm, and enough cases for 95%
confidence. Scored once. Random changes to the sources are again only reported.

**What could be wrong while everything passes?** The cases are made up, and we wrote both sides. Nobody has shown that real
projects go through these events. Cut-off runs are not in here: they are tested with the real coordinator in
`tests/test_coordinator.py`. And part 3 knows only changes to the past that we thought of.

### Second version: result

**Missed, on all three parts.** Scored once, at commit `71cf13b`, with the code under test as it was at `6faeeef`. Our
prediction was wrong. The full output is in [`results-second.txt`](results-second.txt).

| Part | Result | Why |
|---|---|---|
| 1. The record matches its sources | 1,849 of 1,849 planned and 600 of 600 random errors found, but **2 false alarms** in 139 | One project |
| 2. The sources support the claim | 482 of 504, and **11 of 12** finished projects allowed to say so | The same project |
| 3. A project goes on | All 480 went on. **571 of 590** changes to the past were noticed | A fault in the test |

**Parts 1 and 2: a gap in the tool.** In the project "unproven, then proven", a step was committed as "unproven", worked on
again and then proven. The record calls that a mistake, because it only expects a second commit of a step after a check
that failed. Every miss in both parts comes from this one project. It also shows something missing in the tool: when it
asks whether to accept unproven work, the owner can say yes, but has no way to say "try again".

**Part 3: 19 of the 60 cases with an added decision were not what they claimed.** The added decision landed right after the
kept point. There it is simply a newer decision, and going on is right. In the other 41 the past really changed, and all
were noticed. The rule was no miss, so this part is missed too, and we do not correct the cases and score them again.

**Random changes to the sources**, not judged: 560 of 600 were noticed.

**What next:** the owner decides what may follow an "unproven" step. Then the code and the faulty case are fixed, and a third
version is scored on projects that are new again.

## Third version, 22 December 2026, before its score

**What is new in the code under test:** the owner can answer "try again" about an unproven step. The answer names the full
pass, allows two tries, and a second commit then needs that answer, changed files and proof. The code is frozen at commit
`c257eff`. Nothing under `src/` has changed since.

**What is new in the test:**

- **Twelve projects and three starts that are new,** in [third_projects.py](third_projects.py), written after the freeze. All of the projects have tries in them.
  Until the score, only our own bookkeeping has run on them. To have enough cases of each kind, a few text changes were
  moved between them.
- **A changed past is proven to be one.** Each case of part 3 is compared entry by entry with what the kept point knew, and
  only counts if that differs. An unchanged one has to be the same. One more kind of change: a try that is gone.
- **Part 4: every order.** An order nobody had thought of made the second version miss. So code now writes every order of
  up to 7 events, from three starts: the owner accepts, asks for another try, withdraws, approves, rewrites the step or changes the
  charter, and the tool tries, commits and checks. The bookkeeping decides what can happen, and not the code under test. After
  each one the record must raise no problem and give the right next action. Then a commit is added that nobody asked
  for, or a try that proves nothing, and that must be a problem.

**Can part 4 fail?** We put eight faults into the code, one at a time, on the practice project. Each was noticed, and one of
them was the gap of the second version.

**Prediction:** all four parts are met. We said so last time too, and were wrong.

**Rule:** as before. No miss among the judged cases, no false alarm, enough cases, scored once. Part 4 allows no wrong order.

**What could be wrong while everything passes?**

- The orders are about one step, up to 7 events. Two steps that are both tried again are only in the twelve projects.
- The bookkeeping and the code come from the same people, so both can share a mistake about what *should* happen.
- After the owner's answer "try again" was replaced by "accept", a proven commit would still be taken. The record cannot tell which
  came first. The coordinator does not make one. This is known and not tested.

### Third version: result

**Missed, on part 4 only.** Scored once, at commit `33b7211`, with the code under test as it was at `c257eff`. The full
output is in [`results-third.txt`](results-third.txt).

| Part | Result | |
|---|---|---|
| 1. The record matches its sources | 2,142 of 2,142 planned and 600 of 600 random errors found, no false alarm in 155 | Met |
| 2. The sources support the claim | 504 of 504, and 12 of 12 finished projects allowed to say so | Met |
| 3. A project goes on | All 480 went on, and all 630 proven changes to the past were noticed | Met |
| 4. Every order of answers and tries | **5 wrong of 54,584 orders.** All 8,150 commits that should be refused were | **Missed** |

**The five orders share one cause.** A step is withdrawn, and a full pass runs without it. Then it is approved again, and
a second full pass runs on the same commit. Both cover everything that has to be covered. The record names one of them, and
picks the one whose name sorts first. Our bookkeeping names the newest. **The next action was right in all five,** so
nothing would have gone wrong. But the owner's answers name a full pass, so which one the record means should not
depend on chance. The rule was no wrong order, so the part is missed, and we do not score it again.

Only code that writes every order could find this. None of the 36 projects in the three versions had it.

**Random changes to the sources**, not judged: 442 of 600 were noticed.

**What next:** the record should name the newest full pass, which needs an order of the passes that it can prove. After
that, a fourth version needs other starts.

## Fourth version, 22 December 2026, before its score

**What is new in the code under test:** each full pass names the one before it on the same commit. So their order can be
proven, and the record names the newest. If two claim the same place, or one is gone that a later one names, that is a problem. The code
is frozen at commit `f785639`.

**What is new in the test:**

- **Twelve projects and three starts that are new,** in [fourth_projects.py](fourth_projects.py), written after the freeze. All twelve
  projects have two or more full passes on one commit, because that is where the third version missed. Until the score, only our own bookkeeping
  has run on them. A few rewritten steps were added after the first count, which had too few cases of two kinds.
- Part 4 also says how many of its orders have two or more full passes on the last commit.
- **Every order from the starts that are used up is now in the normal test suite,** with all seven events. With six, the
  fault of the third version is not found. We put that fault back in, and four of these tests failed.

**Prediction:** all four parts are met. For part 4 we are about 85% sure, since each of the last two versions missed on an order.

**Rule:** as before, scored once. By the owner's decision, this is reopened afterwards only for a fault that shows in real use.

**What could be wrong while everything passes?** The same as for the third version. Also, if the newest full pass itself is lost, the sources
alone do not show it. Only the kept record and the history do, which part 3 tests.

### Fourth version: result

**Missed, on parts 1, 3 and 4, all from one cause.** Scored once, at commit `1b6fe20`, after the prediction had landed on GitHub. We
predicted that all four would be met. The full output is in [`results-fourth.txt`](results-fourth.txt).

| Part | Result | |
|---|---|---|
| 1. The record matches its sources | 2,306 of 2,306 planned and 600 of 600 random errors found. **5 false alarms in 177** | **Missed** |
| 2. The sources support the claim | 480 of 480, and 12 of 12 finished projects allowed to say so | Met |
| 3. A project goes on | All 609 changes to the past noticed. **5 of 480 unchanged projects were stopped** | **Missed** |
| 4. Every order of answers and tries | **14 wrong of 33,533 orders.** All 6,054 commits that should be refused were | **Missed** |

**The cause.** A full pass covers step A. Then A is withdrawn, a second full pass runs without it, and A is approved again,
with the same text and unchanged files. Now the first pass covers everything again, and the second does not.

- **The code** takes the newest full pass *that covers every step*, so the first one counts again and it says "finished".
- **Our bookkeeping** only ever looks at the newest one, so it wants another full pass.

**We had not decided which is right before the score, so this is a miss and stays one.** The code's answer is not a false "finished": the
pass that it names checked every approved step on these very files and under this charter. The cost of the other rule would be one more
full pass. The fault of the third version did not come back: 20,429 of the orders have two or more full passes on the last commit.

**Random changes to the sources**, not judged: 427 of 600 were noticed.

**The rule, decided by the owner after the score:** an older full pass counts if it checked every approved step, on the same
files and under the same charter, and no newer pass found a failure. That is what the code does. So our bookkeeping was
corrected, and all orders from the fourth version's starts are now in the test suite, with every stop of all four
versions' projects. **The score stays "missed".** To repeat a published result exactly, use the commit that it names.

**What next:** nothing here. By the owner's decision, made before this score, it is only reopened for a fault that shows in real
use. There is no fifth version, and tracking the project has not met its bar.

## How to run

```sh
cd experiments/2026-12-21-project-record
python run_record.py practice
python run_record.py count      # how many cases, without running the check
python run_record.py score      # the first version's projects
python run_record.py again      # the second version
python run_record.py third      # the third version
python run_record.py fourth     # the fourth version
```

**After the experiment, 22 December 2026:** a step's state now also rests on [second solutions and older tests](../../docs/incidents/LOST-DOUBT-work-that-was-held-back-counted-as-done.md).
So [`projects.py`](projects.py) gives each made-up result that evidence too, for the tests that still use it. The scores above are from
the commits named with them and stay as they are.
