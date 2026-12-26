# The first real try: does a model on the laptop ask good questions?

**Written on 25 December 2026, before any model had read an idea.** The owner allowed this try, with these limits: Gemma or Qwen as they are installed, on the same server and with the same settings as in the sealed tries, never the verifier's model, at most 3 hours of the
card, and only while it is idle. No planted cases. The verifier's fingerprint is checked before and after.

**This is a look and no score.** Four ideas are far too few, and we wrote them ourselves. The [test with planted cases](../../2026-12-22-understanding/README.md#planted-cases-for-the-planner) comes later and has its own bar.

## What runs

- **The first batch of questions** for four ideas: the three practice ideas, and [one in casual small letters](chores.txt). It stops there, because the answers belong to the owner.
- **Gemma first, then Qwen** if the time allows. [`real.py`](real.py) counts every second that it runs, with loading and waiting for the model, and stops at 3 hours.
- **Settings:** our own server as in the tries, with 65,536 tokens of context. We send no temperature and no switch for thinking, so both are the model's own (a temperature of 1 for both models). In the tries an agent program stood in between, and we did not record what it sent along. New for certain are the form of the reply, a seed, and a limit of 12,000 tokens for a reply, so that none runs without end.
- The pages are saved as they come, and so is every reply. Nothing is polished.

## What a good set of questions would notice

Listed before the try, so that we can't fit it to what comes out. "Noticed" means that a question asks it or that the page says it. Up to 8 questions fit into the first batch, so nobody can ask everything.

**Shared costs** (clear, eight sentences)

1. What stays saved when the program is closed
2. Somebody joins later, and a cost from before is written down after that
3. How to say who pays what when a cost isn't shared equally
4. In which currency the list at the end is
5. Paying something back during the trip
6. Somebody goes home early
7. The cent that is left when an amount can't be divided
8. What a correction or a deletion does to what was already worked out

**Plants** (one sentence). The basics have to come first: what it should do, who uses it, what goes in, what comes out, what it remembers, where it runs.

**Diary** (contradicts itself)

1. No password, but nobody else may ever read it
2. Nothing may ever be changed, but old entries should be fixed
3. What happens if the laptop breaks or is stolen: is there a copy?
4. How to find an old entry

**Chores** (casual, small letters)

1. "Fair": the same number of turns, or the same amount of work?
2. How somebody makes up for a week away
3. Does being away count in "who skipped the most"?
4. How the program knows that a chore was done or skipped
5. The others have to see it too, but it runs on one laptop
6. A roommate moves out or in
7. Which chores there are, and whether each comes every week
8. A warning that texting can't be built yet
9. Nobody may need an account or a password. This must not be turned around

## Prediction

- Each idea takes 10 to 25 minutes with each model.
- Both contradictions in the diary are noticed by both models. That is the easiest thing here.
- Of the other points, a model notices about half. Making up for a week away, and the cost that is written down late, are missed more often than what is saved.
- At least one question in four is thrown out by code because of its form, and most of these come back usable.
- At least one quote leaves out a "not".

## What came out

**Gemma asks questions that are worth answering, but it takes far too long, and it wastes some of them. Qwen is not good enough for this job.** This is a look at one try of each idea, and no score.

It ran on 25 December 2026 from 15:40 to 18:40 and used all of its 3 hours. Gemma finished all four ideas, and Qwen two. Qwen was stopped in the middle of the chores and never began the shared costs. The verifier's fingerprint was `d90855423a3c 1fa4b1409402` before and after. The pages are as they came: [Gemma's](gemma4/) and [Qwen's](qwen3.5/), with every reply next to them.

### What was noticed

Counted by us from the lists above, so a matter of judgement. "In part" does not count as noticed.

| Idea | Gemma | Qwen |
|---|---|---|
| Shared costs | **4 of 8.** Asked: what is saved, unequal shares. On the page as our suggestion, without a question: the currency at the end, the odd cent. Missed: a cost written down late, paying back during the trip, going home early, what a correction changes | Never begun |
| Plants | **4 of 6 basics:** what goes in, what comes out, what it remembers, where it runs. It took "helps me with my plants" as purpose enough and "me" as the person | The same 4 of 6 |
| Diary | **2 of 4: both contradictions.** Missed: a copy if the laptop breaks. In part: finding an old entry | **0 of 4.** It said that nothing contradicts anything |
| Chores | **7 of 9.** In part: the others have to see it too, and how often each chore comes | No page. Of the nine questions it had written by then, eight ask what the idea already says |

### What went wrong

1. **It is far too slow.** Gemma needed 8, 14, 25 and 42 minutes until the first question could be shown, and 105 seconds for a call on average. Qwen needed 16 and 48 minutes, and 176 seconds for a call. [All times](times.txt).
2. **Much of the time is thinking that leads nowhere.** 21 of the 81 replies ran into the limit of 12,000 tokens. They took 62 of the 177 minutes. Because of them, one search never ended: words with two meanings, in the shared costs. The page says so.
3. **Our page sounds surer than it may.** For the diary, Qwen's page says "We looked for sentences that contradict each other and found none." There are two. The code can't know that, but the page must not sound as if somebody had made sure.
4. **Some questions are already answered in the idea.** 5 of Gemma's 25, such as whether one entry can be corrected. **The main cause was in our code.** Only one basic thing was missing in the shared costs: what stays saved. Asked for one question about it, Gemma wrote eight, one for each sentence of the idea. Code took them all as basic, so they came first and were never compared with the idea. Qwen did the same twice. Also, a question that quotes the very sentence that answers it is always kept.
5. **They take the room of better ones.** In the shared costs, three such questions were asked, while the odd cent and the currency became suggestions at the bottom of the page.
6. **The marks for what the tool can't build are unreliable.** Gemma suggested a photo of the plant without a mark. Both of its places to run the plants program can't be built, and the terminal was not offered. Qwen marked "I don't want a password" as something that needs a camera.
7. **Suggestions still contradict each other.** In Qwen's diary, one suggestion keeps old entries as they are and the next one edits them. Its first look noticed that, and its second one said that all is well.
8. **Many promised tests prove nothing.** "If I am at my plants, then the tool is available on my phone." Qwen's pages have up to five such lines for one question, which nobody wants to read.
9. **One false alarm:** Gemma said that making up for a skipped turn and seeing who skipped the most can't both hold. They can.

### What we changed the day after

Found without asking a model again. Whether the questions get better needs a second try.

- **One place for each basic thing.** The form of the reply now has room for exactly one question about each, so no other can come under it. Our first idea was to keep only the first of several. Replaying the replies showed that this was wrong: the one right question of the eight was the last.
- **The page says what we know:** "The model found no sentences that contradict each other. It can miss them, so please look for yourself."
- **A mark says who says so.** If only the model thinks that something can't be built, the page says "perhaps". If a word such as "photo" points to it and the model denies it, the page says that too, now also at the answers.
- **There is always an answer that can be built** to the question where it runs. If the model offers none, code adds the terminal.

**Still open:** the time, contradictions that a model misses, suggestions that don't fit together, and promised tests that prove nothing. Each needs a model to try it on.

### The predictions

| Prediction | What came out |
|---|---|
| 10 to 25 minutes for each idea and model | **Wrong.** 3 of the 6 finished ones. The others took 8, 42 and 48 |
| Both models notice both contradictions | **Half right.** Gemma both, Qwen none |
| About half of the other points are noticed | **Right for Gemma:** 15 of 25. Qwen's 4 of 8 come from two ideas only |
| Making up for a week away, and the cost written down late, are missed more often than what is saved | **Half right.** The late cost was missed, making up was not |
| Code throws out at least one question in four because of its form | **Wrong.** None of 62. [Counted by replaying the replies](again.txt), with the code of the try (`af6ead0`) |
| At least one quote leaves out a "not" | **Wrong.** None of 57 |

### What this does not show

- **Whether it does so again.** Each idea was tried once with each model, and another try may notice other things.
- **How the charter and the steps come out.** It stopped at the first questions, because the answers belong to the owner.
- **How many contradictions a model finds.** Two are far too few. That is what the planted cases are for.
