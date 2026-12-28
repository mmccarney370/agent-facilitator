# Incident reports

One report for each defect or mistake that taught us something: what went wrong, why, the fix, and
the test that stops it coming back. Things we learned about how agents behave are in
[discoveries](../discoveries/README.md).

**Before changing an area, read its reports here.**

Write one when a problem weakened a safety measure, could have produced a wrong result, cost real time,
or could easily happen again somewhere else. Skip small or obvious faults: a test and a clear commit
message are enough for those.

| ID | What went wrong | Date | Status |
|---|---|---|---|
| [BLAMED-CHECK](BLAMED-CHECK-broken-work-was-blamed-on-the-check.md) | Broken work was blamed on the check | 2026-12-21 | Fixed before use |
| [EMPTY-RUNS](EMPTY-RUNS-failed-starts-were-counted-as-wrong-work.md) | Failed starts were counted as wrong work | 2026-12-21 | Fixed |
| [SELF-APPROVE](SELF-APPROVE-the-agent-approved-its-own-edits.md) | The agent approved its own edits | 2026-12-21 | Fixed |
| [SHARED-MACHINE](SHARED-MACHINE-our-jobs-ignored-other-work-on-the-machine.md) | Our jobs ignored other work on the machine | 2026-12-21 | Fixed |
| [MOVING-VERSION](MOVING-VERSION-a-passed-model-would-look-untested.md) | A model that passed would have looked untested | 2026-12-22 | Fixed before use |
| [STUCK-RECORD](STUCK-RECORD-the-owners-answer-looked-like-a-wrong-record.md) | The owner's answer looked like a wrong record | 2026-12-21 | Fixed before use |
| [LOST-DOUBT](LOST-DOUBT-work-that-was-held-back-counted-as-done.md) | Work that was held back counted as done | 2026-12-22 | Fixed before use |
| [MENDED-UNPROVEN](MENDED-UNPROVEN-a-right-fix-could-not-be-proven.md) | A right fix could not be proven | 2026-12-22 | Fixed before use |
| [SILENT-SUITE](SILENT-SUITE-older-tests-passed-without-running.md) | Older tests passed without running | 2026-12-22 | Fixed before use |
| [HIDDEN-CLOUD](HIDDEN-CLOUD-a-cloud-model-passed-as-a-local-one.md) | A cloud model passed as a local one | 2026-12-22 | Fixed before use |
| [STUCK-MODEL](STUCK-MODEL-a-failing-server-looked-like-a-weak-agent.md) | A failing server looked like a weak agent | 2026-12-22 | Cause open, guarded |
| [KEY-IN-PROJECT](KEY-IN-PROJECT-a-key-would-have-gone-into-the-container.md) | A key would have gone into the container | 2026-12-23 | Fixed before use |
| [UNITTEST-LOST](UNITTEST-LOST-good-checks-were-thrown-away.md) | Good checks were thrown away | 2026-12-23 | Open |
| [SLOW-CHECKS](SLOW-CHECKS-our-checking-used-up-the-agents-time.md) | Our checking used up the agent's time | 2026-12-23 | Partly fixed |
| [TITLE-STALL](TITLE-STALL-naming-the-session-held-up-the-work.md) | Naming the session held up the work | 2026-12-21 | Fixed |
| [CUT-OFF-LOST](CUT-OFF-LOST-a-normal-time-limit-looked-like-a-server-fault.md) | A normal time limit looked like a server fault | 2026-12-25 | Open |
| [FIRST-MINUTE](FIRST-MINUTE-a-check-was-skipped-after-a-restart.md) | A check was skipped in the first minute after a restart | 2026-12-25 | Fixed before use |
| [SETTLED-CASE](SETTLED-CASE-an-open-case-vanished.md) | An open case vanished when the charter was written again | 2026-12-25 | Fixed before use |
| [TURNED-WORDS](TURNED-WORDS-a-quote-could-say-the-opposite.md) | A quote could say the opposite of what the owner wrote | 2026-12-25 | Fixed before use |
| [FROZEN-LINE](FROZEN-LINE-a-helper-line-changed-the-frozen-verifier.md) | A helper line for the page changed the frozen verifier, and no test noticed | 2026-12-26 | Fixed before it was published |
| [SHIFTED-STEPS](SHIFTED-STEPS-a-changed-plan-was-not-built.md) | A step that changed after it was built was skipped, and a new one in front counted as built | 2026-12-26 | Fixed |
| [OTHERS-MODEL](OTHERS-MODEL-our-own-checks-disturbed-the-model-server.md) | A push threw out a model that other work was using, and a test asked model servers that are not ours | 2026-12-26 | Fixed |
| [PUSH-BESIDE-TRIES](PUSH-BESIDE-TRIES-our-tests-ran-beside-a-timed-try.md) | A push ran the full tests beside an agent's try that had only 5 minutes | 2026-12-26 | Fixed |
| [ANSWER-KEY](ANSWER-KEY-wrong-work-counted-as-right.md) | Our own answer key called wrong work right, so the claim that the verifier meets its bar is in doubt | 2026-12-27 | Corrected. The exam is still to come |

## Writing a report

Name the file `ID-what-went-wrong.md` and use these headings: Problem, Root cause, Fix, Verification,
Lesson, and Open if anything is left. Keep to what was seen and measured. Name the test that now guards
against it, or say plainly that there is none. Add a row to the table.

Include our own mistakes, not only the code's. Leave out personal details, keys and the names of private
projects.
