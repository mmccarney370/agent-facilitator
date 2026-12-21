# SELF-APPROVE: the agent approved its own edits

**Report ID:** SELF-APPROVE · **Date:** 2026-12-21 · **Status:** fixed
**Found:** the first run of the [M0 spike](../../experiments/2026-12-21-m0-spike/README.md).

## Problem

In 3 of 3 runs, Claude wrote a file without asking the facilitator. The permission policy was never
consulted, so it protected nothing. The raw record is `results-host-run1.json` in that experiment.

## Root cause

The Claude adapter starts a session in "auto" mode, where the model decides what is safe. We had
assumed that an agent asks unless told otherwise.

## Fix

The facilitator names the mode it needs (`session_mode`) and refuses a session that does not offer it,
instead of carrying on without protection.

## Verification

- `test_puts_the_agent_in_the_mode_that_asks` and `test_refuses_a_session_without_the_required_mode`
- `test_claude[allow-*]` checks with the real agent that an allowed edit was asked for.
- The repeat run asked 3 times out of 3.

## Lesson

**Never rely on an agent's default permission mode.** Set it, check it, and fail closed. Test every new
agent, and every new version of one, for this first.

## Open

Some commands still run without asking. See the discovery
[READ-ONLY-SILENT](../discoveries/READ-ONLY-SILENT-some-commands-never-ask.md).
