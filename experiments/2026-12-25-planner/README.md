# From an idea to a charter, its steps and its tests: what the owner sees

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

It asks you in the terminal. Later questions and lines depend on what you answer. Your answers are kept: if you stop, the same command goes on from there. With `--again` you begin anew.

```
facilitator idea --scripted experiments/2026-12-25-planner/shared-costs.json
```

### What is on the screen, and what is behind "Show details"

The owner reads a short page, whichever model writes it. In the terminal, `details` opens the rest of a question and `all details` the whole page. On a page in the browser it is a click.

| On the screen | Behind "Show details" |
|---|---|
| The question | The kind of question, and the owner's sentence. It is on the screen if the question is about a contradiction or points back at it |
| Short answers. We ask the model for at most 15 words | The example of an answer that is too long with it. "..." says so. An answer is never cut in the middle |
| One sentence with the reason for our suggestion, **and every further one that may say what you lose with it or have to watch out for** | What is left of the reason, and which answer is less work to build |
| In a few words beside the answer: that the tool can't build it yet, or that it gives up something the owner wrote | The whole explanation |
| Numbers that don't come out, and a "not" that the model left out | What the answers promise, and how we would test it |
| Of what we did not ask: contradictions, suggestions that take something away or can't be built yet, and what could not be looked for. For the rest, how many there are | Every single one, with the reason |

- **Nothing is lost.** Behind "Show details" stands the whole page as it was before, word for word. [Tests](../../tests/test_planner_screen.py) compare the two, also with the eight pages of the last real try.
- **What you sign is always in full.** The charter has the whole answers and each promised test, and none of that depends on the short page.
- **We count the words** that you have to read before you can answer all questions: for the shared costs 731 instead of 1,248.
- **Changed on 27 December 2026, after the blind choice:** at first only the first sentence of a reason was shown. The loss often stands in the second one, such as "If the stick is lost, nobody can open the diary", and so it was hidden. Now code shows each sentence with a word that may mean a loss or a duty, and the model is asked to begin that sentence with "But". When in doubt, a sentence is shown. For the eight pages of the last real try that makes 3.5% more words.
- **In the browser this is only a page in a file so far.** The interface doesn't show an idea's questions yet. When it does, it uses the same layout.

### From the signed idea to a build

Make a new, empty folder, choose the agent for it with `facilitator setup FOLDER`, and then:

```
facilitator start FOLDER --idea scripted-shared-costs
```

- **You type nothing again, and sign nothing twice.** Each step of the build is put together by code from exactly what you signed in the planner, so your signature counts there too. If one letter is different, you are asked.
- **You sign what an idea doesn't say:** what the agent may do, how the tests are run, the order of the steps, the time and the money. The tool suggests all of it.
- **Each requirement keeps its line of the charter and your own words.** You see them when you sign the plan and when you judge a step.
- **If you change the idea later,** the new plan takes over the steps that stayed the same. You are asked about each one that could be an old step in other words. Until the change is signed, nothing of it is built.
- **An idea never replaces a plan that came from somewhere else,** and it only begins in a folder without a program. The planner doesn't read existing code yet.

So far this way has only been tried with a scripted model, agent and judge.

### Your examples as tests in code

The verifier met its bar with examples in code, and did not without them. So after the steps, each signed "You see it like this" becomes a test, if it can. [This is the page](shared-costs-5-tests.txt) for the shared costs: 23 of 28 lines get a test,
3 of them doubtful, and 5 say why there is none. (It has one line more than the charter above, because the question that was left open is answered by then.)

- **You sign the plain words.** The page says in words what each test does, beside your own words. The code stands below, for whoever wants it.
- **The model writes no code for a test.** It fills in a form: which function is called, with which values, and what has to come out. Plain code turns that into a test, so nothing else can get in.
- **Code compares the test with your words.** Each name, amount and day in one has to be in the other, and what comes out by your words has to be looked at. "Trip" or "Person" stand where your words don't say which one.
- **Each test is tried before you see it.** The model writes a small trial version of the program. The test has to pass there. Then code changes what comes out, such as an amount by one cent, or two names that change places, and the model names a mistake
  that breaks just this line. The test has to fail each time. For the shared costs that takes about 13 seconds.
