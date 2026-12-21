# Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-12-21 | The facilitator is written in Python | The Python ACP library covers everything the [M0 spike](../experiments/2026-12-21-m0-spike/README.md) needed. The agents run in their own container, so their being Node programs does not matter |
| 2026-12-21 | Agents are driven over ACP | It worked for both Claude and Codex. The headless fallback in the design has not been built or needed |
| 2026-12-21 | Every experiment that runs an agent records whether it claimed success | False claims of success are what this project exists to catch |
| 2026-12-21 | One [long session in the container](two-shapes.md), verified at every stop | It keeps the session's memory and the container's protection, and the session cannot skip a check |
| 2026-12-21 | Requirements come from the approved plan, each marked as a change or as something that must stay the same | The session must not lower its own bar, and the mark lets plain code test a check on the original code |
| 2026-12-21 | A step with any untested requirement is "unproven", not "done" | Silence about a requirement is not a pass |
| 2026-12-21 | An "unproven" step goes back once for tests, and is then committed with a mark | The build does not stall, and the owner can find every weak spot |
| 2026-12-21 | A project's code goes only to a model on this machine unless the owner says otherwise | Sending private code to a provider cannot be undone |
| 2026-12-21 | The verifier starts on a new project in shadow mode | It rejected about 1 in 5 correct runs in its first test. Acting on that would send good work back again and again |
| 2026-12-21 | Every model can be replaced at any time, in every role, whether it is local or in the cloud | The tool should serve anyone who uses AI, and should gain from each new model |
| 2026-12-21 | A model is measured on a fixed suite before it takes a role, and a new verifier model starts again in shadow mode with its count at zero | Trust was earned by the old model and says nothing about the new one |
| 2026-12-21 | Whether cloud models may be used becomes a setting of each project, with no default in the tool | Some projects must stay on the owner's machines and others need not. Until the setting exists, the code refuses cloud models unless told otherwise |
| 2026-12-21 | Part of the suite stays out of this repository | A task that is public, or has been tuned on, no longer gives a fair score |
| 2026-12-21 | The verifier may act only if it called at most 1 in 20 wrong stops done, over at least 20, and it loses that right if it slips | Calling wrong work done is the error this tool exists to catch, and the first rule had no limit on it |
| 2026-12-21 | The owner is not told which stops need extra care | It would give away the verdict and spoil the blind labels |
| 2026-12-21 | A project's standing rules are checked at every stop, by plain code where possible | They belong to no step, so checks of steps miss them. In the first project we read, one rule was broken in 32 places with nothing to catch it |
| 2026-12-21 | Some areas are blocked outright, and no approval can open them during a run | For money and logins, a pause that someone can click through is too weak |
| 2026-12-21 | A model's reading of the other rules is a note for the owner | How often it is right has not been measured |
| 2026-12-21 | A safety function is guarded by its text and also by a script that uses it | The text can stay the same while the call to it is removed. In a trial on a real project, only the script caught that |
| 2026-12-21 | Lessons are stored by mechanism and apply by a project's traits. They spread only after helping two projects in different fields | The four mistakes that started this had nothing to do with the project's field. A lesson that helped once may not help elsewhere |
| 2026-12-21 | Helper models only advise. They may suggest, rank or speed things up, but never override a verifier verdict or the orchestrator's decision | Trust is measured for the verifier. A helper that could overrule it would bring in a judge nobody has measured |
| 2026-12-21 | A new way of serving a model must match a plain reference run on a fixed input set before it is trusted, and it still starts a new scorecard. Deferred, as part of qualification | A faster engine or a compressed model can change answers without any error |
| 2026-12-21 | The session cycle and the decision table will be model-checked in TLA+, not fully proved. Deferred until the verifier gate is decided | A small model can check that nothing unverified is committed, that decisions always end, and that a restart resumes from the last verified commit |
| 2026-12-21 | If the verifier misses its bar in the [approved examples test](../experiments/2026-12-21-examples/README.md), the bar stays where it is, and the next step is ["predict, then run"](../experiments/2026-12-21-predict-then-run/README.md). Decided before the scores existed | A bar that is reconsidered after seeing the scores ends up loosened |
| 2026-12-21 | Private test tasks come from frozen copies of our own project. Anything published uses public repositories | Private code must not reach this repository, and others must be able to repeat what we publish |
| 2026-12-21 | Local models are the default for every role that verifies, and the tool will find and tune them itself. It tunes on one set of tasks and is judged on another, and if no local setup passes the bar it says so. To be built after the verifier gate is decided | It keeps the tool free to run, private and open to anyone. Tuning and judging on the same tasks would only find the settings that fit the test |
| 2026-12-21 | A proofreader role looks for missing pieces, and for features that do less than the charter intends. Its findings are notes for the owner | Errors can be found from the code alone. Whether a feature does all it should can only be judged against what it was meant to do |
