# The interface: a page on your own computer

**Approved by the owner on 25 December 2026, with three changes:** a first screen for the idea, a decision on each line that needs one before the charter can be signed, and buttons to start a free build and to try a step. They are worked in below. How it would look: [the drawing](interface-drawing.html). Nothing in the drawing works. **All four parts are built** ([1](#part-1-is-built), [2](#part-2-is-built), [3](#part-3-is-built), [4](#part-4-is-built)): the page opens, shows what waits for you, takes an example from the first question to the last signature, and starts and stops a build.

**In short:** `facilitator open` shows three screens in your browser: your idea, the build, and what is waiting for you. The page has no rules of its own. It calls the same code as the commands. Websites can be kept out. **A program that runs under your own account can't,** and the same is true of the commands today.

## The three screens

**It opens on "Waiting for me" if something waits,** and otherwise on the screen that you used last.

| Screen | What it shows | What you do there |
|---|---|---|
| **My idea** | A box for your idea. Then the questions, one at a time, with our suggestion and its reason. Then the charter. Then the steps | Type or paste, answer, decide, use your own words, sign |
| **The build** | Each step and how it stands, the time used today, what it may use, and how the last run ended | Start a free build, stop after this step, or stop now |
| **Waiting for me** | Everything that needs you, from all projects, the oldest first | Try a step and judge it, allow or refuse what a step asks for, go to what isn't signed |

- **Everything starts with the box for your idea.** What you type is kept on this computer while you type. Nothing is asked before you press the button, and Enter only makes a new line. The page says what the tool can build today and which model reads your idea. If a word points to something that can't be built yet, such as "text us", it says so there. **An idea can be up to 30,000 characters long.**
- **Lines that need your decision have two buttons:** "Keep this" and "Choose something else". Neither is chosen beforehand, and there is no button that keeps all of them. **You can only sign once each one is decided.** The code that signs checks that, so it also holds in the terminal, where `keep 2` does the same. If a line changes later, it has to be decided again.

- **The charter opens with the lines that need your decision,** in the order of the page that the command prints today: decide, your words, left to us, small, added by us. All groups are open. Nothing is folded away, and the page says how many lines there are.
- **While a model works,** the page says what it does and since when. It shows no percentage, because we don't know one.
- **An empty screen says so in one sentence.**

**These stay in the terminal:** setup, the API key, and everything with a paid model. The page shows the exact command to copy. So no click on the page can allow money. With the option on, the command asks for your computer's password as well.

### Starting a free build, and trying a step

- **The button starts a build with free models only.** The server sets that itself and takes no other mode from the page. If the project is set up for a paid model, the button isn't there, and the page shows the command.
- **It starts nothing that you haven't signed,** and never a second build beside a running one. The same checks run as with the command, also those for memory and for keys in the project. If one refuses, you read its reason on the page.
- **What a program could do with this button:** start work that you have signed, at a time that you didn't choose. That costs electricity and time, and no money. The agent works in its container as always.
- **"Start it in a window of its own"** opens a terminal in which the built program runs in the container, without a network and without your files. The page itself never runs it and never shows what it prints. If no terminal can be opened, the page shows the command.

### Room for the two channels

The agent channel would go below the steps on "The build". The chat with the reasoning model would be a fourth screen, and stand beside the others on a wide window. **Until they exist, the page shows nothing of them:** no empty box, no grey button and no "coming soon".

## One command, and who can reach the page

`facilitator open` starts a small server and opens your browser. Ctrl+C ends it, and so do 30 minutes without an open page. A build runs in its own program and goes on.

| Who | What keeps them out |
|---|---|
| **Another computer or a phone** | The server listens on 127.0.0.1 only. There is no setting to change that |
| **A website that you visit** | Each request needs a secret that only our page has, and has to name our own address as its origin and its host. The host check stops [the known trick](https://github.blog/security/application-security/localhost-dangers-cors-and-dns-rebinding/) in which a website makes its own name point to your computer. No other page may show ours in a frame. Chrome [also asks you](https://developer.chrome.com/blog/local-network-access) before a website contacts your computer, but we don't count on that |
| **Another local page, on another port** | The secret is not kept in a cookie, because [cookies are shared between ports](https://www.rfc-editor.org/rfc/rfc6265#section-8.5) |
| **The coding agent** | Its container has no network, so it can't reach the page |
| **Text from a model or an agent** | It is always shown as plain text, never as part of the page. The page runs only our own script and loads nothing from the internet |
| **Another person's account on this computer** | They don't have the secret. The browser gets it from a private file and not from the command line, where others could read it. [Jupyter does the same](https://jupyter-server.readthedocs.io/en/latest/other/full-config.html). It works once, for one minute. If something else has used it first, the page doesn't open and the terminal says so |

## Signing

1. **You type the word and then press the button:** `sign` for the charter, `sign 3` for step 3. They are the words of the command. The box is always empty at first.
2. **Enter does nothing,** in the box and everywhere else on the page. No button is chosen beforehand, and nothing signs several steps at once.
3. **You sign exactly what you saw.** The page sends a fingerprint of the text along. If the text has changed since, for example in the terminal, nothing is signed and you see the new one.
4. **Clicks that a script makes inside the page are refused.** The browser [marks them](https://developer.mozilla.org/en-US/docs/Web/API/Event/isTrusted). This only stops simple cases.
5. **Each signature leaves a trace that you can see:** a desktop notice "Something was signed", and a list with the time and whether it came from the page or the terminal. Agreed by the owner.
6. **An option: [your computer's password](#an-option-your-computers-password)** for the whole plan, and for allowing money.

### What we can't prevent

**A program that runs under your account can sign for you.** It has your rights, so it could:

- **Move the mouse and press keys.** Your desktop, X11, [offers this to every program](https://xorg.freedesktop.org/archive/X11R7.7/doc/xextproto/xtest.html). The browser can't tell such a click from yours.
- **Write the signature into our files itself,** without any click.
- **Act through the browser,** as an extension or an assistant that may control your pages.

The terminal has the same limit today: it refuses pipes and scripts, but not a program that pretends to be a terminal.

**Three such programs are likely:** an assistant that works directly on your computer, a browser extension, and **the program that your agent has just built, when you try it out.** The agent is locked in, but what it wrote runs with your rights once you start it yourself.

| What could help | What it gives | |
|---|---|---|
| **Try each step in the container,** with a button, or with a command such as `facilitator try 3` | Closes the third way. The program sees only its own folder and has no network. It protects your files as well, and not only the signature | **Agreed by the owner.** To be built before the first small project |
| **The trace** from point 5 | You notice a signature that isn't yours. A program that hides its tracks could hide this too | **Agreed by the owner** |
| **Your computer's password,** for the whole plan and for money | It stops a program that only clicks and types. See below | **An option,** proposed by the owner. We advise it for these two moments, and not for each step |
| **A security key that you touch** | A program can't touch it. But one with your rights could change the code that checks it. It only holds if a second account on the computer does the checking | Not now. It costs a key and a lot of work |

### An option: your computer's password

**When:** once for the whole plan, right before the first build of it, and with it for money. That is when you type `facilitator start`. A plan that changes needs it again. The charter and the single steps don't.

**Changed on 27 December 2026:** we had planned to ask at the end of an idea. But an idea doesn't say what the agent may do, how long it may take or what it may cost. You sign all of that together when the build starts, so the password belongs there. Asking at both places would have meant typing it twice.

**How:** the page and the commands ask the system, which is [polkit](https://polkit.pages.freedesktop.org/polkit/polkit.8.html) on your computer. The system then shows a window of its own, as it does when you install software. You type the password there.

- **The page never sees or stores the password,** and neither does any other part of our tool. We only hear yes, no, or "closed without an answer".
- **It asks each time.** The system could remember a yes for a few minutes, and we don't use that.
- **If the system can't ask,** nothing is signed. It never goes on without the password.
- **It needs one small file in a system folder,** so that the window says what is being asked. `facilitator password` shows you [the file](../src/facilitator/core/io.github.mmccarney370.agent-facilitator.policy) to read first, and then the one command with `sudo` that puts it there.
- **A system that says yes without asking you counts as a no.** We ask it once without a window. Only if it answers that it would have to ask you, the window comes.

| What it stops | What it doesn't stop |
|---|---|
| **A program that clicks and types for you,** such as a browser extension or an assistant. It doesn't know the password | **A program that writes the signature into our files itself,** or switches this option off there. It never has to ask |
| **Somebody at your open computer** who doesn't know the password | **A program that has read your password.** On X11 a program can [read the keys that you type](https://xorg.freedesktop.org/archive/X11R7.7/doc/inputproto/XI2proto.txt), also while the system's window is open. Then it can type it itself, and use it for more than our tool |
| **Signing by accident,** while you click through a page | **A false window** that looks like the system's and asks for your password |
| | **A program that spends money without us.** One that can read your API key doesn't need our permission. Only a limit at the provider stops that |

**Why only at two moments:** each time you type the password is a chance to read it, and somebody who types it often stops looking at who asks.

**The first gap could be made smaller.** A small program that belongs to the system could write the signature, with a key that only the system can read. Then nobody could forge one without the password. But a program with your rights could still change the part of our tool that checks it. It is more work, and code with the system's rights has to be reviewed with great care. We don't advise it for the first version.

## Hidden verdicts

- **The page doesn't get the verdict before you have judged the step.** It isn't hidden on the page: the server doesn't send it. It only says that a verdict is waiting.
- **Nothing gives it away:** no total, no color, no order, no notice, and not how long the check took.
- **You choose right, wrong or unsure, and press "Save my judgement".** The page says beforehand that you can't change it afterwards. Then it shows the verdict.
- **What we can't prevent:** the verdict is in the project's history on your disk, as it is today. Whoever opens that file can read it.

## The same code as the commands

The planner's command used to mix three things: it printed, it read what you typed, and it decided. Now all decisions stand in [`desk.py`](../src/facilitator/planner/desk.py), and [the command](../src/facilitator/planner/command.py) only shows and asks. The page will call the same functions, and neither has a rule of its own.

**The test:** the same answers go in through the terminal and through the page, for all three examples, and the signed files have to be equal to the last byte. Each refusal is tested through both as well.

## Small, plain and light

| | The limit, set before building |
|---|---|
| **Memory of the server** | Under 100 MiB. Python with our commands and the web library takes 68 MiB (measured) |
| **Size of the page** | Under 100 KB in all, and nothing from the internet |
| **Processor** | Under 1% of one core with a page open and no model at work |
| **Asking for news** | Every 5 seconds while you look at the page, and never while it is hidden |
| **Graphics card** | Not used by the page |
| **Narrowest window** | 360 pixels, in one column and without scrolling sideways. Text at least 16 pixels, buttons at least 44 pixels high |

**"Small screen" means a small window on this computer.** A phone can't open the page, because it runs only here.

## What is missing for it

1. **Work of the model that is kept as well.** If you stop while it writes the charter, that charter is begun again. With a real model this can cost many minutes. It has to be there before a real model works for the page.
2. **The planner's steps have to reach a build.** Today they end in a file. Until then "My idea" and "The build" show different projects.
3. **A real model for the planner.** Until then "My idea" only plays the examples, and says so at the top.

## In which order

Each part is reported before the next one starts.

| | Part | It is good enough when |
|---|---|---|
| 1 | The decisions apart from printing, the kept draft, one at a time, and `keep` for the lines that need a decision | The pages and the signed files of the three examples stay the same to the last byte, apart from what `keep` adds. An idea that is stopped anywhere goes on from there and ends in the same files. No charter can be signed with a line undecided, whoever asks |
| 2 | The server and its locks, with "Waiting for me" | Each row of [the table above](#one-command-and-who-can-reach-the-page) has a test that attacks it. A marked verdict appears in no byte that the server sends before the judgement |
| 3 | "My idea" with the box for it, questions, decisions and signing, the notice, and the option with the password | The same answers give the same signed files as the terminal. Enter, a click from a script and an old text sign nothing. Without a yes from the system, no whole plan and no money is allowed. A made-up password appears in none of our files and in nothing that the server receives |
| 4 | "The build" with starting a free one, and trying a step in the container | It shows the same as `facilitator status`, within the limits above. The button can't start a paid build, whatever the page sends. The tried program reaches no network and no file outside its folder |

### Part 1 is built

Tried with scripted replies, in the terminal only.

| | What it does now | How we know |
|---|---|---|
| **The same as before** | The command prints and saves what it did before, apart from `keep` and what it says when you leave | 220 made-up sessions with random answers went through the old and the new command. Every page and every signed file was the same. The old one had [one fault mended](incidents/SETTLED-CASE-an-open-case-vanished.md) first |
| **Nothing is lost** | Each answer is kept at once, in a file that only your account can read. The same command goes on from there | One session was stopped at each of its prompts, and another one was cut off at many places while the model was working. Both ended in the same files, to the last byte |
| **One at a time** | A second terminal is refused. It says where the idea is open and since when | A test with two real programs. If the first one is killed, the next one gets in |
| **Your decision** | `keep 2` takes line 2 as it stands, `decide 2` chooses something else. No charter can be signed before every such line is decided | The code that signs checks it, so the page can't forget it. A line that changes in one letter has to be decided again |
| **One wait, not four** | What you choose is worked in once all these lines are decided. Until now the whole charter was written again after each choice | With our script this is 1 new charter instead of 4 |

We broke 35 of its rules on purpose, one at a time, and a test noticed each. **To begin an idea again,** add `--again`. Your old answers are put aside and not deleted.

### Part 2 is built

`facilitator open` shows "Waiting for me" in your browser: steps to judge, changes that a step asks for, a paused build, and plans and charters that aren't signed.

| | What it does now | How we know |
|---|---|---|
| **You can answer there** | Judge a step, allow or refuse what a step asks for, let a paused build go on. The page calls the same functions as the commands, and shows the same words. What a step changed can be read there since part 4 | Tests with real made-up builds |
| **What isn't signed** | It is named, with a button to the screen where you sign it | |
| **Hidden verdicts** | The page says only that a verdict is waiting. It has no time either, because that would show how long the check took | We hid a marked word in a verdict and looked for it in every byte that the server sent. It came only after the judgement. For "done", "not done" and "unproven", what is sent is the same |
| **The locks** | Each row of [the table above](#one-command-and-who-can-reach-the-page) | Each is attacked in a test: 16 ways to ask for something with one thing wrong, a second user of the key, a second page on this computer in a real Chrome, and the agent's container |
| **Text from an agent stays text** | Also if it is written to become a part of the page | In a real Chrome |
| **Only your own click counts** | Not a click by a script inside the page, and never Enter. The space bar works | In a real Chrome |
| **Light** | 69 MiB of memory, 0.02% of one processor core while a page is open, and 8 KB for the page | Measured with three made-up projects |
| **A narrow window** | 360 pixels, no scrolling sideways, buttons at least 44 pixels high, text at least 16 | In a real Chrome |

**Three things that you may notice:**

- **A file appears in your home folder for a moment** each time the page opens, named `facilitator-open-` and some letters. It holds the key for your browser. It works once, only your account can read it, and it is gone after use or after a minute. It isn't in a hidden folder, because some browsers may not read those.
- **If two use the same key, the page closes for both,** and the terminal says so. We can't tell which one was your browser.
- **The terminal says when a browser has opened the page.** If that wasn't you, press Ctrl+C.

**A fault that only the real browser showed:** our own lock kept your browser out, because the jump from that file to the page counts as coming from elsewhere. All other tests had passed.

**We broke 46 rules of the page once each, to see whether a test notices.** 8 went unnoticed. 7 of them have a better test now. The eighth was a line that did nothing, because another rule already covers it, so it is gone.

**To try it without breaking anything:** `python tests/practice.py` opens the page with a made-up project. It names five things to try. It has a folder of its own, which is deleted when you end it. It found a fault at once: after your last answer, the page still said that the build needs that very answer. Now it says that the build can go on.

**What we did not try:** which browser your computer really opens, and that the page is pleasant to use. We haven't opened a window on your screen. The first time that you type `facilitator open` is that test.

### Part 3 is built

**"My idea" is on the page:** the box for your idea, the questions, the charter, the steps and the tests in code, each with its signature. No real model reads an idea there yet. So it plays our three examples, and says so at the top.

| | What it does now | How we know |
|---|---|---|
| **The same as the terminal** | Every click calls the function that the command calls. You can begin on the page and go on in the terminal, or the other way round | 4 whole paths and 24 random ones went through both. All files were the same, to the last byte |
| **The short questions** | The question, its answers, and a reason that says what you'd lose. The rest is behind "Show details" | Every line that the terminal shows is looked for on the page, at each step. Facts and warnings about a line may not be in something that is folded |
| **Your decision** | "Keep this" and "Choose something else", for each line that needs it. Neither is chosen beforehand | The button to sign isn't there before all are decided. The code that signs checks it once more |
| **Signing** | You type `sign`, or `sign 2` for step 2, and press the button | In a real Chrome: Enter, a click by a script and another word sign nothing. If the text has changed since, nothing is signed |
| **The trace** | A notice for each signature, and the list "Signed so far" with the time and the place. The terminal does it too | A test with both |
| **Nothing is lost** | What you have typed stays when news comes in. If the model breaks, you read why, and "Try again" goes on | Tests in which the model is slow, breaks, or is stopped in the middle |
| **Your own idea** | It is kept while you type, in a file that only your account can read. Lines that can't be built yet are named at once | There is no button to send it, because nobody would read it |

**A fault that a test found:** the page showed "Your answers so far" before there was one.

**The option with [your computer's password](#an-option-your-computers-password)** is built too, and it is off until you turn it on with `facilitator password on`:

- **The lock is in the one function that signs a whole plan.** Nothing is built and no paid model is used without that signature, whoever calls it.
- **Tested with a made-up system that knows a made-up password:** wrong password, closed window, no window, a wrong file, a yes without asking, and a plan that changes while the window is open. All of them sign nothing. The password was in none of our files, in none of our output and in nothing that we told the system.
- **Not tested: the real window.** It needs the file in the system folder, and only you can put it there.

**Rules broken on purpose:** 32 copies of the tool, each without one of its rules. At first the tests missed three of them: a warning next to an answer, "Not decided yet", and a damaged list of signatures. Four more ended at a time limit, which proves nothing. All 32 are noticed now.

**To try it without breaking anything:** `python tests/practice.py`, and then "My idea".

### Part 4 is built

**"The build" is on the page.** It says how each step stands, and has the buttons to start, to stop, to try a step and to sign what a build needs.

| | What it does now | How we know |
|---|---|---|
| **The same as `facilitator status`** | Both take their words from [one place](../src/facilitator/core/telling.py) | Each line that the command prints is looked for on the page: before, during and after a run, with and without your judgement |
| **Free only** | The page sends nothing but which button it was. The program that it starts gets `--free-only`, and refuses by itself if the project may use a paid model | We allowed a paid model before the click and after it, and sent the page's old buttons with "paid" added. Nothing started, and no key was read |
| **Nothing without you** | No button before all is signed and answered, and none beside a running build | Five clicks at once start one build |
| **If it can't start** | You read the reason in the words of the command | Tested with a refusal and with a fault of our own |
| **Signing what a build needs** | The rules, each step and the whole plan, each with its own word. After a change you see only the difference. With the option on, the whole plan asks for your computer's password | Wrong words and a plan that has changed since you read it sign nothing |
| **The list with time and place** | "Signed so far", for the page and the terminal | A test with both |
| **Trying a step** | "Try it" opens a window with the program in it. In the terminal: `facilitator try 3`. If we find one way to start it, it starts. Otherwise you see how | A real container: no network, no file of yours, and nothing left behind, also if you just close the window |
| **What a step changed** | It opens on the page | The verdict isn't in it |

**What you try is a copy,** as that step left the files. What the program saves is gone when you close the window, and never gets into the project.

**What the container doesn't stop:** a program that fills the disk or keeps two processor cores busy until you close the window. And a program can print whatever it wants in its window, so don't type a password there.

**Changed for the terminal as well:** `facilitator status` no longer shows the time of our checks while a build runs. It could have told you how long the check of a step took that you still had to judge.

**Three faults that the tests found:** a build that ended in just the wrong moment was shown as still starting. A project with a damaged history made the whole page stop. And looking whether a build runs could have made another one fail that was starting right then.

**Rules broken on purpose:** 39 copies of the tool, each without one of its rules. At first the tests missed three. Two have a better test now. The third was a check that another rule already covers, so it is gone.

**Not tried:** the window on your own desktop, and a whole build with real models from the button. Your first click on "Try it" is that first test. If no window opens, the page shows the command.

## What could be wrong while every check passes?

- **You sign without reading.** A page makes signing easier than a terminal does. The lines that need you come first, but no check sees whether you read them.
- **The page shows something else than it sends.** An extension can change what you see. The signed text is therefore also saved as a file that you can read.
- **It is plain to us and not to you.** Only you can say that, so you see each part before the next one starts.
