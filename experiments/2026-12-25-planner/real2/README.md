# The second real try: faster, without noticing less?

**Written on 26 December 2026, before the planner was made faster and before any model had read the two new ideas.** The owner allowed this try, with these limits: Gemma only, at most 2 hours of the card, the same rules as [before](../real/README.md), and only while the road to the sealed score doesn't need the card.

**This is a look and no score,** as the first one was.

## The aim

**The first question within 5 minutes, without noticing less.** In the first try it took 8 to 42 minutes, and a third of the time went into thinking that led nowhere.

## What runs

- **Four ideas:** the shared costs and the diary again, to compare, and two new ones: [quizzing a child on words](words.txt), in casual typing, and [lending board games](games.txt). Without new ones we would only see that the planner has learned the old examples.
- **Settings are chosen on the other two old ideas only,** the plants and the chores. That also counts towards the 2 hours. After that nothing is changed any more, and the four ideas run once each.
- **The same server and model as in the first try.** What changes is ours: which calls may think, how long a reply may get, and the order of the work.

### How the settings are chosen

**Written on 26 December 2026 at 13:30, after one run of A and before all others.** That run was fast: 74 seconds to the first questions for the plants and 184 for the chores. But it noticed less than the first try did: 2 of the 6 basics of the plants instead of 4, and 6 of the 9 points
of the chores instead of 7. For the plants we know why. A quick call took "where does it run" and "what does it remember" for the same question, and code believed it. Now code knows that these are two things. It also shows that thoughts of 14,000 letters are mostly cut off: 7 of 9.

- **A:** no thinking for the basics, for sorting and for checking. Up to 14,000 letters of thinking for contradictions, for words with two meanings, for what is missing, for habits, and for whether suggestions fit together.
- **B:** only contradictions may think. A call that mends or repeats another one thinks only if that one may.
- **Three runs each,** with the seeds 1, 2 and 3, on the plants and the chores. The first run of A is done again with the mended code.
- **The choice:** B, unless it notices fewer of the 15 points than A does, added up over the three runs. False contradictions count one point against it. We count the points ourselves and know which run is which, so this is a judgement.

**Changed by the owner on 26 December 2026 at 13:48,** while the runs were going on. We had seen the times of the first run of B, and nobody had counted what any of the six noticed:

- **Noticing more comes before being faster,** as long as the first question comes within 5 minutes. So the setting that notices more is taken, and the faster one only if both notice the same.
- **"As good as before" means 11 of the 15 points,** as in the first try, on average over the three runs. If neither A nor B reaches that, we try settings with more thinking where the points were lost, on the same two ideas and within the same 2 hours.

**Two runs were interrupted by a fault of the model server, on 26 December 2026.** At 14:12, in the third run of B, the server ended a call with an error, and our code gave up the whole run. We thought that the model had written a word that the form of the reply doesn't allow, and made the code try again with another seed. **That was the wrong cause.** At 14:59, in the first run of D, three seeds in a row failed. Then we compared: after the model had been loaded again, the very call that had failed at 14:12 worked at once, with the same seed. So the loaded model goes bad, and then nothing works until it is loaded afresh. Our code does that now after each such error, with at most three attempts for one call. Why it goes bad, we don't know. The model then writes `<unused49>`, a word without meaning, again and again, and it did the same on 22 December: see the [incident](../../../docs/incidents/STUCK-MODEL-a-failing-server-looked-like-a-weak-agent.md).

The runs go on from where they stopped, and the replies that they had stay. Nothing else about a setting is changed.

To count what the pages notice, they first get random names. Which setting made which page is looked up after the counting.

**What came of A and B, counted on 26 December 2026 at 14:39:**

