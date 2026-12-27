// The page shows what the server sends, always as plain text, and sends what the owner clicks.
"use strict";

const EVERY = 5000; // Milliseconds between two looks, and only while the page is seen.
const SOON = 1000; // While a model works and the owner waits for it.
const SAVE = 600; // After the last letter of an idea.
const CLOSED = "This page is closed. To open it again, type in the terminal: facilitator open";
const LOCKED = "It runs locked in: without a network, without your files, and on a copy.";
const LOST = "The page has lost contact with the tool. If you ended it, type in the terminal: facilitator open";
const items = document.getElementById("items");
const told = document.getElementById("told");
const many = document.getElementById("many");
const title = document.getElementById("title");
const working = document.getElementById("working");
const tabs = {};
for (const name of ["idea", "build", "waiting"]) tabs[name] = document.getElementById(`to-${name}`);
const typed = new Map(); // What the owner has typed and not sent, so that no news can take it away.
const opened = new Set(); // What they have unfolded.
let secret = sessionStorage.getItem("secret") || "";
let shown = ""; // What stands on the page, so that it only changes when something changed.
let screen = ""; // "idea", "build" or "waiting".
let place = "";
let busy = false;
let began = 0; // When the model began, by the clock of this page.

function make(kind, text, name) {
  const one = document.createElement(kind);
  if (text !== undefined) one.textContent = text;
  if (name) one.className = name;
  return one;
}

async function post(path, body) {
  const answer = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Facilitator": secret },
    body: JSON.stringify(body),
    credentials: "omit",
    cache: "no-store",
  });
  if (answer.status === 403) {
    sessionStorage.removeItem("secret");
    secret = "";
    throw new Error("closed");
  }
  if (!answer.ok) throw new Error("lost");
  return answer;
}

function only(text) {
  shown = "";
  many.hidden = true;
  working.hidden = true;
  told.replaceChildren();
  items.replaceChildren(make("p", text));
}

function failed(error) {
  only(error.message === "closed" ? CLOSED : LOST);
}

function tell(lines) {
  told.replaceChildren(...lines.map((line) => make("p", line)));
  if (lines.length) told.scrollIntoView({ block: "nearest" });
}

function piece(text) {
  const parts = text.head ? [make("h3", text.head)] : [];
  if (text.says) parts.push(make(text.how === "words" ? "p" : "pre", text.says));
  return parts;
}

function choose(item) {
  const box = make("fieldset");
  const row = make("div", undefined, "choices");
  const save = make("button", item.button, "save");
  let said = "";
  save.type = "button";
  save.disabled = true;
  for (const choice of item.choices) {
    const one = make("button", choice.label);
    one.type = "button";
    one.setAttribute("aria-pressed", "false");
    one.addEventListener("click", (event) => {
      if (!event.isTrusted || busy) return;
      said = choice.say;
      for (const other of row.children) other.setAttribute("aria-pressed", String(other === one));
      save.disabled = false;
    });
    row.append(one);
  }
  save.addEventListener("click", async (event) => {
    if (!event.isTrusted || !said || busy) return;
    busy = true;
    for (const one of box.querySelectorAll("button")) one.disabled = true;
    try {
      const reply = await (await post("/answer", { key: item.key, say: said })).json();
      shown = "";
      show(reply.items);
      tell(reply.told);
    } catch (error) {
      failed(error);
    } finally {
      busy = false;
    }
  });
  box.append(row, make("p", item.before, "soft"), save);
  return box;
}

function count(list) {
  many.textContent = String(list.length);
  many.hidden = !list.length;
  document.title = list.length ? `(${list.length}) Agent Facilitator` : "Agent Facilitator";
}

function show(list) {
  count(list);
  const now = JSON.stringify(list);
  if (now === shown) return;
  shown = now;
  title.textContent = "Waiting for me";
  items.replaceChildren(
    ...list.map((item) => {
      const one = make("section");
      one.append(make("p", item.project, "project"), make("h2", item.title));
      for (const text of item.texts) one.append(...piece(text));
      if (item.step) one.append(...step(item.key));
      if (item.choices.length) one.append(choose(item));
      if (item.go) one.append(simple(`Go to ${tabs[item.go].textContent}`, () => turn(item.go)));
      return one;
    }),
  );
  if (!list.length) items.append(make("p", "Nothing waits for you."));
}

