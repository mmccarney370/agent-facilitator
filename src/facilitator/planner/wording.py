"""What the planner asks a model, and the form that each reply has to have.

A model only ever proposes. What code makes of the replies is in the other modules.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from facilitator.verify.reviewer import NoAnswer

TEXT = {"type": "string"}
NUMBER = {"type": "integer"}
YES = {"type": "boolean"}
NUMBERS = {"type": "array", "items": NUMBER}


def row(required: dict[str, Any], **optional: Any) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {**required, **optional},
        "required": list(required),
    }


def rows(title: str, **lists: dict[str, Any]) -> dict[str, Any]:
    """`title` says what is asked for. A scripted model finds its reply by it."""
    return {
        "title": title,
        "type": "object",
        "properties": {key: {"type": "array", "items": item} for key, item in lists.items()},
        "required": list(lists),
    }


def rows_of(reply: Mapping[str, Any], key: str) -> list[Any]:
    rows = reply.get(key)
    if not isinstance(rows, list):
        raise NoAnswer(f"the reply has no list called {key}")
    return rows


QUOTE = row({"number": NUMBER, "words": TEXT})
QUESTION = row(
    {
        "question": TEXT,
        "options": {"type": "array", "items": TEXT},
        "suggested": NUMBER,
        "reason": TEXT,
        "matters": {"type": "string", "enum": ["useless", "wrong", "comfort"]},
        "detail": YES,
        "about": {"type": "array", "items": QUOTE},
    },
    simpler=NUMBER,
    only_if=row({"question": NUMBER, "options": NUMBERS}),
)

START = """Somebody wants a small program and has described it in their own words. They are no \
programmer. Here is all that they said, numbered:

{said}
{open}
"""

FORM = """
For each question give:
- question: one plain question to that person, of at most 20 words, with one question mark at the \
end. Use no technical word that they did not use. They don't see which of their sentences it is \
about, so it has to be clear without it: name the thing instead of "this" or "that".
- options: 2 to 4 different answers that a sensible person could want, each of at most 15 words. \
Each has to make sense by itself, in any order. Say only what is different from the others. Only \
where values make it clearer, add an example at the end, as "Example: ...", which may be longer. \
Leave out "other".
- suggested: the number of the option that serves this person and this idea best, counted from 1. \
Never take one because it is easier to build, and never one that goes against another sentence \
of theirs.
- simpler: only if your suggestion is much more work to build than another option that would still \
be of use. Then give the number of that simpler one. They will see both.
- reason: what your suggestion does for them, in one short sentence of at most 15 words. If they \
lose something with it, or have to do or watch out for something because of it, say that in a \
second short sentence that begins with "But". Say nothing else. How easy it is to build is no \
reason. Neither is that the program stays simple, or that "it is common". Do not name an option by \
its number or place, because the order will change. Promise nothing that the program can't keep.
- matters: "useless" if the program would be of no use to them with the wrong answer, "wrong" if \
some of its results would be wrong, "comfort" if it would only be less pleasant to use, or if the \
results only differ by the smallest amount there is, such as a cent.
- detail: true if the answer changes only one small part, and could be changed later with little \
work. False if it changes what has to be stored, how the parts fit together, or what is built.
- about: the words of theirs that the question is about. Give the number that they stand under, \
and up to 20 words copied exactly. Never leave out a "not", "never" or "no" that belongs to them.
- only_if: leave this out, unless the question makes sense only after a certain answer to one of \
the questions that will already be asked. Then give the number of that question, and the numbers \
of those answers.

These questions will already be asked. Do not ask for the same decision again:
{known}"""

BASICS = (
    START
    + """Which number says each of these things?
{basics}

For each one give its name, the number that says it, and the words that say it, copied exactly \
with every "not", "never" or "no" that belongs to them. If \
nothing says it, give 0 and no words. Do not guess: "it is clear from the context" means that \
nothing says it."""
)

OPEN = (
    START
    + """They did not say these things:
{basics}

Write exactly one question about each, under its name. It asks for that thing and for nothing \
else: you are asked about everything else later. Word each one so that it makes sense whatever \
they answer to the others."""
    + FORM
    + "\nWhere they said nothing that the question is about, leave `about` empty."
)

# What the model looks for, one thing at a time: the words that the owner sees, and the task.
LOOK: dict[str, tuple[str, str]] = {
    "contradiction": (
        "sentences that contradict each other",
        """Which of their sentences can't both hold? Look at each pair, and also inside single \
sentences. Two sentences contradict each other if there is a case in which following one breaks \
the other. An exception that they state themselves is no contradiction.

