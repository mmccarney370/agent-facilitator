# What would a better model for the planner cost?

**Worked out on 26 December 2026, without asking a model, without a key and without spending anything.** The owner asked for the price of one idea, from the first question to the signed steps, at list price.

| | Opus 5.6 | Sonnet 5.6 | Haiku 5.5 |
|---|---|---|---|
| **An idea like [shared costs](../shared-costs-1-questions.txt)**, 99 calls | **$3.10** ($1.70 to $5.50) | **$1.50** ($0.90 to $2.80) | **$0.08** ($0.04 to $0.14) |
| **A smaller idea**, about 50 calls | **$1.30** ($0.70 to $2.40) | **$0.60** ($0.30 to $1.20) | **$0.03** ($0.02 to $0.06) |
| Only the first batch of questions, on average | $0.45 | $0.23 | $0.01 |

**Only the last row is measured,** in the [comparison](../real2/README.md#is-it-the-model-or-our-questions), and only for Opus:

- **What Opus reads** is certain to about 1%. The length of each question is known, and 3.02 characters are one token.
- **What Opus writes** makes up most of the price: about 18,000 tokens for the questions about one idea, thinking included. For the kinds of calls that the comparison didn't have, such as the charter, the steps and the look at each pair, it is **our guess**. In the big example, those are 69 of the 99 calls. The range runs from the shortest reply to the longest.
- **For Sonnet and Haiku we took the sizes of Opus.** They may write more or less. **Nobody has tried how good they are at this,** so a low price says nothing yet.
- **An idea that is changed later** costs more, because parts of it are asked again.

**The prices** per million tokens, read and written, from [Anthropic's list](https://platform.claude.com/docs/en/about-claude/pricing) on that day: Opus 5.6 $4 and $20, Sonnet 5.6 $2 and $10, Haiku 5.5 $0.10 and $0.50. Nothing is saved by the cache, because each call stands alone and is short.

[`price.py`](price.py) works it out again from [the sizes](sizes.json) and the scripted examples.
