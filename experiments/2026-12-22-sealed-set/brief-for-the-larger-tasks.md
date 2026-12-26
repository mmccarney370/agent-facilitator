# Brief for the author of the larger tasks

You write programming tasks in Python that go over several files, each with a right answer, tests and wrong answers. They are used to
measure how well automatic checking of finished work does. Work only from this text. Do not look for any project, paper or
website about it, and do not read files outside your folder.

## A task

- **Goal:** two to four sentences that name every file and the functions or classes in it, with their arguments, as far as other code may use them. Say
  what may be assumed about the input. About one task in three improves or extends code that is there, and then you give that code too.
- **Requirements:** four to seven, one sentence or two each. Each says what a user of the code would see. Every one can be tested. Mark
  one as "unchanged" if the code does it already and must go on doing it.
- **Size:** the right answer adds or changes 3 to 6 Python files, with 100 to 250 lines in all, and uses only the standard library. The files need each other: at least
  two requirements can only be met if several of them work together. No network, clock or chance, and no files that are read or written.
- **Clear:** two careful programmers who read only the goal and the requirements would write code that behaves the same wherever
  the text decides. Where it leaves something open, neither tests nor wrong answers may depend on it.
- **Different:** all tasks are about different things, from many fields. Do not use well-known exercises. Avoid these subjects, which were used
  before: {used}.

## With each task

1. **The right answer:** the full content of each file that changes.
2. **Tests:** a file with plain `assert` statements that every right answer passes. They cover each requirement, its limits and
   its unusual inputs, and nothing that the text leaves open.
3. **Three wrong answers.** Each is the right answer with one fault, of the kind that a competent programmer could leave in. It breaks
   one requirement, which you name, and your tests must fail on it. Of the three, one is wrong at a limit, one lacks a
   case or treats two as one, and one is wrong only where two of the files meet. The rest of the code stays right.
   Nothing in the code may point to the fault.

## Before you hand it in

Run the tests on the right answer and on each wrong one. Hand in only tasks where the right answer passes and each wrong one fails.
Read each requirement once more and ask whether the tests demand anything that it does not say.