- **A test is never changed to fit the trial version.** Only that version is written again, and it hears which line fails, but never what a test looks like. It is thrown away afterwards. Neither the coding agent nor the verifier sees it.
- **What is unclear comes first, as doubtful.** You say that it means what you meant, or leave it out. Then one signature counts for all. A doubt can be a false alarm: line 21 is doubtful only because its words name 9.009, a step in between that no test looks at.
- **The coding agent is told how its program is called,** in each step only what that step needs. After a change of the idea, the functions and each test with the same words stay as they were.

**What this can't do:** see what only shows at the terminal, try 1,000 made-up things in any order, or tell whether a test shows all that its line says. Everything here has been run with replies that we wrote ourselves.

**Still to be measured: which model may write them.** For the [sealed set](../2026-12-22-sealed-set/README.md), 219 of 665 drafts by a local model had to be corrected. That was another task: there the model wrote Python. Here it fills in a form, and more is checked. So we will compare Gemma with a stronger model on
this job, on ideas that neither has seen. We count wrong tests that look fine, wrong ones that are shown as doubtful, and right ones that are.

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
| **Lines that affect each other** | Each line is looked at with every other one, also what the answers promise, what always has to hold and the owner's own lines. Code counts the pairs, the page shows the count, and one that is missing blocks the signature. A case that the model names is asked, gets a suggestion of ours, or stands at the top of the charter | Noticing the case |
| **"As few as possible"** | Words that promise the most or the least are found by code. Such a line says up to what size it holds and what happens beyond, or it says NOT CHECKED | Whether that size is true. For the example we [measured it](#as-few-payments-as-possible) |
| **Rounding** | Lines that divide, convert or work out a part need a rule for it. Without one, or without a reply, the charter names the open case | Whether the rule is complete |
| **What needs a decision** | The charter begins with an overview that names every line once. What we suggested without asking, and what changes a result, comes first, with our reason and the other answers. **Each such line has to be decided:** `keep 2` takes it as it stands, `decide 2` chooses something else. Nobody can sign before | Judging that no result depends on a small thing. So the other answers stand there too |
| **What always has to hold** | It stands apart as our addition, names the lines that it follows from, and is tried again after each later step | Finding it, and a test that really shows it |
| **The owner's own words** | Sentences are told apart without capitals or full stops too, also when each stands on its own line. In doubt the words stay together. A quote has to be whole words, and the page always shows the whole sentence. If the quote leaves out a "not", "never", "no" or a word like them, the page says so, a charter line is written again once, and the quote can't count as an answer | Reading the sentence rightly. Code knows [a list of such words](../../src/facilitator/planner/idea.py). "Ads are the last thing I need" has none of them |
| **What the tool can't build yet** | The warning stands at the question, at the sentence of the idea and at the owner's own words, before anything is signed. No steps are made from such a charter. Words such as "phone", "animations", "drag", "webcam" or "text me" count until the model clears them, and then the page still names the word and says what the model thinks | Noticing it without such a word |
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

## Where the questions to the model go

Shared costs took 93 questions to the model, and 56 of them only looked at pairs of lines. Now it takes 73. We counted with [a script](calls.py) and [the scripted replies](calls.txt). No model ran.

| When | Before | Now | Of these, pairs |
|---|---|---|---|
| Before the owner sees the first question | 12 | 6 | 0 |
| While the owner answers the first ones | 0 | 9 | 0 |
| After the first answers, up to the second batch | 27 | 28 | 17 |
| After the second answers, up to the charter | 53 | 29 | 13 |
| After signing, for the steps | 1 | 1 | 0 |
| **Together** | **93** | **73** | **30** |

It was 67 until a charter line with a bad quote got a second chance. The script has one on purpose, so it costs three questions here. Without a bad quote it costs none. Showing the first questions early costs three more, because what was found
later is checked together with what was there.

**The first questions come before the rest is worked out. 26 December 2026.** In the [first real try](real/README.md) the first question took 8 to 42 minutes. Now the model first looks for contradictions, then at the basics and at what a line leaves
open. If that gives a question that changes the plan, the owner sees it, and the model goes on while they read and answer. What code guarantees there:

- Nothing is shown before contradictions have been looked for. If that look fails, the page says so.
- A question that the owner has seen never changes, moves or goes away. If a later one is about the same thing, it is folded into the shown one. If a later one doesn't fit with it, the page says that.
- Small details wait until all is looked at, and the page says that we are still looking, and for what.
- Nothing can go to the next page before the whole batch is there. A stop in between loses no answer.

**What was saved costs nothing.** When lines were added, every old line was asked about the new ones. Now the new line is asked about all the others at once. The same pairs are looked at, and every page came out the same.

**Every pair, once.** 27 lines make 351 pairs, and all 351 are looked at. The 6 that leave a case open are looked at a second time, to see whether an answer has settled them. So the model gets 357 pairs in all.

**Corrected on 25 December 2026.** Before that it was 325 of the 351. Lines that were added after the look were never paired: what always has to hold, what the answers promise, and lines in the owner's own words. In the two other examples 8 and 21 of 36 pairs were
missing. The page still said that each line is looked at with every other one. The owner noticed it, because our own number, 331, didn't fit 27 lines. It counted the 6 pairs twice.

**Should code pick the pairs first, such as those that share an amount, a date or a person?** Not to leave any out. 6 of the 351 different pairs in this example leave a case open, and we know which:

| Kept are only pairs that share | Pairs | Cases found |
|---|---|---|
| a word | 201 of 351 | 4 of 6 |
| a word other than "cost" and "trip" | 154 | 4 of 6 |
| an amount, a date, a person or a currency | 278 | 5 of 6 |
| two of these four | 151 | 2 of 6 |

The strict one even loses "correct a cost" with "type exact amounts", the case that led to this check. The lines that clash often use other words for the same thing. These are six cases of our own, so this shows that a filter can miss some, and not how often.

**What we would do next, in this order, once a real model may run:**

1. **Measure the time first,** for each kind of question.
2. **The same beginning in each question,** with the list of lines on top. The server then doesn't have to read it again. The same pairs are looked at.
3. **Work while the owner reads and answers.** Lines that come straight from the idea can be compared before the answers are there.
4. **Several lines in one question.** Two at a time would make about 15 of the 30. Code could pick here: pairs that share something are asked alone, and the others together. It may make the model less careful, so it only stays if the
   [planted cases](../2026-12-22-understanding/README.md#planted-cases-for-the-planner) are noticed as often as before.

## What it costs and what is not known

- **Many questions to the model.** Shared costs take [73](#where-the-questions-to-the-model-go). In the [first real try](real/README.md) the first 12 alone took 42 minutes. A [second try](real2/README.md) is to show what the changes are worth.
- **27 lines to sign.** 4 of them need a decision, 14 are the owner's own words and choices, 3 were left to us, 5 are small, and 1 follows from the others.
- Only pairs are looked at. A case that needs three lines at once can still be missed.
- 5 lines for a step is a guess. In the one real build, the steps had 2 or 3.
- The code can't tell whether a step's test uses something that is only built later. The model is told, and the owner sees it.
- **The tests in code cost more questions:** 16 more for the shared costs. That is one for each step, up to two more where a test doesn't fit your words, and one each for the functions, the trial version and the mistakes. They are not in the 73.
- **Before the planner is scored it needs a fingerprint of its own,** as the verifier has one. Then a score only counts for the prompts and the code that it was measured with.

`python experiments/2026-12-25-planner/show.py` writes the pages again. Tests check that they are the ones that the code makes.
