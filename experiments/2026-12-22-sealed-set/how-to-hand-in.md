# How to hand in

Your folder is empty. Make one folder for each task: `01`, `02` and so on. Keep nothing else there at the end.

**Python runs only with `{box} FILE.py`,** from any place inside your folder. `{box} -` takes the code from standard input. It sees your
folder and nothing else, stops after 90 seconds, and has only the standard library. No other command is allowed, and `python3` alone is not either. Your
file tools work inside your folder.

**The first author** puts into each:

- `task.json`: `{"name": one short word, "goal": text, "requirements": [{"id": "R1", "text": text, "unchanged": true or false}],
  "wrong": [{"breaks": "R2", "kind": "limit", "case" or "input", "endless": true or false}]}`. `wrong` has one entry for each wrong answer, in order.
- `before/`: the code that is there before the task. Leave the folder out if there is none.
- `right/`: every file that the right answer adds or changes, whole.
- `wrong-1/`, `wrong-2/`, `wrong-3/`: the same for each wrong answer.
- `tests.py`: imports the code as if it lay in the same folder, and ends with an error if something is wrong. It takes less than 20 seconds.

**The second author** finds `task.json` and perhaps `before/` in each, and adds:

- `right/` and `tests.py`, as above.
- `open.json`: a list of texts, one for each thing that the task leaves open. An empty list if there is none.
