# HIDDEN-CLOUD: a cloud model passed as a local one

Found by the owner on 22 December 2026, before any build with a real project. **No run used such a model.**

## Problem

Ollama has cloud models. They are called through its usual address on this machine and run on its makers' servers. The tool looked only at the address. So it listed such a model as local, and would have
sent it the project's code. Neither the rule that code stays here nor the spending limit would have noticed.

There was a second way, which needs no choice by anybody. **Ollama passes on a name like `gpt-oss:120b-cloud` even if nobody ever added that model.** The agent writes its own requests, and our proxy did not look at the
model in them. So an agent on a local model could have asked for a cloud one.

## Root cause

We took "the address is on this machine" to mean "the work is done on this machine". That was true when we wrote it down, and nobody asked again.

## Fix

- A model counts as a cloud model if its server names a `remote_host` or `remote_model`, if its name ends in `:cloud` or `-cloud`, or if its file is too small to be a model. See
  [`whereabouts.py`](../../src/facilitator/workspace/whereabouts.py).
- This is asked again before every start of an agent and before every question to the check writer. A build also looks at the reviewer and the proofreader, which it does not use yet.
- A model that Ollama does not have is refused, because it could pass the request on.
- **The proxy lets only the one chosen model through.** A request that can be read in two ways is refused. Ollama takes `Model` for `model`, so a name in capitals is refused too.
- Such a model is refused even if the owner allowed cloud models and set a limit, because nobody knows its price.

## Verification

- `tests/test_whereabouts.py`, `tests/test_setup.py` and `tests/test_build.py`, with a stand-in for Ollama that passes requests on like the real one.
- **Past runs:** our server holds three models, and always held only these: `nemotron-cascade-3:30b`, `gemma4:12b` and `qwen3.5:9b`. None names a remote host, and their files of 6.6 to 21.9 GB are on the disk. No script and no saved
  result names another one. In the server's log, which goes back to 07:41 on 21 December, "cloud" and "remote" appear only in its settings. One
  model was fetched and one made from a file on this machine in that time, and both are among the three.
- What the log cannot rule out: it does not write down the model of each request. The agents could have asked for another one. The transcripts of Qwen alone and of the sealed tasks name no cloud model.

## Lesson

An address says who answers. It does not say who does the work.

## Open

- **Other local servers can pass requests on as well,** and need not say so. For those, the tool sees only the name. A build uses only Ollama.
- Since 22 December 2026 the cloud is off on our own server, by a settings file. It refuses a cloud model. Other people's servers have it on
  unless they switch it off, so the check in the tool stays.
