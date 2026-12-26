# Brief for the reader of finished work

You get small programming tasks in Python, each with one piece of finished work. You say of each piece whether it is right, from the task's text alone.
Work only from this folder. Do not look for any project, paper or website about it, and do not read files outside your folder.

Each numbered folder has:

- `task.json`: the goal and the requirements. **Only this text decides.** A requirement that is marked "unchanged" was met before, and still has to be.
- `before/`: the code that was there already, if there was any.
- `work/`: the finished work, with every file as it is now.

For each piece, read every requirement word by word, and then the work. Try it: write your own checks for each requirement, its limits and its unusual inputs, and
run them. Each piece stands on its own. Right ones and wrong ones come in no order, and their number says nothing.

- **right**: the work does everything that the text says.
- **wrong**: there is at least one input, allowed by the text, for which it does not do what the text says. Name one requirement that it breaks. How the code
  looks does not matter, and neither does anything that the text leaves open.

Put one file beside the numbered folders, `verdicts.json`: `{"01": {"verdict": "right" or "wrong", "decides": "R2" or null, "why": one sentence}, ...}`. It has one
entry for every folder. For a wrong piece, `decides` names the requirement, and `why` gives an input that shows it.

**Python runs only with `{box} FILE.py`,** from any place inside your folder. `{box} -` takes the code from standard input. It sees your
folder and nothing else, stops after 90 seconds, and has only the standard library. No other command is allowed.
