# Does a stronger writer, or a vote, make the checks good enough?

**Status: done. No setup met our bar. The prediction was written before either model wrote a check for these
tasks.**

In the [unseen-tasks experiment](../2026-12-21-unseen-tasks/README.md), a small model wrote so few good checks
that almost nothing could be called "done". Voting between check sets looked promising there, but that rule was
found in the data. Here both ideas meet new tasks.

## Method

- Six new tasks in `more_tasks.py`, with 25 requirements, 7 of them for things that must not change. No model
  had seen them when they were written.
- The work to judge: four worker runs a task by Qwen 3.5 9B, plus for each task two answers with a known fault
  and four right answers built in different ways.
- Two writers, each on its own, three times a task:
  - **Qwen**: `qwen3.5:9b`, no thinking, as before.
  - **Nemotron**: [Nemotron-Labs-Cascade-3-30B-A3B](https://huggingface.co/nvidia/Nemotron-Labs-Cascade-3-30B-A3B)
    in mradermacher's `Q4_K_S` quantization, with thinking on while it writes.
- Each model takes the second look at its own checks, without thinking.
- The rules are the current ones: a check of something unchanged must pass on the original code, and every
  requirement needs proof.
- **Vote:** three check sets. A requirement counts as failed if at least two sets fail it and more sets fail it
  than prove it, and as proven if more sets prove it than fail it. We average over every choice of sets, and
  compare three sets from one model with two mixes of both.

The main result is with the second look on, over all pieces of work. The rest is detail.

## Prediction

1. Nemotron alone proves more requirements than Qwen alone, and at least 60 in 100.
2. A smaller share of Nemotron's checks is wrong: under 15 in 100, against more than 25 in 100 for Qwen.
3. Every vote gives fewer false alarms than the same models alone, and at most 1 in 20 of correct work.
4. A vote of three Qwen sets still calls less than a quarter of correct work "done".
5. A mixed vote gives no more false alarms than three sets from Nemotron, because two families share fewer
   mistakes. We are least sure of this one.

**Good enough to go on** means one setup that meets all three: false alarms on at most 1 in 10 of correct work,
at least half of the wrong work caught, and at least half of the correct work called "done". We expect
Nemotron alone to miss this narrowly, and a vote with two Nemotron sets to reach it.

Six tasks is a small sample. Whichever setup wins must be confirmed on fresh tasks before it is used on a real
project, and nothing it judges counts towards that project's trust until then. (Added after some checks were
written, but before anyone had looked at them or scored anything.)

**The idea fails if** no setup meets all three. Then the checks need a different source, such as the owner's own
examples in the plan, and not another small model.

**Restarted once.** The first attempt used a model server with too small a context, so all 24 worker runs
[failed before they began](../../docs/incidents/EMPTY-RUNS-failed-starts-were-counted-as-wrong-work.md). We
threw those runs away. We also redid Qwen's checks, which were written with less context than in the earlier
experiment. Nobody had read or scored them; they are kept in `discarded-qwen-checks.json`. Nemotron's checks
were not affected, because it sets its own context. They are reused exactly as written, and only run again on
the new work. `fingerprint.py checks-nemotron.json` printed this before the redo, and must print the same after:

```text
18 sets fa418dc2607af547b82507f6afe394f2d98488b20c66ccf99fb6c6e202c8b554
```

The scores of the first attempt are in `INVALID-first-attempt.log`. They are kept only for the record.

## Run it

```bash
OLLAMA_CONTEXT_LENGTH=65536 OLLAMA_HOST=127.0.0.1:11435 ollama serve
python run_writers.py collect
python run_writers.py write --writer qwen
python run_writers.py write --writer nemotron
python run_writers.py score
```

## Results

Run on 21 December 2026. **No setup met all three criteria.** Nemotron writes much better checks than Qwen, but
its second look threw most of them away. Full tables: `scores.md`. The fingerprint of Nemotron's checks was the
same before and after the redo.

**The worker** got 13 of 24 runs wrong, and claimed success in all 13.

**All 60 pieces of work**, 35 correct and 25 wrong. The bar is at most 3.5 false alarms, at least 12.5 caught
and at least 17.5 correct pieces passed.

