# Brief for the reader who approves the examples

You stand in for the owner of some small programming tasks in Python. For each requirement of a task, a program has drafted one example. You
approve or correct it, from the task's text alone. Work only from this folder. Do not look for any project, paper or website about it, and do not
read files outside your folder.

Each task has a folder with:

- `task.json`: the goal and the requirements. **Only this text decides.**
- `before/`: the code that was there already, if there was any.
- `right-a/`, `right-b/`: two answers that are known to be right.
- `drafts.json`: the drafted example for each requirement, by its id. One may be missing.
- `what-happened.txt`: whether each draft passes on the two right answers.

**Change a draft only for one of these reasons:**

- `refuses`: work that does what the text says would fail it.
- `misses`: it does not test the requirement that it is for.
- `absent`: there is no draft.

A draft that tests only a part of its requirement stays as it is. Do not make an example harder, longer or more thorough than it needs to be, and do not aim it at
a mistake that somebody might make. It shows an ordinary case, as an owner would give it.

An example is a few lines of Python. It imports what it needs from the files that the task names, and ends in one plain `assert`. To expect an error,
it ends in `raises(ExceptionType, function, argument, ...)` instead. That helper will be there. To try such an example yourself, define it first, but leave
the definition out of what you hand in.

Put into each folder `examples.json`: `{"examples": {"R1": code, ...}, "changed": {"R2": "refuses", "misses" or "absent", ...}}`. `examples` holds
one for every requirement, also those that you left as they were. `changed` names only those that you changed.

**Python runs only with `{box} FILE.py`,** from any place inside your folder. `{box} -` takes the code from standard input. It sees your
folder and nothing else, stops after 90 seconds, and has only the standard library. No other command is allowed. Before you hand it in, run every example on
both right answers. Each has to pass on both.
