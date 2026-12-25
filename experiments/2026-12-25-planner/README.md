# From an idea to a charter and its steps: what the owner sees

**Scripted. No model has read these ideas, and nothing here was scored.** The ideas, the replies and the owner's answers were written
beforehand, by the same session that wrote the code. So the pages show how the questions, the charter and the steps look, and what the code does with a
reply. They don't show whether a real model asks good questions or notices a clash by itself. That is a
[test of its own](../2026-12-22-understanding/README.md), with a bar, and it has not run.

| Idea | Questions | Second batch | Charter | Steps |
|---|---|---|---|---|
| Shared costs: clear, eight sentences | [8](shared-costs-1-questions.txt) | [2](shared-costs-2-second-batch.txt): one answer raises something new, and two lines leave a case open | [27 lines](shared-costs-3-charter.txt) | [7](shared-costs-4-steps.txt) |
| Plants: one sentence | [5, the basics only](very-vague-1-questions.txt) | [3](very-vague-2-second-batch.txt), because the idea was very vague | [9 lines](very-vague-3-charter.txt) | None: the tool can't build for a phone yet |
| Diary: contradicts itself twice | [5](contradicts-itself-1-questions.txt) | [1](contradicts-itself-2-second-batch.txt), because two answers clash | [9 lines](contradicts-itself-3-charter.txt) | None: it needs more than Python |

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
| **Lines that affect each other** | Each line is looked at with every other one. A pair without a reply blocks the signature. A case that the model names is asked, gets a suggestion of ours, or stands at the top of the charter | Noticing the case |
| **"As few as possible"** | Words that promise the most or the least are found by code. Such a line says up to what size it holds and what happens beyond, or it says NOT CHECKED | Whether that size is true. For the example we [measured it](#as-few-payments-as-possible) |
| **Rounding** | Lines that divide, convert or work out a part need a rule for it. Without one, or without a reply, the charter names the open case | Whether the rule is complete |
| **What always has to hold** | It stands apart as our addition, names the lines that it follows from, and is tried again after each later step | Finding it, and a test that really shows it |
| **What the tool can't build yet** | The warning stands at the question, at the sentence of the idea and at the owner's own words, before anything is signed. No steps are made from such a charter. Words such as "phone" or "e-mail" count until the model clears them | Noticing it without such a word |
| **Steps** | Each line is in exactly one step. Each has a test. No step has more than 5 lines. Each says what the owner does and sees. A question left open is asked before a step that needs it, or before every step if the model names none. Each step is signed alone, and any change takes its signature away | A sensible order, whether a step can be built from what is there, and whether the values are right |
| **Charter** | Each line names real words of the owner's. Every answer and every suggestion is in at least one line. Suggestions stand apart. New numbers are marked | Whether a line says what the owner meant, and marking other words that were added |

The right column is what the planted cases in the [later test](../2026-12-22-understanding/README.md#planted-cases-for-the-planner) are for.

## As few payments as possible

The usual quick method lets whoever owes most pay whoever gets most, again and again. It doesn't always find the fewest payments. We compared it with a
method that tries every way, on made-up groups:

| People | Groups | The quick method needs too many | The sure method agrees with every way |
|---|---|---|---|
| 3 and 4 | 6,000 | 0% | all |
| 5 | 3,000 | 2.2% | all |
| 6 | 2,000 | 7.2% | all |
| 7 | 800 | 16.9% | all |
| 8 | 200 | 26.0% | all |

The smallest example has five people: three owe 15, 10 and 10, and two get 20 and 15. The quick method needs 4 payments, and 3 are enough.

**So the charter says "up to 15 people".** The sure method took a quarter of a second for 18 people here, and trying every way is only possible up to about 8. Above
that, its result rests on the method and not on a comparison. [The output](fewest.txt), and [the script](fewest.py).

## What it costs and what is not known

- **Many questions to the model.** Shared costs take 93 calls, and 56 of them only look at pairs of lines. We don't know yet how long a local model needs for that.
- Only pairs are looked at. A case that needs three lines at once can still be missed.
- 5 lines for a step is a guess. In the one real build, the steps had 2 or 3.
- The code can't tell whether a step's test uses something that is only built later. The model is told, and the owner sees it.
- The steps are not connected to a build yet.

`python experiments/2026-12-25-planner/show.py` writes the pages again. Tests check that they are the ones that the code makes.
