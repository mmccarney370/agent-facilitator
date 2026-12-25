# Did large downloads cut off more of the sealed tries?

**No sign of it, but a change of up to 11 points can't be ruled out.** The owner downloaded many models while the agents worked on the sealed set, and the
agents have a limit of 5 minutes for each try. A slower computer could have cut off more of them. On 25 December 2026 the owner asked for this check, with
counts only. Nothing was graded, run again or thrown out for it.

Final, after the last try on 25 December, 13:31. This run has 840 planned tries, at the 140 tasks of batches 2 to 15: 2 agents, 3 tries each. **All 840 are done.** None is counted twice. 4 were thrown out by the rules, for a stuck
server or for the owner's own work. They were done again and are not in here. A fifth was thrown out by mistake. It counts again, and its second try doesn't.

| Sealed tries | Cut off |
|---|---|
| Before the downloads | 90 of 429, 21.0% |
| During them, 24 December 15:11 to 25 December 07:01 | 66 of 291, 22.7% |
| After them | 17 of 120, 14.2% |

- **During against before:** 1.7 points more, and with 95% confidence between 8 fewer and 11 more. Whole tasks are drawn for this, because the tries at one task are alike.
- **After them it was lower, but that proves little:** these are only two batches, with 12 of 60 and 5 of 60.
- **Each agent alone:** Gemma 13.3% before, 15.3% during and 6.7% after. Qwen 28.3%, 30.5% and 21.7%.
- **The most traffic went with the fewest cut-offs:** 2 of 69 while more than 60 MB came in a second, and 45 of 156 while it was under 10. That speaks against a slowdown.
- **It proves little by itself.** Each batch has other tasks, and batches differ far more than the periods do: from 2 of 60 to 22 of 60. Almost all of the heavy traffic fell on one batch, which may simply be easier.

**Corrected on 25 December 2026.** The first version of this table said 108 of 529 before the downloads. It had counted 100 tries that are no part of the 840: those at the ten tasks of batch 1. They are in
the sealed set too, but they were over and graded on 23 December. So the sum was 839 while the tries were still running. A reviewer noticed that it could not be right. The script now takes batches 2 to 15 only, and prints how many different planned tries are done,
how many are left and how many are counted twice.

The times come from the system's log and the traffic from its own statistics. The owner's drive was not read. `cutoffs.py` prints the counts again. It ran for the last time after all tries had ended.
