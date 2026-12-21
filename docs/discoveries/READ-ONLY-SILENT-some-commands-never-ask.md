# READ-ONLY-SILENT: some commands never ask

**Discovery ID:** READ-ONLY-SILENT · **Date:** 2026-12-21 · **Confidence:** confirmed by test

## Summary

Claude's agent runs commands it considers read-only, such as `ls` and `cat`, without asking permission,
even in the mode where it asks for everything else.

## Evidence

In one experiment run the agent started ten commands and only three were refused. A follow-up with a
scripted model showed the pattern:

| Command | Asked? | Ran? |
|---|---|---|
| `ls -la` | No | Yes |
| `cat paging.py` | No | Yes |
| `python3 -c 'print(6*7)'` | Yes, refused | No |
| `touch made.txt` | Yes, refused | No |

`tests/test_claude_commands.py` checks this with the real agent.

## Why it matters

A permission policy only sees what the agent chooses to ask about. Anything placed in the container,
including a login file, must be treated as readable by the agent.

## What we changed

The README and the design say that the container is the boundary and the policy is a second line. The test
with a real login file waits until the owner is present.

## Limits

Tested with adapter version 0.118.1 only. We have not mapped the full list of commands it considers
read-only.
