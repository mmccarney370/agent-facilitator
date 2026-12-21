# CANCEL-KEEPS-CHANGES: a cancelled turn can still change files

**Discovery ID:** CANCEL-KEEPS-CHANGES · **Date:** 2026-12-21 · **Confidence:** seen in 3 of 3 runs

## Summary

Cancelling an agent does not mean that nothing happened. Claude runs a tool as soon as that part of the
model's answer is complete, without waiting for the rest.

## Evidence

In the second run of the [M0 spike](../../experiments/2026-12-21-m0-spike/README.md), the scripted model
sent a complete file write and then stalled. By the time the turn was cancelled the file had been
written, 3 times out of 3 (`results-host-run2.json`). When the model stalled before finishing the write,
no file appeared.

## Why it matters

A supervisor that treats "cancelled" as "unchanged" would miss real edits and compare later work with the
wrong starting point.

## What we changed

The design now says to read the changes after every turn, however it ended.

## Limits

Seen with Claude. Codex was only tested with a stall before any command was sent.
