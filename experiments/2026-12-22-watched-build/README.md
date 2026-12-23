# The first build with a real agent, watched

**Status: planned on 22 December 2026. Nothing has run.** It waits for the graphics card and for the owner, who approves the texts.

So far, only scripted agents have run the [session loop](../../src/facilitator/core/session.py) and the
[start, stop and status commands](../../docs/shadow-build.md). This is a small throwaway project, to find what breaks with a real one.
**It is no score.** Four steps say nothing about how good the verifier is.

## The project

A till that adds up a basket, in [four steps](plan.json). It starts from [a folder with one text file](start). Every requirement has an example. We ran each on a right
answer of our own: it fails before its step and passes after it, or holds both times where the plan says "unchanged".

| Step | What it is for |
|---|---|
| 1. Products, prices and a sum | A new project without any tests |
| 2. A discount from 50.00 | Work on what is there, with older tests |
| 3. The discount starts at 60.00 instead | **It has to change an older test.** So the run should end with the question to the owner |
| 4. A receipt in a second file | A step on more than one file |

## What is watched

- Does each stop get a verdict, also a forced one? Does the record agree with it?
- Does the agent hear nothing of the verdicts?
- Which commands does it ask for, which are refused, and does it get by with the rest?
- Does the question about the older test come, with the right old and new rule, and only about tests that matter?
- `facilitator stop`, `stop --now` and going on after each. We press them once during step 2 and once during step 4.
- How long are the agent, the model that writes the checks, and the checks themselves? How long does the change from one model to the other take on the one card?
- **How many hours of the graphics card does one build step need for our checks?** Measured for each step, apart from the agent's own time. The owner wants it to plan the larger work that follows.

## What we expect

- At least one fault in our own tool that no scripted agent showed. That is what the run is for.
- The agent finishes at least three of the four steps.
- The question about the older test comes once, in step 3. If the agent changes only the code and leaves the test, the older test fails and nothing is asked. Then the
  verdict should be "not done".
- Each step takes 15 to 40 minutes, more than half of it for the checks.

**What could be wrong while everything looks fine:** the project is so small that right work and lucky work look alike. So we read all of the work ourselves afterwards and
compare it with the verdicts.

## Rules

- In the container without a network. The models that check the work run on this machine.
- **The agent, decided by the owner on 23 December 2026, for this build only:** Claude Opus 5.6 at medium effort, with an API key. Our own limit is $15 for the whole build, and it stops there. It never uses a login or anything else.
  If the money ends the build, that is no failure of the agent. The Claude in our container is older than this model and does not know its name, so we tell it the effort each time. A scripted model saw the right name and effort arrive.
- **One tiny request before the build, on 23 December 2026,** so that a fault in our setup is not taken for one of the agent. It went through the same container, proxy and settings, with the real key. The provider named `claude-opus-5-6` in its reply. It does not name the effort,
  but the request that it accepted said "medium". It reported 2 tokens read, 16,929 written to its cache and 4 written by the model. By its prices that is $0.0847, and our own count says the same. It counts as part of the $15.
- **The owner approves the texts and answers the questions.** We never answer for them.
- It gives way to other work on the machine.