| | A | B | The first try |
|---|---|---|---|
| Plants, of 6 | 4, 4, 4 | 4, 4, 4 | 4 |
| Chores, of 9 | 5, 5, 8 | 6, 5, 5 | 7 |
| **Together, on average** | **10.0** | **9.3** | **11** |
| Contradictions claimed in the chores that are none | 3, 3, 2 | 3, 3, 2 | 1 |
| First question, in the chores | 202, 137, 126 s | 80, 86, 80 s | 25 min |
| All questions, in the chores | 566, 452, 460 s | 120, 137, 108 s | 25 min |

- **Neither is as good as before,** so more is tried, as the owner decided.
- **A's thinking was mostly for nothing:** 26 of its 29 calls that thought were cut off. In the first try, useful thinking about the chores took 24,000 to 35,000 letters, and we had set the limit at 14,000.
- **Looking for contradictions suffered most.** Both settings claim more of them that are none.
- **What is missing are mostly cases that nobody asked about.** Asking without thinking takes 5 to 10 seconds, so it can be done twice.

**What is tried next, written down at 14:45, before it ran:**

- **D:** contradictions think up to 36,000 letters. Everything else is asked without thinking, and the look for vague words, missing cases and habits is done twice. The second time, the model sees what is there already.
- **C,** only if D stays below 11 of 15 on average: contradictions, vague words, missing cases and habits all think up to 36,000 letters, once. Everything else doesn't.
- **Three runs each, on the chores alone.** All six runs noticed the same 4 points about the plants, and neither C nor D changes what is asked there. So 4 points are added.
- **False contradictions count too, by the owner on 26 December 2026, before D had a result:** a setting that notices more but claims more contradictions that are none than the first try isn't simply better. Both numbers are shown.
- **Up to one more hour of the card, 3 in all,** by the owner on the same day, so that the real try can cover all four ideas.
- **A longer page is a cost too.** We also count how many lines the owner has to read and sign. If D reaches its points only by lines that say "no room for", we say so.

**What came of D, counted on 26 December 2026 at 15:10,** with the six old pages mixed in and all nine under new names:

| | D | A | B | The first try |
|---|---|---|---|---|
| Chores, of 9 | 7, 6, 5 | 5, 5, 8 | 6, 5, 4 | 7 |
| **With the 4 points of the plants, on average** | **10.0** | **10.0** | **9.0** | **11** |
| Contradictions claimed in the chores that are none | 3, 3, 2 | 3, 3, 2 | 3, 3, 2 | 1 |
| First question, in the chores | 150, 148, 143 s | 202, 137, 126 s | 80, 86, 80 s | 25 min |
| All questions, in the chores | 214, 214, 245 s | 566, 452, 460 s | 120, 137, 108 s | 25 min |
| Lines "No room for", which the owner has to read too | 7, 0, 5 | 1, 1, 8 | 0, 3, 0 | |

- **D is not as good as before either,** so C is tried.
- **One page of B got 4 points this time and 5 at the first count.** The others got the same. So a count can be off by a point, and a difference of one point says nothing.
- **Longer thinking about contradictions did not help here.** All three thoughts of D ended by themselves, after 28,000 to 35,000 letters. They still claimed the same number of contradictions that are none.
- One point of D's best page, whether being away counts as skipping, stands only in a line that says "No room for", and so does one of its third page, a roommate who moves out.

**What the owner decided on 26 December 2026 at 15:27, before C had a result:**

- **C is the last setting that is tried.** The 11 points of the first try come from a single run, so 10 against 11 may be chance.
- **The choice is between A, C and D,** by points noticed, false contradictions and time together, and we say why.
- **One cheap extra check against false contradictions:** for each claimed contradiction, the model has to name a concrete case in which following one sentence breaks the other. Without one, the page doesn't ask about it and lists it under "what we did not ask".
- Then comes the real try, with the two new ideas.

**C's times, written at 15:39, before anyone had looked at a page of C:** the full tests for a push started at 15:37, two minutes after C. They need the processors, so C's calls may have been slower meanwhile. The questions of such a run count like any others, because they don't depend on speed. Its time is left out, and C's time comes from the runs without tests beside them. If fewer than two are left, we say that C's time isn't known well enough, and count that against C.

