# Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-21 | The facilitator is written in Python | The Python ACP library covers everything the [M0 spike](../experiments/2026-12-21-m0-spike/README.md) needed. The agents run in their own container, so their being Node programs does not matter |
| 2026-12-21 | Agents are driven over ACP | It worked for both Claude and Codex. The headless fallback in the design has not been built or needed |
| 2026-12-21 | Every experiment that runs an agent records whether it claimed success | False claims of success are what this project exists to catch |