// A step that is built: try it in a window of its own, and read what it changed.
const read = new Map(); // What was fetched, so that no news closes it.
function step(key) {
  const said = make("p", undefined, "soft");
  const change = make("pre", read.get(key) || "One moment.");
  const box = make("details");
  async function ask(what, into) {
    try {
      into.textContent = (await (await post(`/step/${what}`, { key })).json()).text;
    } catch (error) {
      failed(error);
    }
  }
  const tries = simple("Try it", async () => {
    tries.disabled = true;
    await ask("try", said);
    tries.disabled = false;
  });
  box.append(make("summary", "What this step changed"), change);
  box.open = opened.has(key);
  box.addEventListener("toggle", async () => {
    if (!box.open) return opened.delete(key);
    opened.add(key);
    if (read.has(key)) return;
    await ask("change", change);
    read.set(key, change.textContent);
  });
  return [make("p", LOCKED, "soft"), tries, said, box];
}

// --- My idea and the build ---

function simple(label, act) {
  const one = make("button", label);
  one.type = "button";
  one.addEventListener("click", (event) => event.isTrusted && !busy && act());
  return one;
}

// One thing that the owner can do: choose, or type, and then press the button.
function form(act) {
  const box = make("fieldset");
  const rows = make("div", undefined, "answers");
  const save = simple(act.label, () => send(act, Object.fromEntries(said())));
  const name = (field) => `${act.key} ${field}`;
  const boxes = [];
  function said() {
    const all = [["say", typed.get(name("say")) || ""]];
    for (const one of boxes) all.push([one.name, one.value]);
    return all;
  }
  function ready() {
    const now = Object.fromEntries(said());
    for (const one of rows.children) one.setAttribute("aria-pressed", String(one.value === now.say));
    const words = Boolean((now.words || "").trim());
    save.disabled = act.word ? now.word.trim() !== act.word : boxes.length > 0 && !now.say && !words;
  }
  for (const choice of act.choices) {
    const one = simple(choice.label, () => {
      typed.set(name("say"), choice.say);
      ready();
    });
    one.value = choice.say;
    for (const text of choice.marks) one.append(" ", make("mark", text));
    rows.append(one);
  }
  if (act.choices.length) box.append(rows);
  const fields = act.word ? [{ name: "word", label: act.before }] : act.fields;
  for (const field of fields) {
    const label = make("label", field.label);
    const one = document.createElement(act.word ? "input" : "textarea");
    one.name = field.name;
    one.value = typed.get(name(field.name)) || "";
    one.autocomplete = "off";
    one.spellcheck = false;
    one.addEventListener("input", () => {
      typed.set(name(field.name), one.value);
      if (field.name === "words") typed.delete(name("say")); // Now their own words count.
      ready();
    });
    boxes.push(one);
    label.append(one);
    box.append(label);
  }
  if (act.before && !act.word) box.append(make("p", act.before, "soft"));
  if (boxes.length) save.className = "save";
  box.append(save);
  ready();
  return box;
}

function fold(one, name) {
  const box = make("details", undefined, one.button ? "beside" : "");
  box.append(make("summary", one.label));
  for (const text of one.texts) box.append(...piece(text));
  for (const act of one.acts) box.append(form(act));
  box.open = opened.has(name);
  box.addEventListener("toggle", () => (box.open ? opened.add(name) : opened.delete(name)));
  return box;
}

function card(one) {
  if (one.how === "title") return make("h2", one.head, "group");
  const box = make("section", undefined, one.how.replace(" ", "-"));
  if (one.over) box.append(make("p", one.over, "project"));
  if (one.head) box.append(make("h2", one.head));
  for (const text of one.texts) box.append(...piece(text));
  for (const act of one.acts) box.append(form(act));
  if (one.go) box.append(simple("See what waits for you", () => turn(one.go)));
  if (one.step) box.append(...step(one.step));
  one.folds.forEach((it) => box.append(fold(it, `${place} ${one.head} ${it.label}`)));
  return box;
}

