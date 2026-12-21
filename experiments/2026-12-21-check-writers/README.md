# Does a stronger writer, or a vote, make the checks good enough?

**Status: running. Prediction written before either model wrote a check for these tasks.**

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

Not run yet.

## Limitations

- We wrote the tasks, the faults and the right answers. All six are small, and pure Python.
- Model and thinking change together, so a better score does not say which one helped.
- The quantized copy may be weaker than the original model.
- The right answers of one task are judged by the same checks, so they are not independent.