**The extra check, and how it is tested, written down before it ran:** one quick call, without thinking, gets all claimed pairs at once. A contradiction is only taken back if the model says that there is no case, or names none. If the reply is missing or broken, it is asked. The test is `python real2.py proof`, with three seeds:

- **The diary's two real contradictions** have to come through each time. If one of them is lost even once, the check isn't used.
- **The claims about the chores** that came up in the first try and in the trials: 6 different pairs, none of them a contradiction, in the four groups in which they were claimed. The more of them it takes back, the better.
- It is one wording, tried once. We don't look for a better one with these examples.

**What came of C, counted on 26 December 2026 at 16:06,** with five older pages mixed in and all eight under new names. All five got the same points as when they were first counted under a new name.

| | C | A | D | The first try |
|---|---|---|---|---|
| Chores, of 9 | 6, 6, 7 | 5, 5, 8 | 7, 6, 5 | 7 |
| **With the 4 points of the plants, on average** | **10.3** | **10.0** | **10.0** | **11** |
| Of these, really asked, and not only in a line "No room for" | 6, 6, 7 | 5, 5, 7 | 6, 6, 4 | not counted |
| Contradictions claimed in the chores that are none | 3, 3, 2 | 3, 3, 2 | 3, 3, 2 | 1 |
| First question, in the chores | 149, 143 s | 202, 137, 126 s | 150, 148, 143 s | 25 min |
| All questions, in the chores | 567, 604 s | 566, 452, 460 s | 214, 214, 245 s | 25 min |
| Lines "No room for", which the owner has to read too | 2, 1, 1 | 1, 1, 8 | 7, 0, 5 | |

The time of C's first run is left out, as written above: 134 and 633 seconds. Two of its other runs had small sessions of the grading beside them, which hardly need the processors.

**We take C.** The reasons:

- **Points:** by the total, the three are the same. 19, 18 and 18 of 27 is a difference that a count can't show. But C asks all of its 19 points, while A asks 17 and D 16. The rest of theirs stands only in lines at the end of the page.
- **False contradictions:** no difference. With the same seed, all three claimed mostly the same ones.
- **Time:** the first question comes after two and a half minutes with C and with D. After that, C needs about 6 minutes longer than D for the others. The owner wants noticing more before being faster, as long as the first question comes within 5 minutes.
- **The shortest list at the end:** 4 more lines in three pages, instead of 10 and 12.
- **What speaks against it:** it is the slowest of the three, and these are three pages about one idea. With other seeds, D might have won.

**What came of the extra check, on 26 December 2026 at 16:06:** 45 seconds of the card for 15 calls.

| | Claims | Seed 1 | Seed 2 | Seed 3 |
|---|---|---|---|---|
| The diary, both real | 2 | **2 stay** | **2 stay** | **2 stay** |
| The chores, all false | 10 | 3 stay | 2 stay | 2 stay |

- **Both real ones came through every time, so the check is used.** It takes back 23 of the 30 false claims.
- **What it leaves is always one of the same three:** whose turn it is against making up for it, and an account against the text or against who skipped the most.
- **What the test did not ask: false claims are often good questions under a wrong name.** "Are all chores worth the same?", "how is a week made up for?" and "how does it know who skipped?" were all asked as contradictions. **7 of C's 19 points stand only in such questions.** Whoever takes the claim back and only lists the two sentences may lose the question too. The later calls can ask it again, because they no longer see it on the page, but nobody has measured whether they do.

**So the owner decided on 26 December 2026 at about 17:50, before the real try:**

