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

Nothing yet.
