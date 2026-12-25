# The interface: a page on your own computer

**A design. Nothing of it is built.** Written on 25 December 2026, after the owner moved it forward. How it would look: [the drawing](interface-drawing.html). Nothing in the drawing works. The owner has agreed to two parts, trying steps in the container and a notice for each signature. **The design as a whole is still being reviewed.**

**In short:** `facilitator open` shows three screens in your browser: your idea, the build, and what is waiting for you. The page has no rules of its own. It calls the same code as the commands. Websites can be kept out. **A program that runs under your own account can't,** and the same is true of the commands today.

## The three screens

**It opens on "Waiting for me" if something waits,** and otherwise on the screen that you used last.

| Screen | What it shows | What you do there |
|---|---|---|
| **My idea** | The questions, one at a time, with our suggestion and its reason. Then the charter. Then the steps | Answer, choose, use your own words, sign |
| **The build** | Each step and how it stands, the time used today, what it may use, and how the last run ended | Stop after this step, or stop now |
| **Waiting for me** | Everything that needs you, from all projects, the oldest first | Judge a step, allow or refuse what a step asks for, go to what isn't signed |

- **The charter opens with the lines that need your decision,** in the order of the page that the command prints today: decide, your words, left to us, small, added by us. All groups are open. Nothing is folded away, and the page says how many lines there are.
- **While a model works,** the page says what it does and since when. It shows no percentage, because we don't know one.
- **An empty screen says so in one sentence.**

**These stay in the terminal at first:** setup, the API key, allowing a paid model, and starting a build. The page shows the exact command to copy. So no click on the page can allow money. With the option on, the command asks for your computer's password as well.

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
| **Try each step in the container,** with a command such as `facilitator try 3` | Closes the third way. The program sees only its own folder and has no network. It protects your files as well, and not only the signature | **Agreed by the owner.** To be built before the first small project |
| **The trace** from point 5 | You notice a signature that isn't yours. A program that hides its tracks could hide this too | **Agreed by the owner** |
| **Your computer's password,** for the whole plan and for money | It stops a program that only clicks and types. See below | **An option,** proposed by the owner. We advise it for these two moments, and not for each step |
| **A security key that you touch** | A program can't touch it. But one with your rights could change the code that checks it. It only holds if a second account on the computer does the checking | Not now. It costs a key and a lot of work |

### An option: your computer's password

**When:** once for the whole plan, after you have signed its last step, and each time you allow money. A plan that changes needs it again. The single steps don't. With the option off, the plan counts once its last step is signed, as today.

**How:** the page and the commands ask the system, which is [polkit](https://polkit.pages.freedesktop.org/polkit/polkit.8.html) on your computer. The system then shows a window of its own, as it does when you install software. You type the password there.

- **The page never sees or stores the password,** and neither does any other part of our tool. We only hear yes, no, or "closed without an answer".
- **It asks each time.** The system could remember a yes for a few minutes, and we don't use that.
- **If the system can't ask,** nothing is signed. It never goes on without the password.
- **It needs one small file in a system folder,** so that the window says what is being asked. For that you run one command with `sudo`, once. We give you the file to read first.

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

Today the planner's command mixes three things: it prints, it reads what you type, and it decides. The decisions move into functions of their own. The terminal and the page both call these, and neither has a rule of its own.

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

1. **Decisions apart from printing,** as above.
2. **A draft that is kept.** Today nothing is saved before you sign. A page can be closed or loaded again by accident, so your answers have to be kept as you give them.
3. **One at a time.** If the page and the terminal have the same idea open, the second one is refused, with the reason.
4. **The planner's steps have to reach a build.** Today they end in a file. Until then "My idea" and "The build" show different projects.
5. **A real model for the planner.** Until then "My idea" only plays the examples, and says so at the top.

## In which order

Each part is reported before the next one starts. Nothing starts before you have approved this design, and nothing is pushed before the sealed tries have ended.

| | Part | It is good enough when |
|---|---|---|
| 1 | The decisions apart from printing, and the kept draft | The commands' pages and files stay the same to the last byte |
| 2 | The server and its locks, with "Waiting for me" | Each row of [the table above](#one-command-and-who-can-reach-the-page) has a test that attacks it. A marked verdict appears in no byte that the server sends before the judgement |
| 3 | "My idea" with questions and signing, the notice, and the option with the password | The same answers give the same signed files as the terminal. Enter, a click from a script and an old text sign nothing. Without a yes from the system, no whole plan and no money is allowed. A made-up password appears in none of our files and in nothing that the server receives |
| 4 | "The build", and trying a step in the container | It shows the same as `facilitator status`, within the limits above. The tried program reaches no network and no file outside its folder |

## What could be wrong while every check passes?

- **You sign without reading.** A page makes signing easier than a terminal does. The lines that need you come first, but no check sees whether you read them.
- **The page shows something else than it sends.** An extension can change what you see. The signed text is therefore also saved as a file that you can read.
- **It is plain to us and not to you.** Only you can say that, so you see each part before the next one starts.
