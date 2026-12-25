# Did large downloads cut off more of the sealed tries?

**No sign of it, but a change of up to 12 points can't be ruled out.** The owner downloaded many models while the agents worked on the sealed set, and the
agents have a limit of 5 minutes for each try. A slower computer could have cut off more of them. On 25 December 2026 the owner asked for this check, with
counts only. Nothing was graded, run again or thrown out for it.

| Tries with a limit of 5 minutes | Cut off |
|---|---|
| Before the downloads | 108 of 529, 20.4% |
| During them, 24 December 15:11 to 25 December 07:01 | 66 of 291, 22.7% |
| After them, until 08:00 on 25 December | 5 of 19, too few to say anything |

- **During against before:** 2.3 points more, and with 95% confidence between 7 fewer and 12 more. Whole tasks are drawn for this, because the tries at one task are alike.
- **Each agent alone:** Gemma 13.1% before and 15.3% during, Qwen 27.5% and 30.5%.
- **The most traffic went with the fewest cut-offs:** 2 of 69 while more than 60 MB came in a second, and 45 of 156 while it was under 10. That speaks against a slowdown.
- **It proves little by itself.** Each batch has other tasks, and batches differ far more than the periods do: from 2 of 60 to 22 of 60. Almost all of the heavy traffic fell on one batch, which may simply be easier.

The times come from the system's log and the traffic from its own statistics. The owner's drive was not read. `cutoffs.py` prints the counts again. **It runs once more when all tries have ended,** because only then are there enough tries after the
downloads.