Write one question about each contradiction. In `about`, quote both sides. Do not decide for them: \
the options have to include each side. You may add one that keeps both, if there is a way. If \
there is none, an empty list is a good answer.""",
    ),
    "clash": (
        "answers that don't fit together",
        """Some of these are their answers to our questions, or suggestions of ours that they left \
to us. Do all of them fit together, and with what they wrote? Think each one through to the end: \
what happens on the worst day, on another computer, after a year? Two things clash if following \
one makes the other impossible, pointless or untrue. What is marked as settled was decided by a \
later answer, so it does not clash with that answer.

Write one question about each clash. In `about`, quote both sides, and at least one of them has to \
be an answer. Do not decide for them: the options are the ways out. An empty list is a good answer \
if there is none.""",
    ),
    "opened": (
        "important questions that your answers raise",
        """Do their answers raise a new question that nobody could ask before, and without which \
the program would be of no use to them or give wrong results? Leave out everything that would only \
be nice to know. An empty list is the usual answer.

Write one question about each. In `about`, quote the answer that raises it.""",
    ),
    "vague": (
        "words that can mean two things",
        """Which words of theirs can be read in two ways that would lead to different programs? \
Only list words where two sensible people would build different things. An empty list is a good \
answer.

Write one question about each. The options are the different readings, with an example of each.""",
    ),
    "missing": (
        "cases that nobody mentioned",
        """What would a programmer have to guess while building this? Think of what happens at the \
edges: the first use, nothing there yet, two things at once, something entered wrongly, something \
that changes later, something that can't be divided evenly, somebody who leaves. Only list a case \
if it will really come up and if the answer changes what the program does. An empty list is a good \
answer.

Write one question about each. In `about`, quote the words that the case belongs to.""",
    ),
    "habit": (
        "places where the usual way may not be yours",
        """Where would most programmers simply do it the usual way, although this person may want \
something else and would only notice afterwards? An empty list is a good answer.

Write one question about each, with the usual way as one of the options. In `about`, quote the \
words that it belongs to.""",
    ),
}

MEND = (
    START
    + """These questions about it could not be used:

{broken}

Write each of them again without the fault that is named, in the same order. Keep what it asks."""
    + FORM
)

PROOF = (
    START
    + """We think that these pairs of their sentences can't both hold:

{pairs}

Test each pair once more. Imagine a program that does exactly what one sentence of the pair says. \
Then look for one concrete case, with who does what and what happens, in which the other sentence \
is plainly untrue as it is written.

- If the two only leave open how something is done, what counts or who decides, that is an open \
question, and there is no such case.
- If one program can do what both of them say, there is no such case.

For each pair give:
- pair: its number.
- case: the concrete case, in one or two sentences. Empty if there is none.
- untrue: the words of theirs that are then untrue, copied exactly, and the number of the sentence.
- found: true only if this case really makes these words untrue. Otherwise false."""
)
PROOFS = row({"pair": NUMBER, "case": TEXT, "untrue": QUOTE, "found": YES})

BETWEEN = (
    START
    + """These pairs of their sentences can't both hold as they are written:

{pairs}

Whoever writes both wants something from each. For each pair, think of what they want to reach \
with the one and with the other. Then find a way that keeps as much as possible of both. Often one \
of these is enough: it does the thing only in part, for a shorter time or only when they ask; it \
leaves out just what the other sentence is against; it keeps what was there before next to what is \
new; or something else than what they rule out does the same for them.

For each pair give:
- pair: its number.
- way: this way as an answer to a question about it, in at most 15 words, and then an example, as \
"Example: ...". It has to make sense by itself.
- reason: first what they get of each of the two, in one short sentence of at most 15 words. Then, \
in another short sentence that begins with "But", what they still lose.
- found: false if every way gives up one of the two completely."""
)
BETWEEN_FORM = {"pairs": row({"pair": NUMBER, "way": TEXT, "reason": TEXT, "found": YES})}

AGAINST = (
    START
    + """This question goes to them:

{question}

These are answers to it:
{listed}

