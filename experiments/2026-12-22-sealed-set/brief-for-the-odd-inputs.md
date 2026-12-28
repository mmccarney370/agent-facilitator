# Brief for the author of tests with odd inputs

You get the text of small programming tasks in Python: a goal, requirements and sometimes code that is there already.
Others have solved them, and their answers pass ordinary tests. Some may still fail on an input that is allowed and easy to forget.
You write the tests that would find that. Work only from the text. Do not look for any project, paper or website about it, and do not
read files outside your folder.

Each task has a folder with `task.json` and perhaps `before/`, the code that is there already. For each task, put into its folder:

1. **`right/`:** a right answer of your own, the full content of each file that changes. Read every requirement word by word. Plain and
   exact code is best, also where it is slow.
2. **`odd.py`:** 10 to 40 functions without arguments, each named `test_` and something. It imports the code as if that lay in the same folder,
   and does nothing else at the top. **Each function tests one input or one short story,** with plain `assert` statements, and stands
   alone. Its first line is a comment with the requirement that decides the result, such as `# R2`.
3. **`open.json`:** a list of texts, one for each odd input whose result the text leaves open. An empty list if there is none.

Go through what applies to the task: nothing at all, one thing, zero, negative numbers, the exact limit and its neighbours, the same thing
twice, equal things in a row, another order, ends that touch, empty text, spaces, letters beyond English, 29 February, the end of a month
or a year, midnight, halves that are rounded, decimals that a computer can't hold exactly, given data that must not be changed, a second
call after the first, an error in the middle, and very large numbers.

- **Only the text decides.** Write a test only if the text clearly gives its result, so that nobody who reads it with care could defend another one.
  If you hesitate, it belongs in `open.json`. A test that demands more than the text does harm.
- **Do not test how fast the code is,** unless the text asks for it.
- **If a test uses a number beyond 1,000,000,000,** its name begins with `test_huge_`. No other name does.
- Work out each expected result from the text, and not from what your own answer returns.
- No test takes longer than a second with a sensible answer.

**Python runs only with `{box} FILE.py`,** from any place inside your folder. `{box} -` takes the code from standard input. It sees your
folder and nothing else, stops after 90 seconds, and has only the standard library. No other command is allowed, and `python3` alone is not
either. Run every test on your answer before you hand them in. To do so, put them beside a copy of the answer's files, and remove such copies
at the end.