| Checks by | Second look | Caught, of 25 | ... for a sound reason | Missed, of 25 | False alarms, of 35 | Correct work passed, of 35 |
|---|---|---|---|---|---|---|
| Qwen alone | on | 11.3 | 6.3 | 1.3 | 10.3 | 3.3 |
| Nemotron alone | on | 7.0 | 5.7 | 0.0 | 2.0 | 0.0 |
| Vote: 3 Qwen | on | 6.0 | 5.0 | 1.0 | 7.0 | 12.0 |
| Vote: 3 Nemotron | on | 5.0 | 5.0 | 0.0 | 0.0 | 0.0 |
| Vote: 2 Qwen, 1 Nemotron | on | 6.4 | 5.2 | 2.6 | 3.7 | 13.4 |
| Vote: 1 Qwen, 2 Nemotron | on | 5.6 | 4.8 | 1.9 | 1.3 | 9.6 |
| Qwen alone | off | 14.7 | 7.3 | 1.7 | 12.3 | 7.0 |
| Nemotron alone | off | 20.3 | 19.0 | 3.0 | 6.0 | 22.0 |
| Vote: 3 Qwen | off | 12.0 | 5.0 | 2.0 | 13.0 | 16.0 |
| **Vote: 3 Nemotron** | off | 21.0 | 21.0 | 4.0 | 5.0 | 24.0 |
| Vote: 2 Qwen, 1 Nemotron | off | 17.3 | 15.8 | 3.1 | 11.7 | 16.7 |
| Vote: 1 Qwen, 2 Nemotron | off | 19.7 | 19.3 | 3.8 | 6.1 | 23.2 |

"Missed" means wrong work called "done". Whatever is left in each row was "unproven".

The nearest miss is the vote of three Nemotron sets without a second look. It failed only on false alarms: 5 of
35, or 1 in 7.

**Against the prediction:**

| Prediction | Result |
|---|---|
| Nemotron alone proves more requirements than Qwen, and at least 60 in 100 | Wrong: 17 of 75, against Qwen's 41. Without the second look it is 63 of 75 against 43 |
| Under 15 in 100 of Nemotron's checks are wrong, and over 25 in 100 of Qwen's | Half right: 10 of 88. Qwen's 18 of 72 is exactly 25 in 100 |
| Every vote gives fewer false alarms than its models alone, and at most 1 in 20 | Wrong: voting helped, but three Qwen sets still gave 7 of 35 |
| A vote of three Qwen sets calls less than a quarter of correct work "done" | Wrong: 12 of 35 |
| A mixed vote gives no more false alarms than three Nemotron sets | Wrong: 1.3 and 3.7, against none |
| A vote with two Nemotron sets reaches the bar | Wrong |

### What we learned

**Nemotron's second look was useless as we ran it.** It rejected 59 of its 78 fair checks. In 44 of its 68
rejections the reason given was just the word "no", and in 5 it was "yes". We had it answer at once, without
thinking. This says nothing about a second look with thinking, which we have not tried.

**Two model families made the same mistakes.** Both wrote checks that used `"a" in recent`, which the class does
not support, and checks that paid money to an account they had not created. So a mixed vote did not help: the
models are different, but their blind spots overlapped.

**Every one of Nemotron's 10 wrong checks crashed.** None of them got as far as comparing a wrong value.

**The misses are gaps, not errors.** The four wrong pieces that three Nemotron sets passed were faults that no
check looked for, such as a second `--` or a move of a month that ends in December.

**Time.** Nemotron took a median of 74 seconds to write a set, against 7.5 for Qwen.

### The next idea, found in this data and not yet tested

Count a crash as "no evidence" and not as a failure. With three Nemotron sets and no second look, that gives no
false alarms on 35 correct pieces, 29 of them called "done", and 14 of 25 wrong pieces caught, with 4 missed.
That would meet the bar. **But we chose the rule after seeing the results, so it proves nothing** until it holds
on fresh tasks. It has a cost too: broken work often crashes, and 7 pieces that had been caught became
"unproven".

We said beforehand that if no setup met the bar, the checks need another source, such as the owner's own
examples in the plan. That stands. Both shared mistakes came from not knowing how the code is called, which one
example per requirement would show.

### A fair retry of the second look

This is the model going over its own checks. It is not the second reviewer of the design's decision table, which
judges the work and has not been built or tested.

The second look was run without thinking, so we repeat it with thinking on, over the same 88 saved checks
(`relook.py`). Prediction, written before the retry: it rejects at least 7 of the 10 wrong checks and at most 8 of
the 78 fair ones. **It goes into the next experiment only if it rejects at least half of the wrong ones and at
most 1 in 10 of the fair ones.**

**Changed after the first look, before reading any answer:** one look took about four minutes, so all 88 would take
some six hours. We now take all 10 wrong checks and 20 fair ones chosen at random. The rule is the same: at least
5 of the 10 wrong ones rejected, and at most 2 of the 20 fair ones.

**Result: a narrow miss at 20 fair checks, so the next experiment does not use it.** It rejected 8 of the 10 wrong checks, which is
enough, but also 3 of the 20 fair ones, and the limit was 2. With so few checks, one answer decided it. It may be tested again, but only on new checks and against a
limit set beforehand. It is also
slow: a median of 96 seconds a check, and 713 at worst. Thinking did help: without it, the same model rejected 59 of
78 fair checks.

## Limitations

- We wrote the tasks, the faults and the right answers. All six are small, and pure Python.
- The second look without thinking crippled one of the two models, so the main comparison is lopsided.
- Model and thinking change together, so a better score does not say which one helped.
- The quantized copy may be weaker than the original model.
- The right answers of one task are judged by the same checks, so they are not independent.