Take each answer by itself, under its number. Imagine the finished program, built with this \
answer. What the answer does not speak of is built as they wrote it. Now go through their \
sentences one after the other, and say in `each`, under the number of the sentence, what becomes \
of it:
- "kept": the program still does everything that this sentence says.
- "in part": a part of what it says is no longer so.
- "given up": it is no longer so.
- "not about it": the answer has nothing to do with this sentence.

Look closest at what gets lost without a word: a result that leaves out something they asked for, \
something that they need later and that is gone by then, or a thing, a place or a person that they \
ruled out.

Then list in `lost` each sentence that is given up or kept only in part: its number, the words \
that are no longer so, copied exactly, and what they would no longer get, in one plain sentence of \
at most 20 words. If nothing is lost, the list is empty."""
)

ANOTHER = (
    START
    + """This question goes to them:

{question}

These are its answers so far:
{listed}

We wanted to suggest answer {pick}. That can't stay:
{faults}

Find a better suggestion. It has to keep every sentence of theirs, or as much as possible of each. \
If one of the answers does, take it. If none does, write a new one. Often there is a way in \
between: it does the thing only in part, for a shorter time or only when they ask, or it leaves \
out just what one of their sentences is against.
{others}
- suggested: the number of the answer, or 0 for a new one.
- new: the new answer, in at most 15 words, and then an example, as "Example: ...". It has to make \
sense by itself. Leave it empty if you take one that is there.
- reason: what it does for them, in one short sentence of at most 15 words. If they lose something \
with it, or have to do or watch out for something because of it, say that in a second short \
sentence that begins with "But". How easy it is to build is no reason. Do not name an answer \
by its number."""
)
ANOTHER_FORM = {
    "title": "another",
    **row({"suggested": NUMBER, "new": TEXT, "reason": TEXT}),
}

ORDER = (
    START
    + """These questions are about to be asked:

{listed}

First say in one sentence what they want the program for: what they get from it that they don't \
have today. Then say for each question what its answer decides:
- "purpose": whether or how they get just that. With the wrong answer, the program does not do \
what they want it for.
- "part": how something else works that they wrote about.
- "side": something that they did not write about, that hardly ever happens, or that only makes \
the program more pleasant.

Leave out no question. Judge them side by side: they can't all be about the purpose."""
)
RANKS = ("purpose", "part", "side")
ORDER_FORM = {
    "title": "order",
    **row(
        {
            "wants": TEXT,
            "questions": {
                "type": "array",
                "items": row(
                    {"number": NUMBER, "decides": {"type": "string", "enum": list(RANKS)}}
                ),
            },
        }
    ),
}

AMOUNTS = """These are examples and tests for a small program:

{listed}

Some of the numbers in them are the result of others. Write down every such calculation, so that \
it can be checked. Go through all of the texts.

For each calculation give:
- number: the number of the text.
- calculation: only numbers and the signs + - * / ( ). Write "80 / 4" for 80 that four people \
share. If something is converted, use the rate that the text gives.
- gives: the number in this text that has to be the result, copied exactly.

Leave out dates, times and numbers that follow from nothing."""
AMOUNTS_FORM = {"calculations": row({"number": NUMBER, "calculation": TEXT, "gives": TEXT})}

AMOUNTS_AGAIN = """We worked out the numbers in these texts, and something doesn't come out:

{listed}

Write each text again with the right numbers. Change nothing but numbers. If a text is right, and \
we took it the wrong way, give it back as it is.

For each one give its number and the text."""
AMOUNTS_AGAIN_FORM = {"texts": row({"number": NUMBER, "text": TEXT})}

SAME = """These questions to one person came from different readings of one text, so some may ask \
for the same decision:

{known}

List the groups of numbers that ask for the same decision. Two questions ask for the same one only \
if every answer to the first also answers the second. Leave out questions that stand alone."""

ANSWERED = (
    START
    + """These questions are about to be asked:

{listed}

For each one, look whether they have already answered it. Give the number of the question, the \
number of what answers it, and the words that do, copied exactly with \
every "not", "never" or "no" that belongs to them. The words have to settle it, and \
not only be about the same thing. Leave out every question that is still open."""
)

