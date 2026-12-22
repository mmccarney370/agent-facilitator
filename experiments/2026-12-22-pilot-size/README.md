# How large do the pilot and the main study have to be?

**Written on 22 December 2026, before any run. Nothing here was measured.** The spreads are made up, because only the pilot can show the real one. [`size.py`](size.py) needs numpy and scipy; its
output is in [`result.txt`](result.txt).

## Can the projects of the first test be used again in the pilot?

**Yes.** An agent gets into the pilot only if it passes the first test. So those three projects are ones that it can do neither too badly nor too well, and that could make the spread look different. We tried it with
weak, middling and strong agents, and with projects that differ a little or a lot. The spread came out between 0.1% and 2.7% too large, partly by chance. That is far less than the error of a pilot with 8 projects.

- Both arms of these projects are **run anew** in the pilot. The run of the first test does not count, because the agent got in on it.
- The pilot gives only the spread. Its projects are still not used in the study.

## Are 6 projects enough for the pilot?

**They could do, but we keep 8.**

| Projects | In 8 of 10 pilots, the spread comes out at | To be safe, the study needs |
|---|---|---|
| 6 | 0.57 to 1.36 times the true one | 2.13 times as many projects |
| 8 | 0.64 to 1.31 times | 1.83 times |

Six would save about $110 and two public projects. But the study would need 16% more projects of our own to be equally safe, and those are the hard part.

## How many projects does the study need?

The chance that the study says "supervision helps", if the tool really gains that much over the same extra time. The rule asks for a gain of at least 5 in 100 and an interval above zero:

| True gain | Spread between projects | 6 projects | 9 | 15 | 20 | 30 |
|---|---|---|---|---|---|---|
| 5 | 10 | 17% | 26% | 41% | 48% | 50% |
| 8 | 10 | 36% | 56% | 80% | 90% | 95% |
| 8 | 15 | 19% | 29% | 48% | 62% | 80% |
| 10 | 10 | 50% | 74% | 95% | 98% | 100% |

- **Neither 6 nor 9 public projects are enough,** unless all projects gain about the same.
- **If the true gain is exactly 5, no number of projects gets above 50%.** Half of all studies then measure a little less than 5. The rule stays as it is. It means that the tool has to gain clearly more than 5. Our
  prediction was 0 to 10, so "not shown" is a likely result.
