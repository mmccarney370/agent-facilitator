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

Not run yet.
