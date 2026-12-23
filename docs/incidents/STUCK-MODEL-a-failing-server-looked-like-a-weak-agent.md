# STUCK-MODEL: a failing server looked like a weak agent

**Incident ID:** STUCK-MODEL · **Date:** 2026-12-22 · **Status:** open

## Problem

An agent with a local model (Gemma 4 12B) tried ten tasks twice and changed nothing in any of the 20 tries. We wrote that it was
slow on this card. In fact most tries consisted of one good reply and then about nine failed requests.

## Root cause

Not proven. This is what we saw:

- The model repeated itself, and the server ended the reply with an error. The agent asked again, with growing pauses, until the
  time was up.
- It began about six minutes after the model was loaded, and then hit every try for 47 minutes, until the model was unloaded.
- The same model, tasks and settings gave no such failure in 16 tries that evening. So the model alone does not explain it.
- Turning off speculative decoding, or having the prompt read anew, could not be judged: the fault did not come back.

Our own part: we had listed this error as an agent's own mistake, so that struggling tries would not be thrown away. That is right for
one such error. We did not consider that it could be the state of the server, and the number of failures stood in the results unread.

## Fix

None yet. Proposed: when requests keep failing, the model is loaded again and gets the same request. If it works then, the server was
at fault and the try is repeated. If not, it counts against the agent.

## Verification

There is no test yet.

## Lesson

The same number of failures in try after try is a sign of a machine, not of a model. Look at the errors before explaining a result.

## Open

- The cause.
- The facilitator itself does not notice this either. It would call such a worker stuck.
