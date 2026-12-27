# The third real try: does it still go against the owner's own words?

**Written on 26 December 2026, before any model had read one of the four new ideas, and before the changed planner had met a real model at all.** The owner allowed it: new ideas only, Gemma, and one more hour of the card in all.

**This is a look and no score,** like the two before it.

**Changed on 27 December 2026, still before any model had read one of the four new ideas,** because the owner asked for shorter pages and for a clean blind test: [what changed](#changed-before-the-first-new-idea).

## The aim

In the [second try](../real2/README.md), 7 of Gemma's 32 suggestions gave up something that the idea says, and the page never mentioned it. [Five things were changed](../real2/README.md#what-was-changed-because-of-it) since then. This try shows whether they work with a real model. Noticing more is not the aim: nothing was changed for that.

## What runs

- **First a trial with an old idea,** [the French words](../real2/words.txt), to find faults of ours in the new calls. After it we may still change something. It isn't counted.
- **Then four new ideas,** once each and in this order: [pocket money](pocket-money.txt), [running](running.txt), [recipes](recipes.txt) and [the choir](choir.txt). We wrote them, and we know how the planner works. From the first of them on, nothing is changed.
- **One hour of the card in all,** the trial included. An idea is only begun if 15 minutes are left, so the last one may be missing.
- **Only when the road to the sealed score doesn't need the card.** The server and the model stay as they are.

## What is counted

We count it ourselves, and there is no second page to compare with, so nobody can count blindly this time.

| | What | Second try | What we want |
|---|---|---|---|
| 1 | Suggestions that give up something the idea says, **and the page doesn't say so** | 7 of 32 | at most 2 in all |
| 2 | Pages that say that their own suggestions don't fit together | 3 of 4 | none |
| 3 | Pages on which a side issue stands before a question about what the program is for | not counted | none |
| 4 | Wrong amounts that are not marked | 1 | none |
| 5 | False warnings that something can't be built | not counted | at most 1 in all |

**Also counted, without a mark that we set:**

- **"TAKE CARE" without reason:** the page warns of a loss that is none. Whoever warns of everything has not looked.
- **Real contradictions:** how many are noticed, and whether the suggestion keeps something of both sides. There are five: two in the pocket money, one in the running, two in the recipes.
- **False contradictions.**
- **The [points](points.json)** that a good set of questions would notice, 35 in all. "In part" doesn't count.
- **The time** until the first question, which has to stay within 5 minutes, and until the last.

## Prediction

- **1:** two or three still slip through. The look at each pair asks the same model that made the suggestion, and what it doesn't see there, code can't see either.
- **2 and 4:** none. Code makes sure of the first, and there are few amounts.
- **3:** one page still has the wrong order.
- **5:** at most one.
- **"TAKE CARE" without reason:** several, perhaps one on each page.
- **Points:** 35% to 45%, as before.
- **Time:** the first question within 4 minutes, and all of them within 16. That is longer than before, because each question is looked at once more.

## Changed before the first new idea

**The owner's decision of 27 December 2026.** They had chosen Gemma's page of the board games because it is easier to read. That choice was not fully blind, and it says nothing about which page understood the idea better.

- **The pages are shorter,** whichever model writes them: [what is on the screen, and what is behind "Show details"](../README.md#what-is-on-the-screen-and-what-is-behind-show-details). For that, the questions to the model changed as well. They now ask for answers of at most 15 words, for a reason in one short sentence, and for questions that are clear without the owner's sentence beside them. So this try tests that too, and it can't be compared with the second one in everything.
- **Both models do the four new ideas.** Gemma as planned. Claude in one fresh session (Opus 5.6) on the owner's plan, as [in the comparison](../real2/README.md#is-it-the-model-or-our-questions), within the 8% that they allowed. It doesn't need the card. The hour of the card stays, and Gemma's trial with the old idea counts towards it.
- **The blind pair is the pocket money.** It is named here, before anybody has seen a page, so that nobody can pick a pair that suits. If one of the two pages can't be finished, it is the running, then the recipes, then the choir, and we say so.
- **The owner gets "Page 1" and "Page 2"** in random order and in the same layout, and answers two questions: which is easier to answer, and which understood the idea better?
- **Nobody comments on the pages before that.** Until the owner has answered, there are no counts, no pages and no names in a report or on GitHub, and nobody opens the file that says which is whose.
- **Counted as well, for each page, beside the points noticed:** the words that the owner has to read before they can answer all questions, and how many answers have more than 15 words.
- **Who counts the points:** we do, with the names hidden. Claude stands on both sides here again: the same model made up the ideas and the points. That may favor it.
- **Our predictions above were made for the longer pages.** They stay as they are. For the words we expect 450 to 700 on a page with eight questions, for both models, and at most one answer in ten over 15 words. About the owner's choice we predict nothing here, because it could sway them.
- **The order, written down on 27 December 2026 before Gemma's trial.** Claude did the four ideas at about 03:30, and Gemma's trial with the old idea only comes after that. We had planned the trial first, so that we could still change something. Now we can't: the questions to the model, the code and the layout stay exactly as they were for Claude (`060b45c`), whatever the trial shows. If it shows a fault that makes the pages useless, both models begin anew with the corrected version, and we say so.

## The owner's blind choice

**Written down word for word on 27 December 2026, before anybody looked up which model made which page.** The owner had seen no names, no counts and no comments on either page.

> My blind choice: Page 1 is better than Page 2.
> • Easier to answer: Page 1
> • Understood the idea better: Page 1
>   Page 1 seemed to have better suggestions for the issues that were facing the build. It had better and more thoughtful answers.

One person choosing once is a hint, not proof.

## What came of it

**Page 1 is Claude's, and Page 2 is Gemma's.** We looked that up after the choice above had been committed (`015e748`). Both pages are here as the owner got them: [page 1](page-1.html), [page 2](page-2.html).

A fresh session counted all eight pages, in random order and without names, with the [same brief as last time](../real2/brief-for-the-counting.md). It is a Claude too. Every point that it calls noticed has its words on the page.

| | Points noticed, Claude | Gemma | Suggestions against a sentence of the idea, Claude | Gemma | Words to read, Claude | Gemma |
|---|---|---|---|---|---|---|
| **Pocket money, the blind pair** | 3 of 9 | 3 of 9 | 2 of 6 | 2 of 8 | **589** | 666 |
| Running | 1 of 8 | **4 of 8** | 1 of 4 | 4 of 8 | **466** | 755 |
| Recipes | **8 of 9** | 4 of 9 | 0 of 8 | 2 of 8 | 891 | **724** |
| Choir | 2 of 9 | **3 of 9** | 1 of 4 | 1 of 8 | **422** | 702 |
| **Together** | **14 of 35** | **14 of 35** | **4 of 22** | **9 of 32** | **2,368** | **2,847** |
| Noticed only in part, beside that | 10 | 10 | | | | |
| **Of those suggestions, the page doesn't say what they give up** | | | **0 of 4** | **9 of 9** | | |

**Does the owner's choice fit the counts?**

- **Easier to answer: yes.** Page 1 has 6 questions and 589 words, and page 2 has 8 questions and 666 words.
- **Understood the idea better: the points don't show it.** Both pages notice the same three points of nine, and both have two suggestions against a sentence. So the points neither confirm the choice nor speak against it.
- **What the owner gave as the reason, better suggestions, does show in the other count.** For both contradictions, page 1 looks for a way in between and says what is lost with it. Page 2 takes one of the two sides and doesn't say that the other sentence gives way.
- **One person choosing once is a hint, not proof.**

**These points are no fair comparison of the two models:**

- **On three of Claude's four pages there is only the first of two batches.** There the tool called the idea very open, so it asked only the basics and said that more follows. Gemma called none of them very open. So Claude had 22 questions and Gemma 32. The points that a second batch would find are missing, because nobody has answered the first one.
- **On the only page that is complete for both, the recipes,** Claude notices 8 of 9 and Gemma 4 of 9. That is one page.
- **It can't be compared with the last try either** (Claude 26 of 30, Gemma 11). The ideas are others, the pages were longer, and there was no second batch to wait for.

**What we had promised to count, for Gemma's pages:**

| | What | What we wanted | Gemma | Our prediction |
|---|---|---|---|---|
| 1 | Suggestions that give something up, and the page doesn't say so | at most 2 | **9: missed** | 2 or 3: wrong |
| 2 | Pages that say that their own suggestions don't fit together | none | **All 4: missed,** with 5 questions in all | none: wrong |
| 3 | A side issue stands before a question about the purpose | none | **1: missed.** For the running, "faster" comes last | 1: right |
| 4 | Wrong amounts that are not marked | none | none that we found | none: right |
| 5 | False warnings that something can't be built | at most 1 | 1: met. The watch that gives the kilometers | at most 1: right |

- **The look at what a suggestion gives up doesn't work with Gemma.** It was built after the second try for exactly this, and there it had been 7 of 32. Asked whether "Both should get the same" still holds if Mia gets more, Gemma answers: kept in full. It does see the loss in answers that it doesn't suggest. For Claude, the same check found all four.
- **Real contradictions:** Gemma notices all 5, and Claude 4. For the running, Claude's page sets the bad days against the page at the end of the year, and not against the skipped days.
- **Claimed contradictions that are none on our list:** 3 by Claude and 2 by Gemma. All of them are real tensions, such as half an egg against the right amount.
- **"Take care" without reason:** none by either. All four of Claude's have a reason, and Gemma's pages have none at all. We had expected several.
- **Points:** Gemma 40%, as predicted (35% to 45%).
- **Time until the first question:** Gemma 174 to 212 seconds, and at most 13 minutes for a whole page. Claude 111 to 174 seconds, and at most 5 minutes.
- **Answers over 15 words:** none of 146, for both models. In the last try it was 94 of 157.
- **Words on a page with eight questions:** 666 to 891. We had predicted 450 to 700, so that was too low.

Gemma used 57 of its 60 minutes of the card, and the verifier's fingerprint was the same before and after. All replies and pages are here as they came: [Claude's](claude/), [Gemma's](gemma4/), the [trial with the old idea](trial/) and the [counts](counts/).
