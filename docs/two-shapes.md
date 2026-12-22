# Who starts the work: a long session with verified stops

**Status: decided by the project owner on 21 December 2026.** One long coding session runs inside the
facilitator's container, and must pass verification at every stopping point.

## Four conditions

1. **The facilitator owns the stop.** It starts verification from outside the container every time the
   session's turn ends. The session has no way to start, skip, configure or end it, and gets no further
   message until there is a verdict.
2. **Work between stops is capped.** A stop is forced after a set time or a set number of changed lines,
   whichever comes first. The facilitator does the timing and counting itself, from outside the container,
   and never asks the session. The first values, 45 minutes and 400 lines, are guesses to be tuned from the
   times recorded at each stop.
3. **Every verified stop is a commit.** The facilitator makes it, in a repository the session cannot see,
   so one bad stretch can be rolled back without losing the rest.
4. **A stuck session is restarted.** The new one starts from the last verified commit with a clean summary.
   Code builds that summary from the facilitator's own records, not from the old session's account.

## When a requirement could not be tested

The verdict is then "unproven". The step goes back once, asking for the missing tests. If it is still
unproven, it is committed with the mark `[unproven]` and the build goes on. The final report lists every
marked step for the owner. A test that the session wrote does not clear the mark by itself, because the
session would then be judging its own work.

## Shadow mode comes first

The verifier's known weakness is rejecting correct work. On a new project it therefore starts in shadow
mode: it judges and records every stop, but the session is told nothing and the verdict changes nothing.
The default in the code is shadow mode, so acting has to be switched on.

**The rule for acting, set with the owner before any real stop was judged** (`core/trust.py`). Both must hold:

- **The setup is good in general.** It has passed the sealed set, across many projects: with 95% confidence it calls
  fewer than 1 in 20 wrong pieces "done".
- **It can be trusted on this project.** This comes from the project's own work and says nothing about any other:
  - At least 20 correct stops judged, with no more than 1 in 20 rejected.
  - Of the real wrong stops, fewer than 1 in 5 called done, with 95% confidence, and at least half caught. The count is
    looked at after every stop, so that takes 17 with none called done, 29 with one or 40 with two.
  - Faults planted in copies of the project's own verified work, among all that change what it does: a test that holds
    however often one looks shows with 95% confidence that fewer than 1 in 20 are called done. That takes 74 without a
    miss, or 123 with one.
  - Of those, the ones that got past the project's own tests and the owner's examples: the same bar as for real wrong
    stops. Fewer than 1 in 5 called done, at 95%, and at least half caught.

**Why the 1 in 20 is about all planted faults:** it is a bar for the whole tool, and those tests are part of the tool.
Work that breaks them never counts as finished. The sealed set counts all wrong work in the same way. But good tests
alone could then meet it, with a verifier that notices nothing. So the faults that got past the tests have a bar of
their own, the one for real stops, which leave out what the tests caught too. Both numbers are always reported.
*Decided on 21 December 2026, before any score. Until then the 1 in 20 was about the second kind alone.*

**A fault that got past the tests may be something the task never settled,** and code cannot tell. The owner is asked
about every one of them, caught or missed, without seeing the verdict. "Wrong" makes the case an example for the owner
to approve with the step's text. "Either is fine" drops the case, whatever the verdict was. If the old result is wrong
as well, the finished work needs a fix. Until it is settled, a case counts as called done, even if the verifier caught
it. So the score is never too good, and it gives no verdict away. The number that waits is reported.

Planted and real faults are reported apart and never added up, because planted ones may be easier. "Unproven" is
neither a catch nor a miss.

- Afterwards it keeps counting. If it rejects more than 3 of the last 30 correct stops, or calls done more than 1 of the
  last 20 real wrong stops or of the last 20 planted faults, it goes back to shadow mode and has to earn its place again
  from zero. The real stops alone never prove the stricter 1 in 20.
- Changing the verifier starts the count again.

**Who decides what was right** (`core/labels.py`):

