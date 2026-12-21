# REFUSAL-DIFFERS: agents react differently to a refusal

**Discovery ID:** REFUSAL-DIFFERS · **Date:** 2026-12-21 · **Confidence:** confirmed by test

## Summary

Claude and Codex speak the same protocol but behave differently when refused. Claude carries on with the
turn. Codex ends the whole turn and reports it as cancelled.

## Evidence

| | Claude | Codex, "read-only" mode |
|---|---|---|
| After a refusal | Continues | Ends the turn as `cancelled` |
| Shell command that does not ask | Runs, if considered read-only | Fails |

Codex wraps each command in a sandbox of its own, which cannot start inside our container. A command
therefore works only if Codex asks to run it without that sandbox. `tests/test_codex.py` and
`tests/test_claude_commands.py` check these.

**With a real model this matters more than we first thought.** In the
[key-swap experiment](../../experiments/2026-12-21-key-swap/README.md), Codex with Qwen almost never asked.
Its commands simply failed, and it finished 0 of 7 edits that we would have allowed.

## Why it matters

"Cancelled" can mean that a person stopped the work, or only that one request was refused. A facilitator
that mixes these up would stop a build for no reason. A shared protocol does not mean shared behaviour.

## What we changed

The turn result records what stopped it (`stopped_by`), so the two cases can be told apart.
Codex can also be started without its own sandbox and without questions (`ask=False`), which leaves the
container as the only protection.

## Limits

One version of each adapter. The refusals were tested mostly with a scripted model.
