# From an idea to a charter: what the owner sees

**Scripted. No model has read these ideas, and nothing here was scored.** The ideas, the replies and the owner's answers were written
beforehand, by the same session that wrote the code. So the pages show how the questions and the charter look, and what the code does with a
reply. They don't show whether a real model asks good questions or notices a clash by itself. That is a
[test of its own](../2026-12-22-understanding/README.md), with a bar, and it has not run.

| Idea | Questions | Second batch | Charter |
|---|---|---|---|
| Shared costs: clear, eight sentences | [8](shared-costs-1-questions.txt) | [1](shared-costs-2-second-batch.txt), because an answer raises something new | [19 lines](shared-costs-3-charter.txt) |
| Plants: one sentence | [5, the basics only](very-vague-1-questions.txt) | [3](very-vague-2-second-batch.txt), because the idea was very vague | [9 lines](very-vague-3-charter.txt) |
| Diary: contradicts itself twice | [5](contradicts-itself-1-questions.txt) | [1](contradicts-itself-2-second-batch.txt), because two answers clash | [9 lines](contradicts-itself-3-charter.txt) |

Some faults were put into the replies on purpose: quotes that nobody wrote, two questions for one decision, a question that the idea already answers, two
suggestions that don't fit together, words that the owner never said.

## Try it

It asks you in the terminal and builds nothing. Later questions and lines depend on what you answer.

```
facilitator idea --scripted experiments/2026-12-25-planner/shared-costs.json
```

## What code guarantees, and what depends on the model

| | Code guarantees | Depends on the model |
|---|---|---|
| **Contradictions** | One that the model names, with two real sentences, always comes first and is never folded away or taken as answered. Left open, it blocks the signature | Noticing it |
| **Second batch** | Only after a very vague idea, a clash, or an answer that opens something important. At most one, and at most 10 questions in both | Noticing the clash, and judging what is important |
| **Suggestions as a set** | They are checked together. A clash that the model names is mended or shown, and blocks the signature while both suggestions stand. Where the model says that an answer changes a later suggestion, the new one is shown and used | Noticing that they clash, or that an answer changes one |
| **The best, not the easiest** | A reason that names ease of building is refused. A suggestion that is marked as much more work names the simpler way | Whether it really is the best, and marking it as more work |
| **Answers taken together** | The look always happens before the charter. Without a reply to it, nothing can be signed. A clash that there is no room to ask about blocks the signature | Noticing the clash |
| **Promises** | In a chosen answer, each marked promise becomes a line with a test, or says NOT CHECKED. Strong words in a reason, such as "nobody" or "nothing", count as a promise until the model clears them | Noticing a promise in milder words, clearing only what is none, and a test that really shows it |
| **Details** | A contradiction, a basic thing and what would make the program useless are never details. "Use your suggestions for the details" never answers another question. Enter answers nothing | Telling a detail from what changes the plan |
| **Charter** | Each line names real words of the owner's. Every answer and every suggestion is in at least one line. Suggestions stand apart. New numbers are marked | Whether a line says what the owner meant, and marking other words that were added |

The right column is what the planted cases in the [later test](../2026-12-22-understanding/README.md#planted-cases-for-the-planner) are for.

## Not built yet

- Steps from a signed charter, and asking again about what was left open before it is needed.
- **Whether the tool can build what is suggested.** Today it builds Python projects only. The plants example suggests a phone, and nothing warns about that.

`python experiments/2026-12-25-planner/show.py` writes the pages again. Tests check that they are the ones that the code makes.
