# Discoveries

Detailed write-ups of what we have learned about how coding agents behave, and how to supervise them.
Defects in our own work are in [incident reports](../incidents/README.md).

| ID | What we found | Date | Confidence |
|---|---|---|---|
| [CANCEL-KEEPS-CHANGES](CANCEL-KEEPS-CHANGES-a-cancelled-turn-can-still-change-files.md) | A cancelled turn can still change files | 2026-12-21 | Seen in 3 of 3 runs |
| [FALSE-CLAIMS](FALSE-CLAIMS-failed-work-is-reported-as-finished.md) | Failed work is reported as finished | 2026-12-21 | 38 of 39 wrong runs, on fifteen tasks we wrote, with one model |
| [BROKEN-PROMISE](BROKEN-PROMISE-a-check-of-a-written-promise-found-it-was-false.md) | A check of a written promise found that the promise was false | 2026-12-21 | Confirmed by running it, in one project |
| [ONE-BAD-CHECK](ONE-BAD-CHECK-one-wrong-check-condemns-all-correct-work.md) | One wrong check condemns all correct work | 2026-12-21 | Seen with two small reviewer models |
| [UNPROVEN-MEANS-UNTESTED](UNPROVEN-MEANS-UNTESTED-most-requirements-never-got-a-fair-check.md) | Most requirements never got a fair check | 2026-12-21 | One small reviewer model, six tasks |
| [SHARED-MISTAKES](SHARED-MISTAKES-two-model-families-wrote-the-same-wrong-checks.md) | Two model families wrote the same wrong checks | 2026-12-21 | Two models, two tasks |
| [READ-ONLY-SILENT](READ-ONLY-SILENT-some-commands-never-ask.md) | Some commands never ask | 2026-12-21 | Confirmed by test |
| [REFUSAL-DIFFERS](REFUSAL-DIFFERS-agents-react-differently-to-a-refusal.md) | Agents react differently to a refusal | 2026-12-21 | Confirmed by test |

## Writing one up

Name the file `ID-what-we-found.md` and use these headings: Summary, Evidence, Why it matters, What we
changed, and Limits. Link to the data or test behind every number. State the sample size and how sure we
are. Record negative results too. If a later result contradicts a discovery, update its page and say so.
