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

## Why it matters

"Cancelled" can mean that a person stopped the work, or only that one request was refused. A facilitator
that mixes these up would stop a build for no reason. A shared protocol does not mean shared behaviour.

## What we changed

The turn result records what stopped it (`stopped_by`), so the two cases can be told apart.

## Limits

Tested with a scripted model and one version of each adapter. A real model may respond to a refusal in
more varied ways.
