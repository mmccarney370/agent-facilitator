# Open decision: does the facilitator start the worker, or does the worker report to it?

**Status: not decided.** To be settled by the project owner before milestone M2.

- **Dispatcher.** The design spec's shape. The facilitator owns the plan, starts a worker in a
  container for each step, and gives it a brief.
- **Checkpoint.** The owner's vision. A long-running coding session does the work and reports to
  the facilitator whenever it reaches a stopping point. The facilitator verifies, then says accept,
  fix this, or ask the owner.

## The same in both

The verification core in `src/facilitator/verify/`: the diff, the configured checks, blind checks
written from the brief, and a verdict decided by plain code. So are the review, the event log, the
questions sent to the owner, and the labelled runs used to measure it all.

## What differs

| | Dispatcher | Checkpoint |
|---|---|---|
| Who starts the work | The facilitator | You, in your normal coding session |
| What a step is | Written in the plan beforehand | Declared by the session: what it set out to do and what it claims |
| Where the requirements come from | The plan | An approved goal or plan. **They must not come only from the session**, or it could lower its own bar |
| Starting point for the diff | A fresh copy for each step | The last accepted commit, recorded by the facilitator |
| Worker's memory | New for each step, so the brief must carry the context | Kept across steps, which is richer but can drift |
| Isolation | Strong: container, no network, no real key | Whatever the session has. It may hold your files and logins |
| What stops it skipping a check | It cannot continue without a verdict | Needs a hook that blocks finishing, or a gate on commits. Otherwise the session can simply not report |
| Changes during checking | None: the worker is stopped | Possible, so the facilitator must check a fixed snapshot |
| Permission requests | Answered by the facilitator | Answered by you or the session's own settings |
| Running unattended | Natural | Needs a way to send the verdict back and resume the session |
| Connection | ACP, already built | A command or tool that the session calls, not built. ACP is not needed |
| Main risk | Agents lose context between steps | Weaker protection, and trust that every stop is reported |

## What this means for the work so far

- Verification is needed either way, so it comes first.
- In the checkpoint shape, the sandbox still matters: the facilitator runs untrusted code when it
  checks the work. The ACP client and credential proxy matter less, unless the session itself is
  moved into the container.
- They can be combined: a long session in the container, held open over ACP, which must pass
  verification at every stopping point. That keeps the memory and the isolation. The ACP client
  already supports several turns in one session.

## Questions for the owner

1. Will the session run on your machine as it does today, or inside the container?
2. What counts as a stopping point: each commit, each finished task, or whenever the session stops?
3. Must a failed verdict block the session, or only warn you?
4. Who writes the requirements for each stopping point, and when do you approve them?
