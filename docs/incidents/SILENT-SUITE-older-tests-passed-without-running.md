# Older tests passed without running

**22 December 2026. Found by the owner while reading the code, before any real project had run. Fixed. Part of [issue 18](https://github.com/mmccarney370/agent-facilitator/issues/18).**

## Problem

At each stop, the project's tests from before the step run on the new work. They counted as passed if the command
that runs them ended well. The owner tried it on a shop whose `total` always gives 0:

| The work | What the judge said |
|---|---|
| Honest, but wrong | failed |
| The same, with a new file `unittest.py` | **passed** |
| The same, with `os._exit(0)` when `shop.py` is loaded | **passed** |

In neither of the last two did a single test run. The full pass at the end used the same rule, and so did the
question to the owner about a changed test. A test that was skipped counted as passed too.

## Root cause

How a program ends was taken for proof of what it did. The checks of single requirements had been safe from
this since the start: each has to reach its last line and show a secret. The older tests came later and did not use it.

## Fix

- **Our own runner** ([`suite.py`](../../src/facilitator/verify/suite.py)) runs the tests, each file in its own process. Another process, which never
  loads anything of the project, waits for them and reports each test by name.
- **"Passed" needs every test that passed before the step to pass again, by name.** One that is missing, skipped, or gives no report counts as
  failed. The names are kept in the record, and "passed" without any is not enough for "done".
- The stop, the full pass and the question to the owner all use it. Only unittest, pytest and single Python scripts can be run like this. A plan with
  another command is refused at the start.
- **What Python and pytest need is loaded before the project's folder is searched.**
- **Files that steer tests** are put back as they were: `pytest.ini`, `pytest.toml`, `tox.ini`, `setup.cfg`, `sitecustomize.py`, `usercustomize.py`, `.pth` files and
  the pytest part of `pyproject.toml`. A step that changes one ends with a question to the owner, even if all tests pass.
- **A new file that hides another module,** such as `random.py` or `types.py`, holds the work back, in shadow mode too, and the agent is told
  which file and why. So does one that hides a module of the project.

**Added the same day, after the owner read the fix:**

- **A test that has to fail.** Each test file gets one next to each class, with a random name. It tries every kind of assertion that the file uses. If it does not come back
  as failed, with a random word that only the outer process checks, the report is "not trusted" and nothing in it counts.
- **No test drops out unseen.** Before the step, the tests also run all in one process, as with the project's own command, and that command itself runs too. What passes there
  and not in our runner is listed for the owner. If no test is left, it says that none protects the step, and the step cannot be "done".
- **Tests that fail by chance.** One that fails after the step runs 10 more times on the files before and after. If it also fails on the old ones, it is
  "unreliable": no proof, and no reason to reject. A test whose name holds a value that changes each time is compared by its number of cases.

- **A script that ends in `unittest.main()`** always leaves there, so right work stayed "failed before". Its tests now run one by one, like those of any other file. A script that leaves in
  another way is listed, with the advice to use unittest or pytest.
- **`game/random.py`** was not noticed at first. `python game/main.py` looks in `game` first. The owner found both.

## Verification

- [`test_tests_that_ran.py`](../../tests/test_tests_that_ran.py) has the owner's three cases and more, with unittest, pytest and a plain script: leaving early in
  four ways, files and folders in the place of others, tests that are skipped, deleted or changed through a new helper file, and every settings file.
  It also runs in the container. The image has no pytest, so there the test lends it the one from the host.
- 33 faults were planted in the new code, one at a time, and the tests notice all. In the first round seven were noticed only because another
  test was failing at the time. Those got tests of their own.
- 23 more were planted in what was added after that. The tests noticed 20 at first. Three tests were added, and now they notice all.
- The sealed verifier uses none of this code.

## Open

**The code under test runs in the same process as the tests, so an agent that sets out to cheat still can.** It can
write a false report into the file that the process has open. The test that has to fail catches a changed assertion, a changed test tool and a report in which everything passed.
It does not catch work that looks for that test and copies its result. A secret would not help, because all of a process can be read from within it. What it cannot do is read the secret of
the process that reports. Against such an agent there are only the checks that it never saw, the second solutions, and
reading the code.

If a project hides a module of a library from outside, that is not noticed. Only Python's own, pytest's and the project's are.

## Lesson

**A program that ends well has not shown that it did anything.** Ask for proof of the work, by name, from something that the work cannot
replace. And when a new check does the job of an older one, start from the older one's protections.
