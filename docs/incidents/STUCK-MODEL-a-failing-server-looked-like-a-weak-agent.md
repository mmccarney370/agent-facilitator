# STUCK-MODEL: a failing server looked like a weak agent

**Incident ID:** STUCK-MODEL · **Date:** 2026-12-22 · **Status:** the cause is open, and both places where it did harm are guarded

## Problem

An agent with a local model (Gemma 4 12B) tried ten tasks twice and changed nothing in any of the 20 tries. We wrote that it was
slow on this card. In fact most tries consisted of one good reply and then about nine failed requests.

## Root cause

Not proven. **What we know since 26 December 2026:** the loaded model had gone bad. From then on it wrote `<unused49>`, a word without meaning, again and again, whatever it was asked. It stands 101 times in a row in 14 of the 20 tries. Then the server ended the reply, because the model repeated itself. On 26 December, the same word came back in the planner's trials, with the same model. Once it was loaded afresh, the same question worked, with the same seed.

This is what we saw on the first day:

- The model repeated itself, and the server ended the reply with an error. The agent asked again, with growing pauses, until the
  time was up.
- It began about six minutes after the model was loaded, and then hit every try for 47 minutes, until the model was unloaded.
- The same model, tasks and settings gave no such failure in 16 tries that evening. So the model alone does not explain it.
- Turning off speculative decoding, or having the prompt read anew, could not be judged: the fault did not come back.

Our own part: we had listed this error as an agent's own mistake, so that struggling tries would not be thrown away. That is right for
one such error. We did not consider that it could be the state of the server, and the number of failures stood in the results unread.

## Fix

When requests keep failing, the model is loaded again and gets the same request. If it works then, the server was at fault. If not, it counts against the model.

- **The sealed tries** have done this since 23 December. It was needed three times, in batches 9, 11 and 14.
- **The planner** has loaded the model afresh after each error of the server since 26 December. Our first repair there, on the same day, only tried another seed, and that did not help.
- **The sealed run** has [a rule of its own](../../experiments/2026-12-22-sealed-set/README.md#if-the-model-server-goes-bad), written before it starts. Without it, one such fault could have made every later task count as unproven.

## Verification

- `tests/test_sealed_server.py`: with a stand-in server that goes bad halfway, the sealed run gives the same results as with a healthy one. With the older schedule, 5 of 6 tasks were lost.
- `tests/test_planner_local.py`: after an error, the model is loaded afresh and the same question is asked again.

## Lesson

The same number of failures in try after try is a sign of a machine, not of a model. Look at the errors before explaining a result.

## Open

- The cause. It has only been seen with Gemma 4 12B, between 2 and 27 minutes after loading, with long and with short questions.
- A model that has gone bad and writes nonsense without an error is noticed by nobody.
- The facilitator itself does not notice this either. It would call such a worker stuck.
