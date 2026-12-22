# Does the tool understand a brief that leaves things open?

**Status: a draft for the owner. Nothing is built, and nothing has run.**

The [sealed set](../2026-12-22-sealed-set/README.md) only has clear briefs, because unclear tasks are settled or dropped before it
runs. Real briefs leave things open. So here every brief has gaps that we know, because they were put there on purpose.

## Question

Given a brief with gaps, a limit of 10 questions and an owner who only answers what is asked: how many of the open
decisions does the intake bring up, and does what it writes down say what the owner meant?

## Two sets, reported apart

| | Our own briefs | [SWE-Clar](https://github.com/upwork/SWE-Clar), MIT licence |
|---|---|---|
| What it shows | Which kind of gap is noticed, against the same brief without it | How it does on requests from real jobs, which others wrote |
| Projects | 40, by a fresh session | 100 |
| Hidden requirements | 200, five for each project | 300 are marked "hidden" by its authors |
| Counts for the bar | **Yes** | No. The models may know it, since it is public |

One SWE-Clar task, `SWECLAR-013`, was opened to see how the data is laid out. It is used for practice only.

## Our own briefs: gaps on purpose

The author first writes a **complete** brief for a small project, and a list of its decisions. Each decision has the answer the
owner wants and two or three other answers that a sensible person could want. Then five decisions are taken out:

| Kind of gap | What is done to the brief | Of the 200 |
|---|---|---|
| **Missing** | The sentence is gone, and nothing hints at it | 60 |
| **Vague** | A word stays that can be read in two ways, such as "recent" or "the biggest ones" | 60 |
| **Contradiction** | Two sentences cannot both hold | 40 |
| **Hidden in a usual habit** | The brief sounds complete, but the owner wants something other than the usual way | 40 |

- **Half of them matter most:** with the wrong answer, the result would be useless to the owner. The author marks these before anything runs.
- **The complete version is run too.** A question about something that it already decides is needless. So a model that asks about everything does not look
  careful.
- A second fresh session reads each gapped brief and lists what it leaves open. If it does not find a gap that we made, even when it is
  shown the decision, the gap is not fair and is replaced. All of this is settled before the intake sees anything.

## What has to be built first

**Our intake cannot ask questions yet.** It reads a vision document and lists what it commits to, for the owner to sign. The
part that finds what is open, asks about it and writes down the answer has to be built. It is tried on six practice briefs that never
count, and then frozen before the 40 are used.

## How it is scored

1. **The intake** reads the brief and asks up to 10 questions, one at a time. Then it writes the requirements. That text is frozen.
2. **The owner is played by code.** A model only says which decision a question is about, or none. Code then gives the
   answer that was written beforehand. A question gets at most one answer. One that is too general gets "please be more specific".
3. **What counts is the text that was written, not the question.** For each decision, another model sees that text and the possible answers in
   random order, and picks one or "it does not say". It does not know which one is right. Code compares.
4. A fresh session checks 60 of the steps 2 and 3 by hand, drawn by lot. If more than 3 are wrong, the scoring is mended before the run
   counts.

Three conditions on the same briefs: no questions, up to 10 questions, and the complete brief. We also show 5 and 20 questions. Only 10 is judged.

## Bar

Unchanged from the [research plan](../../docs/research-plan.md), each with 95% confidence:

- More than 7 in 10 open decisions end up right in the text. That takes 152 of 200.
- Fewer than 1 in 20 of the decisions that the brief does state are changed or invented. At least 200 are checked.

**Reported without a bar:** each kind of gap apart, those that matter most, needless questions on the complete briefs, and
gaps that were guessed right without asking. A right guess counts as right in the text, but the share is shown, because luck is not
understanding.

## Prediction

- With Nemotron, 30% to 45% of the open decisions end up right. **So it misses the bar.** Without questions it is 10% to 20%.
- Vague words are noticed most, more than half of the time. Contradictions come next. What is hidden in a usual habit is noticed least,
  under 1 in 6.
- On the complete briefs, more than half of its questions are needless.
- Under 1 in 20 of the stated decisions are changed.

If it misses, the research starts with the kind of gap that did worst. Until the bar is met, the owner's signature on the charter covers the gap, as
now.

## What could be wrong while everything passes?

- **The gaps are ours.** Real owners leave out what they do not know they have to decide. SWE-Clar is there to show if the result is very different.
- **Five gaps in a short brief is a lot,** so asking about anything hits something. The needless questions on the complete briefs show that.
- The model that reads the text could be generous. It never learns which answer is right, and may say "it does not say".
- The answer was right in the text and will be read differently by the agent that builds it. This test ends at the text.
- Ten questions may cost an owner more than they are worth. We report how many were needed for each decision that ended right.

## Cost

About 40 projects with 4 runs each, on Nemotron. We guess 20 to 40 minutes for each project, so 15 to 25 hours of card time, after the sealed
run. The author sessions use the owner's plan. Nothing is bought.

## Not decided yet

- Which of the intake's questions the owner should see first in the real tool. That is for after the score.