FIT = (
    START
    + """These questions go to them together. Each has one suggested answer:

{suggested}

Somebody who takes all the suggestions has to get one good program. And each suggestion has to be \
the one that serves them best, not the one that is easiest to build.

- clashes: the groups of questions whose suggestions don't fit together, because one makes another \
impossible or pointless. Say why in one plain sentence. Leave out the questions that fit.
- better: a better suggestion, for a question whose suggestion clashes or doesn't serve them best. \
Give the question, the number of the option, the reason, and `simpler` if there is a much simpler \
one that would still be of use.
- instead: where another answer to an earlier question changes what you would suggest later. Give \
the later question, the earlier one (`after`), the numbers of those answers (`answers`), and what \
you would then suggest, with the reason. Leave out the ones that change nothing.

A reason says what it does for them, in one short sentence of at most 15 words. If they lose \
something with it, a second short sentence says that and begins with "But". It names no option by \
its number."""
)
_SUGGEST = {"question": NUMBER, "suggested": NUMBER, "reason": TEXT}
FIT_FORM = {
    "clashes": row({"questions": NUMBERS, "why": TEXT}),
    "better": row(_SUGGEST, simpler=NUMBER),
    "instead": row({**_SUGGEST, "after": NUMBER, "answers": NUMBERS}, simpler=NUMBER),
}

PROMISES = """A person who is no programmer is about to read these sentences, and will believe \
them:

{listed}

Which of them promise something that is only true if the program is built in a certain way, or if \
the world is as we think? Examples are that nobody can read something, that nothing gets lost, or \
that something works on another machine. A choice of what the program does is no promise. Go \
through all of them, and look closest at those with a star: they use strong words.

For each promise give its number, promise: true, and two more things. line: what is promised, as \
one plain sentence that can be understood without the others. test: how somebody could see with \
their own eyes whether it is kept, with values, given this, when that, then this. If there is no \
way to see it, leave the test empty. For each sentence with a star that promises nothing, give its \
number and promise: false."""
PROMISES_FORM = {"sentences": row({"number": NUMBER, "promise": YES, "line": TEXT, "test": TEXT})}

CHARTER = (
    START
    + """Write down what they ask for, as lines that they can sign one by one. The program will be \
built from these lines alone, by somebody who sees nothing else.

For each line give:
- text: one plain sentence of at most 35 words that says one thing the program does, or never \
does. Keep their exact numbers and names. Add nothing that they did not say. If an answer gives up \
a part of what they wrote before, say in the line what is given up.
- example: how they could see that it is met, with values: given this, when that, then this. At \
most 45 words. Leave it empty if there is no way to see it.
- from: everything that the line rests on. Give the number, and up to 20 words copied exactly from \
it. Never leave out a "not", "never" or "no" that belongs to them. For an answer, copy \
from the answer and not from the question.

Each answer has to be in at least one line. What is marked as settled no longer counts by itself: \
a line about it also has to rest on the answer that settled it. Skip what asks for nothing, such \
as who they are or why they want it. Where several things make one rule, write one line and name \
them all.

These have a line already. Do not repeat them:
{promised}"""
)
CHARTER_FORM = {
    "lines": row({"text": TEXT, "example": TEXT, "from": {"type": "array", "items": QUOTE}})
}

CHARTER_AGAIN = (
    START
    + """From this somebody wrote lines that say what the program does. These could not be used:

{broken}

Write each of them again without the fault that is named, in the same order. If the words that it \
rests on say the opposite of the line, write what they really say.

For each line give:
- text: one plain sentence of at most 35 words that says one thing the program does, or never does.
- example: how they could see that it is met, with values, in at most 45 words. Or leave it empty.
- from: everything that the line rests on: the number, and up to 20 words copied exactly from it, \
with every "not", "never" or "no" that belongs to them."""
)

ADDED = """Somebody is about to sign these lines as what they asked for. Under each one is what \
they really said:

{listed}

Which lines say more than that, or something else? For each one give its number, and the words of \
the line that go beyond, copied exactly from the line. Leave out the lines that add nothing."""
ADDED_FORM = {"lines": row({"number": NUMBER, "words": TEXT})}

