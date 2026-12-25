# TURNED-WORDS: a quote could say the opposite of what the owner wrote

**Report ID:** TURNED-WORDS · **Date:** 2026-12-25 · **Status:** fixed before use
**Found:** by the reviewer, who tried the [planner](../../experiments/2026-12-25-planner/README.md) with texts of their own on the day it reached GitHub. No real model and no real idea had been through it.

## Problem

Three faults in how the planner reads an idea:

1. **Casual typing was one sentence.** A sentence only ended before a capital letter or a digit. Five sentences in small letters counted as one, even with each on its own line.
2. **A quote could turn the owner's words around.** From "I don't want a password" it accepted the quote "want a password", and a line of the charter could rest on it. It also accepted "ant" from "want".
3. **No warning for a game with pictures.** "Animations", "drag cards onto a board", "scan with the webcam" and "text me when it's done" pointed to nothing, although the tool can build none of them yet. Only the model could notice.

## Root cause

- All of our own examples were written in tidy sentences, by us. The tests used the same kind of text, so they passed.
- A quote was compared without spaces and signs. That forgives small slips, but it also forgets where a word begins, and nobody asked what stood *before* the quoted words.
- The list of words held what we had thought of for the examples.

## Fix

1. A sentence also ends before a small letter and at the end of a line, unless the line clearly goes on. After "I don't want", the next line belongs to it. **In doubt the words stay together,** because half a sentence can say the opposite.
2. A quote has to be whole words. The page always shows the whole sentence. If a quote leaves out a "not", "never", "no" or a word like them, the page says so. A charter line is then written again once, and such a quote never counts as an answer to a question.
3. More words, and none of them counts after "no" or "without". If the model says that a word means nothing, the page still names it.

**We first refused every such quote, and that was worse.** In our own example of the diary it threw away the main contradiction, because "not even" stood behind the quoted words. So now it is marked and not refused.

## Verification

- `tests/test_planner_questions.py` and `tests/test_planner_charter.py` hold the reviewer's examples and about 60 more. 21 of the new rules were broken on purpose, one at a time, and a test noticed each.
- In 20,000 texts put together at random, no word got lost.
- Not known: how often a real model leaves out a "not". The first real try counts it.

## Lesson

**Test with text that somebody else would type.** Tidy examples of our own can't show what untidy ones do.

## Open

A sentence can be turned around without any of the words on the list, as in "ads are the last thing I need". There only the whole sentence on the page helps.
