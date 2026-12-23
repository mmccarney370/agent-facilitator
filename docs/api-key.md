# The API key for a paid model

A build uses only models on this machine. The owner can allow one paid model for one build, and that needs an API key. This page says where the key is and how we know where it is not.
The code is short: [`paid.py`](../src/facilitator/core/paid.py), `key` and `allow_paid` in [`cli.py`](../src/facilitator/cli.py), and the [proxy](../src/facilitator/workspace/credential_proxy.py) that adds it to a request.

| Question | Answer |
|---|---|
| How is it stored? | `facilitator key`, in your own terminal. It asks for the key and does not show it. It refuses to run without a terminal, and it refuses a login of a plan |
| Where? | `~/.config/agent-facilitator/anthropic.key`, or below `$XDG_CONFIG_HOME` if that is set. It is plain text and outside of this repository |
| Who can read it? | Your account and the administrator (root): the file has mode 600, and a build refuses it if others can read it. **So any program that you start yourself can read it too,** also another coding agent that runs outside of our container |
| How is it deleted? | `facilitator key --remove` deletes the file. **Then delete the key in the Console as well.** Only that makes it useless, also for a copy in a backup |

## Where it does not go

| Place | Why not | What checks it |
|---|---|---|
| The container | It gets a stand-in, which only our proxy accepts. The proxy runs outside, and puts the real key in its place. The container sees the project's copy and the proxy's socket, and has no network | A test starts the real agent and searches every file and every process inside. It finds the stand-in and not the key. The same test sees the key arrive at a scripted provider |
| A log | The proxy logs the method, the path and the status. The key is held in a type that prints as stars | The same test turns all logs on and searches them, and the description of the container |
| The command line and the shell's history | It is typed at a question, and never part of a command | The same test searches the container's command line |
| The build's folder | Nothing writes it there | The same test searches all files that a run leaves |
| The repository | The file is outside of it, and `*.key` is ignored | A test before every push looks for anything like a real key in every file that Git keeps |

The tests are in [`test_paid.py`](../tests/test_paid.py), with a made-up key.

## What this does not cover

- What the terminal itself records, if you record it, and the clipboard that you paste from.
- The computer's memory while a build runs, and what the system writes from it to the disk.
- What the account pays with. The tool counts by itself and stops at its limit, but it cannot see whether credits or bought money are used.
