# Does the project's record tell the truth?

**Built on 21 December 2026. Not scored yet.** The question, prediction and bars are in the
[research plan](../../docs/research-plan.md). We score one study at a time, and this one waits for the second solutions.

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

## How to run

```sh
cd experiments/2026-12-21-project-record
python run_record.py practice
python run_record.py count      # how many cases, without running the check
python run_record.py score
```
