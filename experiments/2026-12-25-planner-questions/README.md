# What do the planner's questions look like?

**Scripted. No model has read these ideas, and nothing here was scored.** The ideas and the replies were written beforehand, by the
same session that wrote the code. So the pages show how the questions look and what the code does with a reply. They don't show whether
a real model asks good questions, or notices a contradiction by itself. That is a [test of its own](../2026-12-22-understanding/README.md),
with a bar, and it has not run.

| Page | The idea | What it shows |
|---|---|---|
| [shared-costs.txt](shared-costs.txt) | Clear, eight sentences | Ten questions, one that there was no room for, and three that were not needed or not usable |
| [very-vague.txt](very-vague.txt) | One sentence | Only the basic questions. Details would rest on our guess of what it is for |
| [contradicts-itself.txt](contradicts-itself.txt) | Two pairs of sentences that can't both hold | Both come first, each with both sentences. One question depends on another answer |

Four faults were put into the replies to the first idea on purpose: a quote that nobody wrote, two questions for one decision, a question that the idea already
answers, and one question too many. The replies are in the `.json` files.

## How to run

```
python experiments/2026-12-25-planner-questions/show.py shared-costs
```

`tests/test_planner_questions.py` checks that the saved pages are the ones that the code makes.
