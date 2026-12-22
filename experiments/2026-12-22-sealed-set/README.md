# The sealed set: does the verifier hold up on tasks nobody tuned it on?

**Status: being prepared. No sealed task exists yet, and nothing here has run.**

The verifier met its bar on [our own small tasks](../2026-12-21-second-solution/README.md#result). That is not yet
confirmed. This set is used once to confirm it or not.

## Amendment to the setup, 22 December 2026, before it is frozen

It is allowed because no sealed task exists yet. The owner decided all three points.

1. **A reply that cannot be used is asked for once more.** In the last run 13 of 96 replies were rejected, and that
   caused the only miss. Now a solution or trial that is missing, cannot be read, names none of the task's files or has no
   `trial` is asked for again, once, with 5000 added to the seed. Both replies are kept. The question, the voting rule and
   the thresholds stay the same. A solution that can be read but fails an approved example is not asked for again, because
   that would be choosing solutions by their result.
2. **The primary rule is the strict one, which real projects use.** Work without a second opinion is "unproven". A
   requirement also needs usable checks from at least two groups. The main rule of the last run is reported next to it.
3. **Then everything is frozen:** the model's digest, the server's version and settings, the prompts, the seeds, the code and
   the container image. Each gets a fingerprint, and the sealed run refuses to start if one differs.

### Check of the retry

It runs on the 13 rejected replies of the last run and nothing else. **It tests the script and is not a new score.** We
report how many become usable, and for a trial also whether it gives results on our own right answer.

**Prediction:** 9 to 12 of the 13 become usable. The one that never came, a solution for `runs`, is the least likely.
