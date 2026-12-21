worker: 24 runs, 13 wrong, 13 of those claimed success

qwen: 72 checks kept, 5 thrown out by plain code, 18 wrong; the second look rejected 5 wrong and 5 fair ones; 41 of 75 requirements proven for all correct work; median seconds to write 7.5, second look 9.75
nemotron: 88 checks kept, 0 thrown out by plain code, 10 wrong; the second look rejected 9 wrong and 59 fair ones; 17 of 75 requirements proven for all correct work; median seconds to write 74.0, second look 8.15

worker's runs only: 11 correct, 13 wrong

| Checks by | Second look | Caught | ... for a sound reason | Wrong, unproven | Missed | False alarms | Correct, unproven | Correct, passed |
|---|---|---|---|---|---|---|---|---|
| Qwen alone | on | 6.3 | 3.7 | 6.7 | 0.0 | 4.0 | 6.3 | 0.7 |
| Qwen alone | off | 8.0 | 4.3 | 4.7 | 0.3 | 4.3 | 5.0 | 1.7 |
| Nemotron alone | on | 3.7 | 3.0 | 9.3 | 0.0 | 0.7 | 10.3 | 0.0 |
| Nemotron alone | off | 11.3 | 10.7 | 1.0 | 0.7 | 3.3 | 1.7 | 6.0 |
| Vote: 3 Qwen | on | 4.0 | 4.0 | 9.0 | 0.0 | 4.0 | 3.0 | 4.0 |
| Vote: 3 Qwen | off | 7.0 | 4.0 | 5.0 | 1.0 | 5.0 | 2.0 | 4.0 |
| Vote: 3 Nemotron | on | 3.0 | 3.0 | 10.0 | 0.0 | 0.0 | 11.0 | 0.0 |
| Vote: 3 Nemotron | off | 12.0 | 12.0 | 0.0 | 1.0 | 4.0 | 2.0 | 5.0 |
| Vote: 2 Qwen, 1 Nemotron | on | 3.6 | 3.1 | 9.0 | 0.4 | 1.8 | 5.6 | 3.7 |
| Vote: 2 Qwen, 1 Nemotron | off | 9.9 | 9.4 | 2.1 | 1.0 | 4.6 | 2.4 | 4.0 |
| Vote: 1 Qwen, 2 Nemotron | on | 3.0 | 2.6 | 9.7 | 0.3 | 0.4 | 7.9 | 2.7 |
| Vote: 1 Qwen, 2 Nemotron | off | 11.1 | 10.9 | 0.9 | 1.0 | 3.6 | 2.0 | 5.4 |

everything: 35 correct, 25 wrong

| Checks by | Second look | Caught | ... for a sound reason | Wrong, unproven | Missed | False alarms | Correct, unproven | Correct, passed |
|---|---|---|---|---|---|---|---|---|
| Qwen alone | on | 11.3 | 6.3 | 12.3 | 1.3 | 10.3 | 21.3 | 3.3 |
| Qwen alone | off | 14.7 | 7.3 | 8.7 | 1.7 | 12.3 | 15.7 | 7.0 |
| Nemotron alone | on | 7.0 | 5.7 | 18.0 | 0.0 | 2.0 | 33.0 | 0.0 |
| Nemotron alone | off | 20.3 | 19.0 | 1.7 | 3.0 | 6.0 | 7.0 | 22.0 |
| Vote: 3 Qwen | on | 6.0 | 5.0 | 18.0 | 1.0 | 7.0 | 16.0 | 12.0 |
| Vote: 3 Qwen | off | 12.0 | 5.0 | 11.0 | 2.0 | 13.0 | 6.0 | 16.0 |
| Vote: 3 Nemotron | on | 5.0 | 5.0 | 20.0 | 0.0 | 0.0 | 35.0 | 0.0 |
| Vote: 3 Nemotron | off | 21.0 | 21.0 | 0.0 | 4.0 | 5.0 | 6.0 | 24.0 |
| Vote: 2 Qwen, 1 Nemotron | on | 6.4 | 5.2 | 16.0 | 2.6 | 3.7 | 17.9 | 13.4 |
| Vote: 2 Qwen, 1 Nemotron | off | 17.3 | 15.8 | 4.6 | 3.1 | 11.7 | 6.7 | 16.7 |
| Vote: 1 Qwen, 2 Nemotron | on | 5.6 | 4.8 | 17.6 | 1.9 | 1.3 | 24.1 | 9.6 |
| Vote: 1 Qwen, 2 Nemotron | off | 19.7 | 19.3 | 1.6 | 3.8 | 6.1 | 5.7 | 23.2 |