// The box for the owner's own idea. It is kept while they type, and nothing is asked.
let later = 0;
function own(text) {
  const box = make("section");
  const label = make("label", "Your idea:");
  const area = document.createElement("textarea");
  const how = make("p", "Enter makes a new line and sends nothing.", "soft");
  const cant = make("div");
  area.id = "own";
  area.className = "own";
  area.value = typed.get("own") ?? text;
  async function keep() {
    clearTimeout(later);
    later = 0;
    try {
      const reply = await (await post("/idea/own", { text: area.value })).json();
      how.textContent = reply.kept ? "Saved on this computer. Nothing is sent anywhere." : "Not saved.";
      cant.replaceChildren(...reply.told.map((line) => make("p", line)));
    } catch (error) {
      failed(error);
    }
  }
  area.addEventListener("input", () => {
    typed.set("own", area.value);
    how.textContent = "Not saved yet.";
    clearTimeout(later);
    later = setTimeout(keep, SAVE);
  });
  area.addEventListener("blur", () => later && keep());
  label.append(area);
  box.append(label, how, cant);
  return box;
}

function minutes() {
  const some = Math.floor((Date.now() - began) / 1000);
  return some < 60 ? `${some} seconds` : `${Math.floor(some / 60)} min ${some % 60} s`;
}

function display(view) {
  began = Date.now() - view.seconds * 1000;
  working.hidden = !view.working;
  working.textContent = view.working ? `${view.working} It has been at it for ${minutes()}.` : "";
  const { seconds, own: mine, ...rest } = view;
  const now = JSON.stringify(rest);
  if (now === shown) return;
  shown = now;
  title.textContent = view.title;
  const other = place !== view.place;
  place = view.place;
  const cards = view.cards.map(card).filter((one) => one.childNodes.length);
  if (mine != null) cards.splice(1, 0, own(mine));
  items.replaceChildren(...cards);
  tell(view.told);
  if (other) scrollTo(0, 0);
}

async function send(act, said) {
  busy = true;
  for (const one of items.querySelectorAll("button")) one.disabled = true;
  try {
    const body = { say: "", words: "", test: "", word: "", ...said, key: act.key };
    const view = await (await post(`/${screen}/do`, body)).json();
    if (view.done) for (const name of [...typed.keys()]) if (name.startsWith(act.key)) typed.delete(name);
    shown = "";
    display(view);
  } catch (error) {
    failed(error);
  } finally {
    busy = false;
  }
}

// --- Both ---

async function turn(to) {
  screen = to;
  shown = "";
  for (const [name, one] of Object.entries(tabs)) one.setAttribute("aria-current", String(name === to));
  tell([]);
  working.hidden = true;
  await look();
  scrollTo(0, 0);
}

async function look() {
  if (document.hidden || !secret || busy) return;
  try {
    const list = (await (await post("/waiting", {})).json()).items;
    if (busy) return;
    if (!screen) return turn(list.length ? "waiting" : "idea");
    if (screen === "waiting") return show(list);
    count(list);
    const asked = screen;
    const view = await (await post(`/${asked}`, {})).json();
    if (!busy && screen === asked) display(view);
  } catch (error) {
    failed(error);
  }
}

async function wait() {
  while (secret) {
    await new Promise((done) => setTimeout(done, working.hidden ? EVERY : SOON));
    await look();
  }
}

// One request stays open for as long as the page is, so that the tool knows when to end.
async function here() {
  while (secret) {
    try {
      const reader = (await post("/here", {})).body.getReader();
      while (!(await reader.read()).done);
    } catch {
      // `look` says what is wrong.
    }
    await new Promise((done) => setTimeout(done, EVERY));
  }
}

async function begin() {
  const ticket = location.hash.slice(1);
  if (ticket) {
    history.replaceState(null, "", "/");
    try {
      secret = (await (await post("/enter", { ticket })).json()).secret;
      sessionStorage.setItem("secret", secret);
    } catch (error) {
      failed(error);
      return;
    }
  }
  if (!secret) {
    only(CLOSED);
    return;
  }
  here();
  await look();
  wait();
}

// Enter never presses anything. It only makes a new line where the owner writes. A button is
// pressed with a click or with the space bar.
addEventListener(
  "keydown",
  (event) => event.key === "Enter" && event.target.tagName !== "TEXTAREA" && event.preventDefault(),
  true,
);
for (const [name, one] of Object.entries(tabs))
  one.addEventListener("click", (event) => event.isTrusted && !busy && turn(name));
document.addEventListener("visibilitychange", look);
begin();