- The project's own older tests settle a stop as wrong if they break. Passing them settles nothing, because
  they do not cover the new step.
- Tests that the owner approved for the step, and that neither the session nor the verifier saw, settle it
  either way.
- The owner judges the rest from a short summary, one requirement at a time. The verdict is shown only after
  the answer is saved.
- A miss counts only if the owner notices it, so stops that the verifier called done need the most care.
  Pointing them out would give the verdict away, so every stop is judged with the same care.
- Tests written by the session are never used.

A stop that broke the older tests does not count towards the 20 wrong ones. The verifier runs those tests
itself, so it would catch every one of them and prove nothing about the checks it writes.

## Standing rules

A project has rules that hold at all times, such as "these packages never import each other". They are not
part of any step, so a verifier that only checks steps would miss them. The owner writes them in a
[charter](../src/facilitator/policy/charter.py), a file kept outside the session's folder. It is checked at
every stop:

| Kind of rule | Who decides | What happens |
|---|---|---|
| Blocked | Plain code | The change is thrown away and the run ends. No step can allow it. Blocked files that exist are also mounted read-only |
| Guarded function | Plain code | Any change is blocked. The owner may approve one move, unchanged, to a file of its own, and that file is then blocked |
| Promise, run as a script | The project's own code, in a container | Breaking one is treated like touching something blocked, even in an approved change. One that failed before the work is reported to the owner instead |
| Owner decides | Plain code | The run ends with the change uncommitted, unless the owner approved that area for the step |
| Command only the owner runs | Plain code | Refused if the session asks first. If it tried to run one, the run ends for the owner to look at. No step can allow it |
| Can be linted | Plain code | A finding, sent back like a failed check. Only new breaches count |
| Found by a [detector](../lessons/README.md) | Plain code | A finding, sent back like a failed check. Off unless the charter names it. Only new ones count |
| Needs reading | A model's notes | Shown to the owner. They decide nothing, because we have not measured how often they are right |

Two common promises have a short form, which the tool turns into a script: `tighten`, for a limit that may be
made stricter but never looser, and `fails_closed`, for a safety step that must refuse, and not report success,
when something it relies on breaks.

All but the last three also apply in shadow mode. Changes to files are also looked for while the session works,
not only when it stops. The session can also end its turn with "NEEDS OWNER:" and a question.

**What this does not do.** The checks read paths, text and the commands that the session reports, so code can be
written to get past them. A real
order is out of reach for another reason: the container has no network and no broker login, and nothing leaves
the run's record unless the owner takes it.

## Private projects

- The session gets a copy of one commit, with no history and nothing that git ignores. The copy is searched
  for secrets, and refused if it has any.
- The model must run on this machine. Sending the code to a model elsewhere needs the owner's explicit yes,
  and the facilitator refuses to start without it.

## What was considered

| | New worker for each step | Session reports to the facilitator | **Chosen: long session in the container** |
|---|---|---|---|
| Worker's memory | Lost between steps | Kept | Kept, and reset when it is stuck |
| Isolation | Container | None: it may hold your files and logins | Container |
| Can it skip a check? | No | Yes, unless something blocks it | No |
| Changes during checking | None | Possible | None: the container is frozen while a copy is taken |
| Permission requests | Answered by the facilitator | Answered by you | Answered by the facilitator |
| Main risk | Lost context | Trust | Drift in a long session |

## What it costs

The session must be started by the facilitator, and not in an ordinary terminal. One started elsewhere
cannot be stopped or contained, so it is not supported.

## What the evidence says to watch for

- A cancelled turn can still have changed files, so a forced stop is
  [verified like any other](discoveries/CANCEL-KEEPS-CHANGES-a-cancelled-turn-can-still-change-files.md).
- Codex ends its turn when it is refused something. That
  [is not a finished step](discoveries/REFUSAL-DIFFERS-agents-react-differently-to-a-refusal.md).
- Codex runs with its own command sandbox off in our container and then asks for nothing, so the
  container is the only protection. It must stay strict.
