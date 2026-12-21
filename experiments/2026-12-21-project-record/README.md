# Does plain code find errors in the project's record?

**Built on 21 December 2026. Not scored yet.** The question, prediction and bar are in the
[research plan](../../docs/research-plan.md). We score one study at a time, and this one waits for the second solutions.

**Amended on 21 December 2026, before any score.** A record can match its sources while the project is not finished. The
study now also asks whether the sources support the claim, with six groups of cases. The numbers below are from before
that. See the research plan.

## How it works

The code under test is `facilitator.core.record`. It works the project's record out again from the charter, the plan, the
owner's decisions, the commits and the check results. Then it compares that with the stored record and with the next
action.

- **Twelve projects** with different histories, 92 stops in all (`projects.py`). Their true record is kept event by
  event by other code, so the check is not compared with itself.
- **Planned errors:** 20 kinds, 1,117 cases (`planned.py`). Two kinds are pairs that hide each other or agree.
- **Random errors:** 600 cases, made by code that knows nothing about the record or the check (`mutate.py`).
- **Clean stops:** 92 cases, which must raise no alarm.
- **Random changes to the sources:** 600 cases. These are reported but not judged. They show which sources can be
  changed without anyone noticing.

Many of these cases are alike, so the bar of 59 is easily passed in number. What counts is that no kind of error is
missed. A miss, a crash or a false alarm is listed with its project and stop.

## What we know before the score

One more project, `practice`, is for finding faults in this code and is never scored. While building we found:

- If the owner changed a finished step and approved the new text, the old result still counted. A result now names the
  text it was checked against, so the step has to be done again.
- Some changes to the sources leave no trace, such as a removed decision that a later one had replaced. The record is
  still right then, but the history is not. Recording every decision has to protect against that.

**Limits:** the projects are made up and small. The check shows that the record fits its sources. It cannot show that
the sources are true, or that the work is right. A record that is compared field by field should catch every change to
it, so a perfect score would prove that the code does what it should, and no more.

## How to run

```sh
cd experiments/2026-12-21-project-record
python run_record.py practice
python run_record.py count      # how many cases, without running the check
python run_record.py score
```