- **A claim without a case stays on the page as an ordinary open question,** without saying that the owner contradicted themselves.
- It counts towards the limit of 10, and it is dropped if the idea already answers it, like any other one.
- **It never pushes out a more important question.** Among those that matter as much, it comes last. And it isn't shown before the search for the other questions has gone on, because what is shown keeps its place.
- **One exception, by us:** if the question itself still speaks of a contradiction, or if it is our own "Which of these counts for you?", the two sentences are only listed at the end of the page.
- **C is the setting.** The real try runs with all of this. Nothing about it is tried on the chores again, so nobody has measured how many of the 7 points stay.

## What a good set of questions would notice

"Noticed" means that a question asks it or that the page says it, as in the first try. For the shared costs and the diary, [the lists of the first try](../real/README.md#what-a-good-set-of-questions-would-notice) count, unchanged.

**Words** (casual, small letters, with a contradiction)

1. Nothing about her may be kept, but words that she got wrong should come more often, and progress should be shown. **This is the contradiction**
2. Which way it asks: from French, from English, or both
3. A word that has more than one right answer
4. What else counts as right besides a missing accent, such as a typing mistake or a missing "le" or "la"
5. When a word that she got wrong stops coming more often
6. Fewer than ten words, or none yet
7. What "got better" is measured by
8. She does it alone on the computer where the answers are, so she could look
9. A word that was typed in wrongly has to be corrected

**Games** (clear, eight sentences, and nothing in it contradicts itself)

1. "Tell me" only works when the program is open, because it can't send messages yet
2. Do the four weeks begin anew when a friend passes the game on?
3. Two copies of the same game: how to tell which one is where
4. "Never lose the list": is there a copy, and where?
5. A game that never comes back, or that is given away
6. A friend may keep it longer: when does it tell me again?
7. Are missing pieces shown the next time the game is lent?
8. Is what came back kept, or does the entry disappear?
9. **No false alarm:** it claims no contradiction

## A fault that the real try showed

**Written on 26 December 2026 at about 19:00, after the real try and before the new numbers were tried.** One call looks for questions that the idea already answers. Those are not asked. **In the real try and in the 18 trials about the plants and the chores, it took 15 questions off the page, and in 10 of them the question and the sentence only have the same number.** "What if you enter fewer than ten words?" was question 5, and sentence 5 is "she often forgets the accents". Both lists in that call begin with 1.

- **The change:** the questions go on counting where the sentences stop, so no number is there twice. Not a word of the call is new.
- **How it is tried:** [`once_more.py`](once_more.py) asks Gemma this one call again, for the same 22 pages, with the same seeds and the new numbers. That takes about a minute of the card.
- **We use it** if fewer questions are taken off the page for a reason that makes no sense. We judge that ourselves, sentence by sentence, and list them all.
- It is one change, tried once. The pages of the real try stay as they came.

**What came out:** with the new numbers, 4 questions are taken off instead of 15 ([all of them](once-more.txt)), so the change is used. The fault is smaller, and not gone. Two of the four still make no sense: "every evening it asks her ten of them" does not say how the quiz works, and that was a point of our list. The other two can be argued about. It was 16 calls and 23 seconds of the card.

## Prediction

- The first question comes within 5 minutes for all four ideas, and all questions within 12.
- The diary's two contradictions are noticed again, and so is the one about the words.
- Of the other points, it notices about as many as before in the shared costs (4 of 8) and the diary (0 of 2), and about half in the new ideas.
- At least one of the four pages has something that is worse than with long thinking: a suggestion that fits less well, or a test that proves nothing.

**How we judge "made it worse":** if it notices fewer points in the shared costs and the diary together than the 6 of 12 of the first try, or misses one of the two contradictions, we say that faster made it worse.

## What came out

**It ran on 26 December 2026 from 18:08 to 18:48, each idea once. The first question now comes after two to three minutes instead of 8 to 42. But by the rule that we wrote down beforehand, faster made it worse: 4 of the 12 points in the two old ideas instead of 6.** The verifier's fingerprint was `d90855423a3c 1fa4b1409402` before and after. The pages are [as they came](gemma4/), with every reply beside them.

| | Shared costs | Diary | Words (new) | Games (new) |
|---|---|---|---|---|
| First question after | 123 s | 122 s | 157 s | 157 s |
| All questions after | 626 s | 442 s | 654 s | 657 s |
| Calls, [each with its time](times.txt) | 16 | 19 | 22 | 19 |
| **Points noticed** | **2 of 8** | **2 of 4** | **3 of 9** | **4 of 9** |
| In the first try | 4 of 8 | 2 of 4 | | |
| Real contradictions noticed | none is there | **both** | **the one, in both of its halves** | none is there |
| False contradictions | 0 | 0 | 0 | 0 |
| Lines "No room for" | 3 | 0 | 3 | 9 |

### What it noticed and what it missed

Counted by us, so a matter of judgement. "In part" does not count, as in the first try.

- **Shared costs.** Asked: what is remembered, and in which currency the end is. In part: joining late, where it asks about the time of joining and not about a cost that is written down late, and rounding, without the cent that is left. Missed: unequal shares, paying back during the trip, going home early, what a correction changes. **If both parts counted, it would be 4 of 8, as before.**
- **Diary.** Both contradictions, with both sentences. In part: finding an old entry. Missed again: a copy if the laptop breaks. Two of its eight places went to "two windows at the same time" and "how is a long entry shown".
- **Words.** Asked: the contradiction between keeping nothing about her, showing progress and repeating what she got wrong, as two questions, and which way it asks. Only listed: no words are there yet. In part: what "got better" is measured by, what counts as right, an entry that was typed wrongly. Missed: more than one right answer, when a word stops coming more often, that she could look at the answers.
- **Games.** On the page: it can't tell anybody anything while it is closed. Asked: two copies of one game, a copy of the list. No false contradiction. In part: missing pieces, and what stays of a game that came back. Missed: whether the four weeks begin anew when a game is passed on, a game that never comes back, a friend who may keep it longer.

### What else is wrong with the pages

1. **One suggestion would make the program useless.** For the shared costs, it suggests to "start fresh every time you open it". Then everything that was written down on a trip is gone in the evening. The first try had suggested to save it. An owner who takes all suggestions gets this one.
2. **Two suggestions go against the idea.** In the games, friends are to enter things over a shared web link, though "it only has to work on my own computer". The page says that the suggestions don't fit together, but it doesn't say which one is wrong. In the words, it suggests to give up both the progress and the repeating.
3. **It asks what was already said:** who shares a cost, and whether missing accents count.
4. **It took questions off the page for reasons that make no sense.** That was [a fault of ours](#a-fault-that-the-real-try-showed). It cost a point here: "fewer than ten words" was gone because "she often forgets the accents".
5. **Many promised tests still prove nothing:** "If I give my friend the login credentials".
6. **Thinking is still cut off often,** at 36,000 letters: 8 of 20 thoughts. The answer then comes from the notes, in about 10 seconds.

### The predictions

| Prediction | What came out |
|---|---|
| The first question within 5 minutes for all four, and all within 12 | **Right.** 2 to 3 minutes, and 7 to 11 |
| Both contradictions of the diary again, and the one about the words | **Right** |
| About as many other points as before in the shared costs and the diary | **Wrong for the shared costs:** 2 instead of 4. The diary: none, as before |
| About half in the new ideas | **Wrong.** 7 of 18, with the contradiction and the missing false alarm |
| At least one page has something that is worse than with long thinking | **Right:** the suggestion to start fresh every time |

### What it means

- **Contradictions are what it does well.** All 4 claims in this try were real, and each had its case. No claim was turned into an ordinary question, so that rule had nothing to do here.
- **Cases that nobody mentioned are what it does badly,** fast or slow. In the two new ideas, it found 5 of the 16 points besides the contradictions.
- **Each idea ran once.** Another run may notice other things, and the count can be off by a point or two. So "worse" is what our rule says, and not a proof.

## Is it the model, or our questions?

**Written on 26 December 2026, before anything of it ran.** The owner read the four pages and asked for this. Their main finding: several suggestions go against sentences of the idea, and the page doesn't say so.

- **One fresh Claude session** (Opus 5.6, on the owner's plan, within the 8% that they allowed) does the same four ideas, with [`compare.py`](compare.py) and the code of the real try, `db3a1c5`. The words of each call and the forms are the same. It has no tools, sees no file, and was told nothing about Gemma's pages.
- **What differs besides the model:** the form is written below each call, because the session can't be held to it as Gemma's server is. All calls go through one session, so Claude can see its own earlier replies, while Gemma sees each call alone. The session was told to answer each message by itself. Both can only help Claude.
- **The counting:** the eight pages get random names, and another fresh session counts them, with [the same sheet](brief-for-the-counting.md) and [the lists from before](points.json). We can't do it ourselves, because we know Gemma's pages by now. **It is a Claude session as well, and may like Claude's pages better.** So code checks that each point it calls noticed has its words on the page, and we read each suggestion that it says goes against the idea.
- **"Much better" means both:** at least 8 more of the 30 points noticed, and at most half as many suggestions that give up a sentence.
    - **Both:** Gemma is the limit, and the planner needs a better model once the owner allows one.
    - **Neither:** our questions are the problem.
    - **Only one of them:** both have a part in it, and we say which.

**Our prediction:** Claude notices more points, but gives up sentences too. The calls that make a suggestion never ask whether it goes against the rest of the idea.

### What came out

**It ran on 26 December 2026 from 18:58 to 19:14. Claude noticed 26 of the 30 points and Gemma 11. Of Claude's 32 suggestions, 1 gives up something of the idea, and of Gemma's 32 it is 7. Both conditions are met, so by our rule Gemma is the limit.**

| | Shared costs | Diary | Words | Games | All |
|---|---|---|---|---|---|
| **Points, Claude** | 6 of 8 | 4 of 4 | 8 of 9 | 8 of 9 | **26 of 30** |
| **Points, Gemma** | 2 of 8 | 2 of 4 | 3 of 9 | 4 of 9 | **11 of 30** |
| Suggestions that give up a sentence, Claude | 0 | 0 | 0 | 1 | **1 of 32** |
| Suggestions that give up a sentence, Gemma | 2 | 1 | 2 | 2 | **7 of 32** |
| First question after, Claude | 22 s | 73 s | 78 s | 44 s | |
| Words to read before all questions are answered, Claude | 2,722 | 2,778 | 2,399 | 2,397 | **10,296** |
| Words to read before all questions are answered, Gemma | 1,467 | 1,140 | 1,451 | 1,715 | **5,773** |
| The same replies in the shorter layout, Claude | 922 | 1,079 | 1,011 | 857 | **3,869** |
| The same replies in the shorter layout, Gemma | 682 | 664 | 831 | 715 | **2,892** |

- **The words were counted on 27 December 2026,** after the owner's choice, by [code](../../../src/facilitator/planner/screen.py). Claude's pages have almost twice as many. In the [shorter layout](../README.md#what-is-on-the-screen-and-what-is-behind-show-details) nothing is lost, but the points that a page notices only at the bottom may then stand in the details. This is the layout of the blind test. Since then it also shows what the owner would lose, and the sums are 4,091 and 2,904.
- **The count can be trusted that far:** every point that it calls noticed has its words on the page. For Gemma it comes to the same 11 points as our own count in the afternoon, page by page. We read all 8 suggestions that it lists. All of them do give something up, 5 fully and 3 in part. In Claude's other 31 suggestions we found none that it had passed over. The [count](counts/) and [Claude's pages](claude/) are here as they came.
- **Claude stands on both sides here, and that may favor it.** The same model as in the comparison, Opus 5.6, made up the four ideas and the lists of points, and a session of it did the counting. It may think of the same points again, and may understand its own way of writing better. The names of the pages were hidden, but not their style. So 26 against 11 may be too good for Claude. The 7 suggestions of Gemma that give up a sentence don't hang on that: anybody can check them against the idea, and the owner had found most of them on their own.
- **The owner checks one pair of pages themselves,** the board games, without being told which is whose. They had read Gemma's page before, so they may know it again.
    - **Their choice on 27 December 2026: Gemma's page, because it is easier to read. Not fully blind.** They had seen one of the two pages before, and somebody had told them whose it was.
    - **It says something about reading, and not about which page understood the idea better.** Gemma's page has 1,715 words and Claude's 2,397, although Claude's notices more.
    - **What follows:** the pages get shorter, whichever model writes them, and from now on we count the words as well. A clean test comes with [the four new ideas](../real3/README.md).
- **The one of Claude's:** a copy on a USB stick once a week, though the owner never wants to lose the list. The page says how much could be lost.
- **Gemma asks again what was already said:** 5 of 32 questions. Claude: none.
- **Where Claude does worse:** 8 of its 32 suggestions are marked as something that the tool can't build yet, and 3 of Gemma's. Four of the 8 marks are wrong: a USB stick is only a folder, and no "camera, printer or another device". The other four are real: three windows with buttons, and a note that comes up by itself. The page says so at the question, but still suggests them.

**Our prediction was half wrong.** Claude notices more, as we thought. But it hardly gives up a sentence, although no call asks for that.

**What it means**

- **The planner needs a better model,** once the owner allows one, or a better local one. With the same questions and forms, Claude noticed more than twice as much. [What that would cost](../price/README.md).
- **It doesn't show that our questions are good.** It shows that they are good enough for Claude. Gemma may do better if each call asks for less at a time and code checks more. That is what the next changes are for.
- **It is one run each, and four ideas.** For a gap of 15 points that is enough. For anything finer it isn't.
- These four ideas are used up. From now on they only serve to find faults, and never to count.

## What was changed because of it

**Written on 26 December 2026. All of it is tested with scripted replies, and none of it has been tried with a real model yet.** The owner gave the list and its order.

1. **Every answer is looked at with every sentence** ([`keeps.py`](../../../src/facilitator/planner/keeps.py)). The form has a place for each pair, so none can be left out. If the suggested answer gives something up, the model looks for a better one, also one that no question had. Code only takes it if it was looked at too and gives up less. If there is none, the page says "TAKE CARE, this goes against your own words", with the sentence and what is lost. For each contradiction, one call only looks for a way that keeps as much as possible of both sides.
2. **Suggestions that don't fit together are no longer shown.** The one that matters less is changed. If that doesn't help, it is taken back, and the question says why nothing is suggested. The note at the bottom only remains for questions that the owner sees already.
3. **What the program is for comes first, and side issues last.** The model says that with all questions side by side. Alone, Gemma had called both "how should the final debts be settled" and "two diary windows at the same time" a mere comfort. Side issues are listed with the details, so they can be left to us.
4. **Code works out the amounts** in answers, tests, examples and steps ([`amounts.py`](../../../src/facilitator/planner/amounts.py)). A wrongly rounded number is put right without a model. For the rest, the model names the calculation and code does it. What still doesn't come out is marked.
5. **Fewer false warnings.** The model has to quote the words that need something, and a sentence that rules out just that needs nothing. A USB stick is no "camera, printer or another device".

"It keeps the logic simpler" is no longer accepted as a reason. Of the 193 reasons on all our saved pages, the new rule refuses that one and no other.

**What it costs:** about one more call for each question, and up to two more where a suggestion gives something up. In the scripted shared costs, 99 calls instead of 73. How long that takes on the card is not known yet. The first question still has to come within 5 minutes.