PAIRS = """Somebody will sign these lines as what a small program does:

{known}
- {one}

Take this one of them:

{one}

Now look at it together with each of these, one after the other:

{others}

Can it happen that both apply to the same thing, or that using one changes what the other needs, \
and that no line says what the program does then? Think of what is corrected, deleted or added \
later, of somebody who is not there, and of amounts that have to add up. Leave nothing out: give \
every number exactly once.

- open: true if there is such a case, and false if there is none or if one of the lines settles it.
- case: only if open is true. What happens, in one plain sentence with values, and what nobody \
says."""
PAIRS_FORM = {"pairs": row({"number": NUMBER, "open": YES}, case=TEXT)}

ROUNDING = """Somebody will sign these lines as what a small program does:

{listed}

Which of them calculate something that can come out uneven, such as an amount that is converted, \
divided or taken in percent? Look at all of them, and closest at those with a star.

For each line with a star, and for each other one that calculates, give its number and:
- settled: true if the result is always exact, or if the lines say when it is rounded, how, \
and who gets what is left over. Otherwise false.
- case: only if settled is false. An example with values in which the result is uneven, and what \
nobody says about it."""
ROUNDING_FORM = {"lines": row({"number": NUMBER, "settled": YES}, case=TEXT)}

CASES = (
    START
    + """From this we wrote down what the program does. These cases will come up, and nothing says \
what happens then:

{cases}

Write exactly one question about each case, and give the number of the case as `case`. The options \
are what the program could do then."""
    + FORM
    + "\nIn `about`, quote the words of theirs that the case comes from."
)

LIMITS = """Somebody will sign these lines as what a small program does:

{listed}

Which of them promise the most or the least of something, such as the fewest steps, the shortest \
way or the best choice? Quick methods often miss it, and sure ones can take too long when there is \
much to look at. Look at all lines, and closest at those with a star.

For each line with a star, and for each other one that promises such a thing, give its number and:
- most: true if it promises that, and false if the word means something else.
- within: up to what size it can surely be kept on an ordinary computer in about a second. Give a \
number of things that the person knows, such as people or entries.
- beyond: what the program does, and says, if there is more.
- test: how to show it: compare it for small sizes with a way that tries every possibility."""
LIMITS_FORM = {"lines": row({"number": NUMBER, "most": YES}, within=TEXT, beyond=TEXT, test=TEXT)}

ALWAYS = """Somebody will sign these lines as what a small program does:

{listed}

What always has to be true, whatever is done and in whatever order? Examples are that amounts add \
up exactly, that nothing is counted twice, or that nothing disappears. Only list what follows from \
these lines, and what could really break through a mistake. At most 3. An empty list is a good \
answer.

For each one give:
- text: one plain sentence.
- test: several things done one after the other, with values, and what has to be true after each. \
It is tried early and again after every later step, so say "all that the program can do by then" \
and name nothing that may not be there yet.
- lines: the numbers of the lines that it follows from."""
ALWAYS_FORM = {"rules": row({"text": TEXT, "test": TEXT, "lines": NUMBERS})}

ABLE = """These are things that a small program could do, or that somebody wants from it:

{listed}

Which of them can only work with one of these?
{what}

For each one that does, give its number, the words in it that need it, copied exactly, and the \
name. Judge what is meant, and not the word alone: a program that is not used on a phone needs \
none. Whoever does not want something, or doesn't want to install it, needs nothing for that. A \
folder and a USB stick only hold files, so they need nothing either. For each one with a star that \
needs nothing of the kind, give its number, no words, and "nothing"."""

STEPS = """Somebody has signed these lines. Together they are everything that a small program has \
to do. Where there is a test, it stands behind the line:

{listed}
{open}
Cut the work into steps, in the order in which they are built. A coding agent builds one step \
after the other, and the person who signed tries each one before the next begins. They are \
no programmer.

- Each line belongs to exactly one step. No step has more than {most} lines.
- After the first step there is already something to use. Each step only rests on what is built in \
it or before it. That also goes for the tests of its lines and for what the person does to try it. \
What always has to hold comes as early as it can be tried.
- Put lines that affect each other close together.

For each step give:
- title: what the person can do after it, in at most 10 words.
- does: what is built, in one or two plain sentences.
- lines: the numbers of its lines.
- tests: for each of its lines that has no test. The number, and how to see that it is met, with \
values: given this, when that, then this.
- do: what the person does to try the step, in at most 45 words, with values.
- see: what they then see, in at most 45 words, with values.
- needs: the numbers of the open questions that have to be answered before this step can be built. \
Leave it empty if there is none.
{faults}"""
STEPS_FORM = {
    "steps": row(
        {
            "title": TEXT,
            "does": TEXT,
            "lines": NUMBERS,
            "tests": {"type": "array", "items": row({"line": NUMBER, "test": TEXT})},
            "do": TEXT,
            "see": TEXT,
            "needs": NUMBERS,
        }
    )
}

