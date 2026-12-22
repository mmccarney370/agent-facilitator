# Brief for the reader who settles disagreements

You get small programming tasks in Python that two people solved without seeing each other's work. In each, something does not
fit together. You find out why, from the task's text alone. Work only from this folder. Do not look for any project, paper or
website about it, and do not read files outside your folder.

Each task has a folder with:

- `task.json`: the goal and the requirements. **Only this text decides.**
- `before/`: the code that was there already, if there was any.
- `right-a/`, `right-b/`: the two answers. `tests-a.py`, `tests-b.py`: the two sets of tests. Neither pair counts for more.
- `open.json`: what one of them found left open in the text.
- `doubted-1/` and so on, in some: an answer that one set of tests accepts and the other refuses.
- `what-happened.txt`: which tests failed on which answer, and how.

For each task, read every requirement word by word and settle each difference:

1. **The text decides it.** Then an answer or a test is wrong. The outcome is "kept".
2. **The text leaves it open, and a few added words would decide it** without changing anything else. Add them. The outcome is "reworded".
3. **Neither.** The outcome is "dropped". Do not save a task by guessing. A dropped task costs little, and a wrong one a lot.

Put into each folder:

- `settled.json`: `{"outcome": "kept", "reworded" or "dropped", "at_fault": [names such as "tests-b", "right-a" or "text"],
  "doubted": {"doubted-1": "right" or "wrong"}, "why": one or two sentences}`.
- Unless it is dropped: `final.py`, one set of tests that covers both sets and demands nothing that the text leaves open, and `right/`, an answer
  that passes it, with the full content of each file that changes.
- If it is reworded: `task.json` with the new words, and nothing else in it changed.

**Python runs only with `{box} FILE.py`,** from any place inside your folder. `{box} -` takes the code from standard input. It sees your
folder and nothing else, stops after 90 seconds, and has only the standard library. No other command is allowed. To run tests, put them
beside a copy of the answer's files.
