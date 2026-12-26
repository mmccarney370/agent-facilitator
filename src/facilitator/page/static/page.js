// The page shows what the server sends, always as plain text, and sends what the owner clicks.
"use strict";

const EVERY = 5000; // Milliseconds between two looks, and only while the page is seen.
const CLOSED = "This page is closed. To open it again, type in the terminal: facilitator open";
const LOST = "The page has lost contact with the tool. If you ended it, type in the terminal: facilitator open";
const items = document.getElementById("items");
const told = document.getElementById("told");
const many = document.getElementById("many");
let secret = sessionStorage.getItem("secret") || "";
let shown = ""; // What stands on the page, so that it only changes when something changed.
let busy = false;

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
  parts.push(make(text.how === "words" ? "p" : "pre", text.says));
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

function show(list) {
  const now = JSON.stringify(list);
  if (now === shown) return;
  shown = now;
  many.textContent = String(list.length);
  many.hidden = !list.length;
  document.title = list.length ? `(${list.length}) Agent Facilitator` : "Agent Facilitator";
  items.replaceChildren(
    ...list.map((item) => {
      const one = make("section");
      one.append(make("p", item.project, "project"), make("h2", item.title));
      for (const text of item.texts) one.append(...piece(text));
      if (item.choices.length) one.append(choose(item));
      return one;
    }),
  );
  if (!list.length) items.append(make("p", "Nothing waits for you."));
}

async function look() {
  if (document.hidden || !secret || busy) return;
  try {
    const list = (await (await post("/waiting", {})).json()).items;
    if (!busy) show(list);
  } catch (error) {
    failed(error);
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
  setInterval(look, EVERY);
}

// Enter does nothing anywhere. A button is pressed with a click or with the space bar.
addEventListener("keydown", (event) => event.key === "Enter" && event.preventDefault(), true);
document.addEventListener("visibilitychange", look);
begin();