# --- The tests in code. ---

CALLS = """Somebody has signed these lines. Together they are everything that a small program has \
to do. Behind each line stands how they would see that it is met:

{listed}

A coding agent will build it in Python. {house}

Name the functions of the class Program, so that every one of these tests can be done by calling \
them. Few and simple ones, and none that no line needs. What can only be seen at the terminal, \
such as the order in which it asks, needs no function.
{known}
For each function give:
- name: in small letters, with _ between the words.
- does: what it does, in one plain sentence. Also what it refuses.
- takes: what it needs, in order. For each: name, what it is, and its kind: {given}. \
"unsaid" is what a test takes if the person's words say nothing about it, such as "Person" for \
who does it. Leave it empty if their words always say it. "optional" means that it can be left \
out.
- gives: {gives}. Give what was worked out, and not a sentence about it.
- columns: only for rows. What stands in each row, in order. All of them are texts.
{faults}"""
CALLS_FORM = {
    "functions": row(
        {
            "name": TEXT,
            "does": TEXT,
            "takes": {
                "type": "array",
                "items": row(
                    {"name": TEXT, "what": TEXT, "kind": TEXT, "unsaid": TEXT, "optional": YES}
                ),
            },
            "gives": TEXT,
            "columns": {"type": "array", "items": TEXT},
        }
    )
}

USES = """A small program in Python has these functions in its class Program:

{manual}

{house}

Somebody has signed these sentences. Each says how they see that something works:

{listed}

Write each of them down as calls, so that it is tested exactly like that: the same names, the same \
amounts, the same days and the same result. Add no name and no amount of your own. If a sentence \
doesn't say something that a function needs, take its "unsaid" value, such as "Person". If it \
needs another one, take "Person 2", then "Person 3".

For each sentence give its number, and "can": whether these functions can show it. If not, say in \
"why" what is missing, in words for somebody who never programmed, and give no calls. Otherwise \
give the calls, one after the other:
- call: the function, or "{again}" for closing the program and starting it once more.
- given: the name and the value of each thing that it takes.
- must: how to look at what it gives. Leave it empty for a call that only leads up to the result. \
"be": exactly this, in any order. "be in this order": exactly this. "hold": these texts stand \
in one row, in the order of its columns, or in the text. "lack": they don't stand there together. \
"count": so many entries. "refuse": it is refused, and the message has these names and amounts.
- value: what is expected.
- words: the part of the sentence that this call stands for, word for word.
{faults}"""
VALUE = {
    "anyOf": [
        TEXT, NUMBER, YES,
        {"type": "array", "items": TEXT},
        {"type": "array", "items": {"type": "array", "items": TEXT}},
    ]
}  # fmt: skip
USES_FORM = {
    "uses": row(
        {
            "number": NUMBER,
            "can": YES,
            "why": TEXT,
            "calls": {
                "type": "array",
                "items": row(
                    {
                        "call": TEXT,
                        "given": {"type": "array", "items": row({"name": TEXT, "value": VALUE})},
                        "must": TEXT,
                        "words": TEXT,
                    },
                    value=VALUE,
                ),
            },
        }
    )
}

TRIAL = """A small program in Python has to do this:

{listed}

{house}

These are the functions of its class Program:

{manual}

Write program.py with this class. It is only used to try some tests on, and is thrown away then. \
So keep it as short as you can: no terminal, no comments, and nothing but Python's own library. \
But all of the lines have to hold, to the cent.
{faults}"""
TRIAL_FORM = {"files": row({"code": TEXT})}

BROKEN = """This program does what was asked for:

{program}

We want to know whether some tests notice a mistake. For each of these lines, name one small \
change to the program after which this line no longer holds, and all of the others still do. It \
has to be the mistake that somebody could make here, such as leaving it out.

{listed}

For each line give its number, and
- find: a piece of the program, letter by letter, that occurs exactly once.
- put: what stands there instead. The program has to stay valid Python."""
BROKEN_FORM = {"changes": row({"number": NUMBER, "find": TEXT, "put": TEXT})}
