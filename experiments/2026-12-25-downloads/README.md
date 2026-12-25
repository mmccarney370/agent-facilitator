# Did large downloads cut off more of the sealed tries?

**No sign of it, but a change of up to 11 points can't be ruled out.** The owner downloaded many models while the agents worked on the sealed set, and the
agents have a limit of 5 minutes for each try. A slower computer could have cut off more of them. On 25 December 2026 the owner asked for this check, with
counts only. Nothing was graded, run again or thrown out for it.

As of 25 December, 09:13. This run has 840 planned tries, at the 140 tasks of batches 2 to 15: 2 agents, 3 tries each. **752 different ones are done and 88 are left.** None is counted twice. 4 were thrown out by the rules for a stuck
server or a busy computer. They were done again and are not in here.

| Sealed tries | Cut off |
|---|---|
| Before the downloads | 90 of 429, 21.0% |
| During them, 24 December 15:11 to 25 December 07:01 | 66 of 291, 22.7% |
| After them, so far | 8 of 32, too few to say anything |

- **During against before:** 1.7 points more, and with 95% confidence between 8 fewer and 11 more. Whole tasks are drawn for this, because the tries at one task are alike.
- **Each agent alone:** Gemma 13.3% before and 15.3% during, Qwen 28.3% and 30.5%.
- **The most traffic went with the fewest cut-offs:** 2 of 69 while more than 60 MB came in a second, and 45 of 156 while it was under 10. That speaks against a slowdown.
- **It proves little by itself.** Each batch has other tasks, and batches differ far more than the periods do: from 2 of 60 to 22 of 60. Almost all of the heavy traffic fell on one batch, which may simply be easier.

**Corrected on 25 December 2026.** The first version of this table said 108 of 529 before the downloads. It had counted 100 tries that are no part of the 840: those at the ten tasks of batch 1. They are in
the sealed set too, but they were over and graded on 23 December. So the sum was 839 while the tries were still running. A reviewer noticed that it could not be right. The script now takes batches 2 to 15 only, and prints how many different planned tries are done,
how many are left and how many are counted twice.

The times come from the system's log and the traffic from its own statistics. The owner's drive was not read. `cutoffs.py` prints the counts again. **It runs once more when all tries have ended,** because only then are there enough tries after the
downloads.
