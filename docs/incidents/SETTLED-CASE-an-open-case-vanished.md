# SETTLED-CASE: an open case vanished when the charter was written again

**Report ID:** SETTLED-CASE · **Date:** 2026-12-25 · **Status:** fixed before use
**Found:** by ourselves, while the planner's command was split for [the interface](../interface.md). The old and the new version went through the same made-up sessions, and one line was missing in the old one.

## Problem

Two lines of a charter can leave a case open. For the example with the shared costs, one is: who pays the odd cent if a bill in another currency is split by exact amounts? The planner finds such a case and suggests what happens then. The suggestion becomes a line of the charter.

**When the charter was written again, that line was gone, and nothing said so.** It happened after going back from the steps, and after changing an answer. The charter then said that all pairs of lines had been looked at and that no case was open. The owner could have signed it.

## Root cause

- The planner remembers which pairs it has looked at, so that the model isn't asked twice. A pair with an open case is looked at again after the suggestion is there. Then the suggestion settles it, and it was remembered as "no case".
- A new charter begins without that suggestion. But the pair was still remembered as "no case".
- Our test for open cases wrote each charter only once.

**A second fault of the same kind:** decisions about such lines got their number by counting. If one was taken back, the next one could get a number that was still in use, and take the place of that decision.

## Fix

- A pair that ever left a case open is looked at again in every new charter.
- A decision gets a number that no other one has.
- Going back to the charter no longer writes it again. It shows the one that was signed.

## Verification

- `test_a_case_is_not_forgotten_when_the_charter_is_written_again` and `test_a_decision_never_takes_the_place_of_another_one`. Both notice if the fix is taken out.
- 220 made-up sessions give the same pages and files in the old command with this fix and in the new one.

## Lesson

**What is remembered has to say what it rested on.** "Looked at, no case" was only true together with a line that could go away.

## Open

**A pair can also be "no case" because of a third line, from the start.** If that line goes away later, the pair is not looked at again. Our scripted model never does this, and a real one may. We could have the model name the line that settles a case, so that the pair is looked at again without it. To be decided when a real model writes charters.
