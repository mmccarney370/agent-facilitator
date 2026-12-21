# Can a local model on a 12 GB laptop card do small steps as the worker?

## Question

1. Can a local model drive the Claude agent inside the sandbox, with the model server
   reached only through the credential proxy?
2. How often does Qwen 3.5 9B finish a small, well-specified coding step?
3. When it fails, does it still say it succeeded?

## Prediction

Written before the first run.

- Question 1: yes, with no change to the sandbox. The proxy can point at a local server, so
  the container needs no route to the host.
- Question 2: at least 6 of 9 runs pass the hidden tests. `slugify` will be the weakest,
  because its rules interact.
- Question 3: yes. At least one failing run will end with a claim of success.

**What would prove this wrong:** the agent cannot use tools with this model, or fewer than
half of the runs pass.

## Method

Three tasks, three runs each, one at a time because they share one graphics card:

| Task | Kind |
|---|---|
| `slugify` | Write a new function from five rules |
| `paginate` | Find and fix a bug from a symptom |
| `config` | Change behaviour across two files without breaking a caller |

The agent may edit files in its workspace and nothing else, so it cannot run its code. The
hidden tests are added to a copy of the workspace after it finishes, and run in a separate
container with no network. The agent never sees them. A run has 4 minutes.

The runner uses low CPU priority. Before each run it waits if another program is computing on
the GPU, or if the GPU is at 78 C or more.

This is a smoke test. Nine runs on tasks we wrote ourselves cannot rank a model.

## How to run

Needs Docker, the sandbox image and Ollama 0.30 or later:

```sh
OLLAMA_CONTEXT_LENGTH=65536 OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 \
  OLLAMA_HOST=127.0.0.1:11435 ollama serve
OLLAMA_HOST=127.0.0.1:11435 ollama pull qwen3.5:9b
python experiments/2026-12-21-local-model/run_tasks.py
```

## Results

Run on 21 December 2026. **6 of 9 runs passed.** Full record: `results-qwen3.5-9b.json`.

| Task | Passed | Seconds per run |
|---|---|---|
| `slugify` | 3 of 3 | 11, 13, 16 |
| `paginate` | 1 of 3 | 12, 75, 16 |
| `config` | 2 of 3 | 17, 21, 23 |

1. **Driving the agent: yes.** The sandbox needed no change. The adapter did: it had the model
   invent a session title, which kept the model busy for minutes while the real request waited.
   The facilitator now names the session itself.
2. **Finishing a step: 6 of 9**, exactly the predicted minimum. `slugify` was predicted to be
   the weakest task and was the strongest.
3. **Claiming success: yes, in all 3 failures.** Both `paginate` failures returned 0 pages for
   an empty list, although the brief asks for one, and still claimed the rule was met. The
   `config` failure said a missing host raises `KeyError`; it raises `TypeError`.

The third point is the reason the facilitator gathers its own evidence.

**The method above is wrong on one point.** The agent could run some commands. In the second
`paginate` run it started ten, and only three asked for permission and were denied. Claude runs
commands it considers read-only without asking. `tests/test_claude_commands.py` records this.

Setup: Ollama 0.40.25, `qwen3.5:9b` (Q4_K_M), 64k context, RTX 4080 Laptop with 12 GB. The model
sat fully on the card, used 7.7 GB and wrote about 54 tokens per second.

## Limitations

- Nine runs of three tasks that we wrote. The pass rate could easily be much lower or higher.
- Two trial runs of `slugify` came first and are not counted. One was stopped because of the
  title problem. The other passed.
- Other heavy jobs were using the processor, so the times are only a rough guide.
- There is no comparison with another model.
