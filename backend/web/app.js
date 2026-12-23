"use strict";
const statusLine = document.getElementById("status");
const retry = document.getElementById("retry");

async function connect() {
  retry.hidden = true;
  statusLine.textContent = "Connecting…";
  const slow = setTimeout(() => {
    statusLine.textContent = "Ibrahim is waking up. This takes about a minute.";
  }, 3000);
  try {
    const reply = await fetch("/health", { cache: "no-store", signal: AbortSignal.timeout(90000) });
    if (!reply.ok) throw new Error("not ready");
    await resume();
  } catch {
    statusLine.textContent = navigator.onLine
      ? "Ibrahim did not answer. Try again in a moment."
      : "You are offline. Connect to the internet and try again.";
    retry.hidden = false;
  } finally {
    clearTimeout(slow);
  }
}

const signin = document.getElementById("signin");
const signout = document.getElementById("signout");
let accessToken = null; // memory only, gone when the app closes

function show(signedIn) {
  signin.hidden = signedIn;
  bar.hidden = !signedIn;
  drawer.hidden = !signedIn;
  chat.hidden = !signedIn;
  document.body.classList.toggle("out", !signedIn);
  if (!signedIn) {
    drafts.clear(); box.value = ""; conversationId = null;
    drawn++; // drop a Today reply that arrives after signing out
    agendaBox.replaceChildren();
    add.reset();
    add.hidden = true;
    openAdd.hidden = true;
  }
  paint();
  newChat();
  statusLine.textContent = "";
  if (signedIn) {
    refreshPending();
    if (wide.matches) loadHistory().catch(failed);
  } else {
    latest++; // drop a history reply that arrives after signing out
    results.replaceChildren();
    search.value = "";
    showPending(0);
  }
}

// One tab at a time: two refreshes with the same token would revoke this phone.
function web(path, options = {}) {
  return navigator.locks.request("ibrahim-session", () => fetch("/auth/web/" + path, {
    method: "POST", ...options, headers: { "X-Ibrahim": "web", ...options.headers },
  }));
}

let renewing = null;
function renew() {
  renewing ??= (async () => {
    const reply = await web("refresh");
    if (reply.status !== 401 && !reply.ok) throw new Error(reply.status);
    accessToken = reply.ok ? (await reply.json()).access_token : null;
    return reply.ok;
  })().finally(() => { renewing = null; });
  return renewing;
}

async function resume() {
  try {
    show(await renew());
  } catch (error) {
    if (error.message !== "429") throw error;
    show(false); // still offer the sign-in form
  }
}

let signingIn = false; // a double tap would register this phone twice
signin.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (signingIn) return;
  signingIn = true;
  signin.querySelector("button").disabled = true;
  statusLine.textContent = "Signing in…";
  try {
    const setup = await fetch("/auth/web/config");
    const config = await setup.json();
    if (!setup.ok) { statusLine.textContent = config.detail || "Sign-in is not available."; return; }
    const supabase = await fetch(config.supabase_url + "/auth/v1/token?grant_type=password", {
      method: "POST",
      headers: { apikey: config.publishable_key, "Content-Type": "application/json" },
      body: JSON.stringify({ email: signin.elements.email.value, password: signin.elements.password.value }),
    });
    signin.elements.password.value = "";
    if (!supabase.ok) throw new Error("refused");
    const reply = await web("login", {
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + (await supabase.json()).access_token },
      body: JSON.stringify({ device_name: "Phone web app" }),
    });
    if (reply.status === 409) {
      statusLine.textContent = "Five devices are already signed in. Remove one first.";
      return;
    }
    if (!reply.ok) throw new Error("refused");
    accessToken = (await reply.json()).access_token;
    show(true);
  } catch {
    statusLine.textContent = "Sign-in did not work. Check your email and password.";
  } finally {
    signingIn = false;
    signin.querySelector("button").disabled = false;
  }
});

signout.addEventListener("click", async () => {
  const reply = await web("logout").catch(() => null);
  if (reply && (reply.ok || reply.status === 401)) show(false); // 401: already signed out
  else statusLine.textContent = "Could not sign out. Try again.";
});

const chat = document.getElementById("chat");
const chatLog = document.getElementById("log");
const composer = document.getElementById("composer");
const box = document.getElementById("message");
const send = document.getElementById("send");
let conversationId = null;

const themeColor = document.querySelector('meta[name="theme-color"]');
const scroller = document.getElementById("scroll");
const welcome = document.getElementById("welcome");
const add = document.getElementById("add");
const openAdd = document.getElementById("openadd");
// Nastaliq needs tall lines, so only mostly-Urdu text gets them.
const isUrdu = (text) => (text.match(/[\u0600-\u06FF]/g) || []).length > (text.match(/[A-Za-z]/g) || []).length;

// What is typed stays with the chat it was typed in.
const drafts = new Map();
const chatKey = () => conversationId || "new";
function keepDraft() { if (box.value) drafts.set(chatKey(), box.value); else drafts.delete(chatKey()); }
function restoreDraft() { box.value = drafts.get(chatKey()) || ""; fitBox(); }

let view = 0;
let opening = 0; // the latest chat or screen asked for wins
let chatTitle = "";
function newChat(id = null) {
  keepDraft();
  view++;
  opening++;
  conversationId = id;
  chatTitle = "";
  chatLog.replaceChildren();
  categoryBox.value = "";
  document.getElementById("confirm").replaceChildren();
  if (!add.hidden) showAdd(false);
  selectTab("openchat");
  restoreDraft(); // after the box is on screen, so it can be measured
  scroller.scrollTop = 0;
}

function addLine(text, who) {
  const line = document.createElement("p");
  line.textContent = who === "them" ? plain(text) : text; // never innerHTML: replies are shown as plain text
  line.className = who;
  line.dir = "auto"; // Urdu reads right to left
  if (isUrdu(text)) line.lang = "ur";
  welcome.hidden = true;
  chatLog.append(line);
  return line;
}

const toEnd = () => { scroller.scrollTop = scroller.scrollHeight; };

let sending = false;
function fitBox() {
  box.style.height = "auto";
  box.style.height = Math.min(box.scrollHeight, 160) + "px";
  box.lang = isUrdu(box.value) ? "ur" : "";
  send.disabled = sending || !box.value.trim();
}
box.addEventListener("input", fitBox);
box.addEventListener("keydown", (event) => { // with a real keyboard, Enter sends
  if (event.key !== "Enter" || event.shiftKey || event.isComposing || !matchMedia("(pointer: fine)").matches) return;
  event.preventDefault();
  composer.requestSubmit();
});

composer.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = box.value.trim();
  if (!text || sending) return;
  sending = true;
  const asked = view;
  const key = chatKey();
  const mine = addLine(text, "me");
  box.value = "";
  drafts.delete(key);
  fitBox();
  toEnd();
  statusLine.textContent = "Ibrahim is thinking…";
  const post = (body) => fetch("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + accessToken },
    body: JSON.stringify(body),
  });
  const again = () => renew().catch(() => false);
  const result = await sendMessage(post, again, text, conversationId);
  sending = false;
  fitBox();
  if (asked !== view) { // another chat is open now
    statusLine.textContent = "";
    if (result.signedOut) show(false);
    else if (result.error) {
      const here = chatKey() === key;
      const typed = here ? box.value : drafts.get(key);
      drafts.set(key, typed ? text + "\n" + typed : text); // keep both
      if (here) restoreDraft();
      statusLine.textContent = "Your message in the other chat did not send. It is saved there.";
    }
    return;
  }
  statusLine.textContent = result.error || "";
  if (result.error) {
    box.value = text; // keep what was typed
    fitBox();
    mine.remove(); // so a retry does not show it twice
    welcome.hidden = chatLog.children.length > 0;
    if (result.signedOut) show(false);
  } else {
    if (!conversationId) chatTitle = text.slice(0, 40);
    conversationId = result.conversationId;
    if (box.value) drafts.delete("new");
    if (!chatLog.hidden) selectTab("openchat");
    const answer = addLine(result.reply, "them"); // a long answer is read from its first line
    answer.scrollIntoView({ block: answer.offsetHeight > scroller.clientHeight ? "start" : "nearest" });
    refreshPending();
    if (result.approvals) await showProposals(result.approvals, asked);
    if (wide.matches) loadHistory().catch(failed);
  }
});

document.getElementById("newchat").addEventListener("click", () => newChat());

const historyPanel = document.getElementById("history");
const search = document.getElementById("search");
const filter = document.getElementById("filter");
const results = document.getElementById("results");
const categoryBox = document.getElementById("category");

async function api(path, options = {}) {
  const call = () => fetch(path, { ...options,
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + accessToken } });
  let reply = await call();
  if (reply.status === 401) {
    if (await renew()) reply = await call();
    else show(false);
  }
  if (!reply.ok) {
    const data = await reply.json().catch(() => ({}));
    const error = new Error(typeof data.detail === "string" ? data.detail : "failed");
    error.answered = true; // the server replied, so we know what happened
    throw error;
  }
  return reply.json();
}

const note = (text, className = "note") => element("li", text, className);
const failed = () => { results.replaceChildren(note("Could not load your chats. Try again.")); };

async function openChat(item) {
  const mine = ++opening;
  const rows = await api("/conversations/" + item.id);
  if (mine !== opening) return; // something else was opened meanwhile
  newChat(item.id);
  chatTitle = item.title || "Untitled chat";
  categoryBox.value = item.category || "";
  selectTab("openchat");
  rows.forEach((m) => addLine(m.content, m.role === "user" ? "me" : "them"));
  toEnd();
  openDrawer(false);
}

const day = (value) => new Date(value).toLocaleDateString("en-CA", { timeZone: "Asia/Karachi" });
function age(value) {
  const days = Math.round((Date.parse(day(Date.now())) - Date.parse(day(value))) / 86400000);
  return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days <= 7 ? "Previous 7 days" : "Older";
}

let latest = 0; // ignore a slow, older search that answers late
async function loadHistory() {
  const mine = ++latest;
  const query = new URLSearchParams({ q: search.value });
  if (filter.value) query.set("category", filter.value);
  const items = await api("/conversations?" + query);
  if (mine !== latest) return;
  let group = "";
  const rows = [];
  for (const item of items) {
    if (age(item.updated_at) !== group) {
      group = age(item.updated_at);
      rows.push(note(group, "when"));
    }
    const row = document.createElement("li");
    const button = actionButton(item.title || "Untitled chat",
      () => openChat(item).catch(() => { statusLine.textContent = "Could not open that chat."; openDrawer(false); }));
    button.dir = "auto";
    button.toggleAttribute("aria-current", item.id === conversationId);
    row.append(button);
    rows.push(row);
  }
  results.replaceChildren(...(rows.length ? rows : [note("No chats found.")]));
}

const drawer = document.getElementById("drawer");
const shade = document.getElementById("shade");
const menu = document.getElementById("openhistory");
const main = document.querySelector("main");
const wide = matchMedia("(min-width: 900px)");

function openDrawer(open) {
  const over = open && !wide.matches;
  const was = drawer.classList.contains("open");
  drawer.classList.toggle("open", over);
  shade.hidden = !over;
  main.inert = over; // the chat behind cannot be tapped or tabbed to
  menu.setAttribute("aria-expanded", String(over));
  if (was && !over) menu.focus();
  if (over) keepBack();
}
menu.addEventListener("click", () => {
  openDrawer(true);
  document.getElementById("openchat").focus();
  loadHistory().catch(failed);
});
shade.addEventListener("click", () => openDrawer(false));
document.addEventListener("keydown", (event) => { if (event.key === "Escape") openDrawer(false); });
wide.addEventListener("change", () => {
  openDrawer(false);
  if (wide.matches && !chat.hidden) loadHistory().catch(failed);
});
document.getElementById("openchat").addEventListener("click", () => { newChat(); openDrawer(false); });

let typing;
search.addEventListener("input", () => {
  clearTimeout(typing);
  typing = setTimeout(() => loadHistory().catch(failed), 300);
});
filter.addEventListener("change", () => loadHistory().catch(failed));
categoryBox.addEventListener("change", () => {
  api("/conversations/" + conversationId + "/category",
    { method: "POST", body: JSON.stringify({ category: categoryBox.value }) })
    .catch(() => { statusLine.textContent = "Could not change the category."; });
});

const panel = document.getElementById("panel");

// One spare history entry, so the phone's Back button goes back inside the app.
const deep = () => drawer.classList.contains("open") || !panel.hidden || Boolean(conversationId);
function keepBack() { if (!window.history.state?.deep) window.history.pushState({ deep: true }, ""); }
window.addEventListener("popstate", () => {
  if (chat.hidden || !deep()) { window.history.back(); return; } // nothing to close: leave
  if (drawer.classList.contains("open")) openDrawer(false);
  else if (!panel.hidden) { selectTab("openchat"); statusLine.textContent = ""; } // back to the same chat
  else { newChat(); statusLine.textContent = ""; }
  if (deep()) keepBack();
});

function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

const pending = document.getElementById("pending");
function showPending(count) {
  pending.textContent = count;
  pending.hidden = document.getElementById("dot").hidden = !count;
  menu.setAttribute("aria-label", count ? "Menu, " + count + " waiting for approval" : "Menu");
}
function refreshPending() {
  api("/approvals").then(({ approvals }) => showPending(approvals.length)).catch(() => {});
}

const isoTime = /\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d:\d\d)/g;

function approvalCard(item, done = () => {}) {
  const [summary, ...rest] = approvalLines(item);
  const expiry = rest.pop();
  const details = document.createElement("dl");
  for (const line of rest) {
    const cut = line.indexOf(": ");
    const row = document.createElement("div");
    const value = element("dd", line.slice(cut + 2));
    value.dir = "auto";
    row.append(element("dt", line.slice(0, cut)), value);
    details.append(row);
  }
  const card = element("div", "", "card");
  const heading = element("h3", summary);
  heading.dir = "auto";
  const actions = element("div", "", "actions");
  card.append(heading, details, element("p", expiry, "meta"), actions);
  const choices = [["Reject", "reject"], ["Approve", "approve"]];
  for (const [word, path] of choices.slice(0, canApprove(item) ? 2 : 1)) {
    const button = actionButton(word, async () => {
      card.querySelectorAll("button").forEach((b) => { b.disabled = true; }); // no double taps
      try {
        const result = await api("/approvals/" + item.id + "/" + path, { method: "POST" });
        card.replaceChildren(heading, element("p", "Result: " + result.status, "meta"));
        refreshPending();
        done();
      } catch (error) {
        // Not re-enabled: reopen the screen to see where it stands.
        card.append(element("p", (error.answered ? "Not done: " + error.message : "No confirmation")
          + ". Open Approvals again to check."));
      }
    });
    if (path === "approve") button.className = "primary";
    actions.append(button);
  }
  return card;
}

// Cards under the reply for what was just proposed. Only a tap here can approve.
async function showProposals(ids, shownIn) {
  try {
    const { approvals } = await api("/approvals");
    if (shownIn !== view) return;
    for (const item of approvals.filter((a) => ids.includes(a.id))) {
      const card = approvalCard(item);
      chatLog.append(card);
      card.scrollIntoView({ block: "nearest" });
    }
  } catch {
    statusLine.textContent = "Could not load the card. Open Approvals.";
  }
}

const empty = (text) => element("p", text, "empty");
function entry(title, meta, extra = "") {
  const node = element("div", "", "item");
  const name = element("p", title);
  name.dir = "auto";
  node.append(name);
  if (meta) node.append(element("p", meta, "meta"));
  if (extra) { const more = element("p", extra, "meta"); more.dir = "auto"; node.append(more); }
  return node;
}

let asked = 0;
async function openPanel(name, load) {
  const mine = ++asked;
  opening++;
  selectTab(name);
  openDrawer(false);
  panel.replaceChildren(empty("Loading…"));
  try {
    const nodes = await load();
    if (mine === asked) panel.replaceChildren(...nodes);
  } catch {
    if (mine === asked) panel.replaceChildren(empty("Could not load. Try again."));
  }
}

document.getElementById("openapprovals").addEventListener("click", () => openPanel("openapprovals", async () => {
  const { approvals } = await api("/approvals");
  showPending(approvals.length);
  return approvals.length ? approvals.map((item) => approvalCard(item))
    : [empty("Nothing is waiting for your approval.")];
}));

const propose = (action, payload) => api("/approvals/propose",
  { method: "POST", body: JSON.stringify({ action_type: action, payload }) });

function icon(path) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const line = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  line.setAttribute("d", path);
  svg.append(line);
  return svg;
}

// An action that cannot be undone takes two taps: the icon first turns into a question.
function twoTap(path, name, confirm, run) {
  let armed = false;
  const button = actionButton("", async () => {
    if (!armed) {
      arm(true);
      setTimeout(() => arm(false), 4000);
      return;
    }
    button.disabled = true;
    try { await run(); } catch (error) {
      statusLine.textContent = error.answered ? "Not done: " + error.message : "No confirmation. Check the list again.";
      button.disabled = false;
    }
  });
  function arm(on) {
    armed = on;
    button.className = on ? "act armed" : "act";
    button.replaceChildren(on ? confirm : icon(path));
    button.setAttribute("aria-label", on ? confirm + " " + name : name);
  }
  arm(false);
  return button;
}

const TICK = "M5 12.5l4.5 4.5L19 7.5";
const CROSS = "M7 7l10 10M17 7L7 17";

function listRow(kind, item, group, reload) {
  const task = kind === "tasks";
  const title = task ? item.title : item.text;
  const due = shortWhen(task ? item.due_at : item.remind_at);
  const about = [task ? "" : "Reminder", due, task ? item.notes : ""];
  const row = entry(title, about.filter(Boolean).join(" \u00b7 "));
  row.classList.add("entry", group);
  row.append(twoTap(task ? TICK : CROSS, (task ? "Finish " : "Cancel ") + title,
    task ? "Done?" : "Cancel?", async () => {
      // The second tap is the owner's yes: queue the change, then approve it.
      const asked = await propose(task ? "task.complete" : "reminder.cancel",
        task ? { task_id: item.id } : { reminder_id: item.id });
      await api("/approvals/" + asked.id + "/approve", { method: "POST" });
      await reload();
    }));
  return row;
}

// Tasks and reminders together, soonest first, grouped by when they are due.
async function agenda(reload) {
  const [{ tasks }, { reminders }] = await Promise.all([api("/tasks?limit=200"), api("/reminders?limit=200")]);
  const all = [
    ...tasks.map((item) => ({ kind: "tasks", item, due: item.due_at, title: item.title })),
    ...reminders.map((item) => ({ kind: "reminders", item, due: item.remind_at, title: item.text })),
  ].sort((a, b) => (Date.parse(a.due) || Infinity) - (Date.parse(b.due) || Infinity));
  for (const one of all) one.group = dueGroup(one.due);
  const section = (group, heading, limit = Infinity) => {
    const found = all.filter((one) => one.group === group);
    if (!found.length) return [];
    const rows = found.slice(0, limit).map((one) => listRow(one.kind, one.item, group, reload));
    if (found.length > limit) rows.push(actionButton("See all " + found.length, showLists));
    return [element("h3", heading, group), ...rows];
  };
  return { all, section };
}

const showLists = () => openPanel("openlists", async () => {
  const { all, section } = await agenda(showLists);
  return all.length ? [...section("overdue", "Overdue"), ...section("today", "Today"),
    ...section("later", "Coming up"), ...section("none", "No date")]
    : [empty("No tasks or reminders. Add one from a new chat.")];
});
document.getElementById("openlists").addEventListener("click", showLists);

const showApprovals = () => document.getElementById("openapprovals").click();
const agendaBox = document.getElementById("agenda");
let drawn = 0;
async function loadToday() {
  if (chat.hidden) return;
  const mine = ++drawn;
  document.getElementById("date").textContent = new Date().toLocaleDateString("en-GB",
    { timeZone: "Asia/Karachi", weekday: "long", day: "numeric", month: "long" });
  if (!agendaBox.children.length) agendaBox.replaceChildren(empty("Loading your day…"));
  try {
    const [{ all, section }, { approvals }] = await Promise.all([agenda(loadToday), api("/approvals")]);
    if (mine !== drawn) return;
    showPending(approvals.length);
    const nodes = [];
    if (approvals.length) {
      const waiting = actionButton(approvals.length === 1 ? "1 item is waiting for your approval"
        : approvals.length + " items are waiting for your approval", showApprovals);
      waiting.className = "waiting";
      nodes.push(waiting);
    }
    nodes.push(...section("overdue", "Overdue", 3), ...section("today", "Today", 5), ...section("later", "Coming up", 3));
    const due = all.filter((one) => one.group === "overdue" || one.group === "today");
    if (!all.length) nodes.push(empty("Nothing is waiting for you today."));
    if (due.length) {
      const plan = actionButton("Plan my day", () => {
        box.value = planMessage(due.slice(0, 20).map((one) => ({ title: one.title, when: when(one.due) })));
        fitBox();
        box.focus();
        statusLine.textContent = "Check the message, then send it. It goes to Gemini.";
      });
      plan.className = "plan";
      nodes.push(plan);
    }
    agendaBox.replaceChildren(...nodes);
    openAdd.hidden = !add.hidden;
  } catch {
    if (mine === drawn) agendaBox.replaceChildren(empty("Could not load your day."), actionButton("Try again", loadToday));
  }
}

function showAdd(open) {
  add.hidden = !open;
  openAdd.hidden = open;
}
openAdd.addEventListener("click", () => { showAdd(true); add.elements.addtext.focus(); });
document.getElementById("closeadd").addEventListener("click", () => { add.reset(); showAdd(false); openAdd.focus(); });
add.addEventListener("submit", async (event) => {
  event.preventDefault();
  const kind = event.submitter?.value || "tasks";
  const text = add.elements.addtext.value.trim();
  const time = karachiIso(add.elements.addtime.value);
  if (!text) return;
  if (kind === "reminders" && !time) { statusLine.textContent = "Choose a time for the reminder."; return; }
  const buttons = add.querySelectorAll("button");
  buttons.forEach((b) => { b.disabled = true; });
  try {
    const asked = await propose(kind === "tasks" ? "task.create" : "reminder.create",
      kind === "tasks" ? { title: text, due_at: time } : { text, remind_at: time });
    add.reset();
    showAdd(false);
    statusLine.textContent = "Check it, then approve.";
    document.getElementById("confirm").replaceChildren(approvalCard(asked, loadToday));
    refreshPending();
  } catch (error) {
    statusLine.textContent = error.answered ? "Not added: " + error.message : "No confirmation. Check Approvals.";
  } finally {
    buttons.forEach((b) => { b.disabled = false; });
  }
});
document.addEventListener("visibilitychange", () => { if (!document.hidden && !welcome.hidden) loadToday(); });

function paint() { themeColor.content = getComputedStyle(document.body).backgroundColor; }
let theme = "system";
function applyTheme(name) {
  theme = name;
  if (name === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = name;
  try { localStorage.setItem("theme", name); } catch { /* storage blocked */ }
  paint();
}
try { theme = localStorage.getItem("theme") || "system"; } catch { /* storage blocked */ }
applyTheme(theme);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", paint);

function themeChoices() {
  const group = element("div", "", "choices");
  for (const name of ["system", "light", "dark"]) {
    const button = actionButton(name[0].toUpperCase() + name.slice(1), () => {
      applyTheme(name);
      for (const other of group.children) other.setAttribute("aria-pressed", String(other === button));
    });
    button.setAttribute("aria-pressed", String(theme === name));
    group.append(button);
  }
  return group;
}

function actionButton(label, action) {
  const button = element("button", label);
  button.type = "button";
  button.addEventListener("click", action);
  return button;
}

function deviceCard(device, current) {
  const mine = device.id === current;
  const card = element("div", "", "item device");
  const text = element("div", "");
  text.append(element("p", device.device_name + (mine ? " (this phone)" : "")),
    element("p", "Last used " + when(device.last_seen_at || device.registered_at), "meta"));
  card.append(text);
  if (mine) return card; // this phone is removed with "Sign out this phone"
  let armed = false;
  const button = actionButton("Remove", async () => {
    if (!armed) { armed = true; button.textContent = "Tap again to remove"; return; }
    button.disabled = true;
    try {
      await api("/auth/devices/" + device.id + "/revoke", { method: "POST" });
      card.replaceChildren(element("p", "Removed.", "meta"));
    } catch {
      text.append(element("p", "Not confirmed. Open Settings again to check.", "meta"));
    }
  });
  button.className = "danger";
  card.append(button);
  return card;
}

const PRIVACY = "Your chats are saved in your own Supabase database and sent to Google's Gemini to get replies. "
  + "Ibrahim uses a paid Gemini key, so Google says it uses them not to improve its products. "
  + "Google keeps them for 55 days to detect misuse, and its staff may read anything flagged. "
  + "Do not type passwords or patient details. "
  + "This app keeps a locked sign-in cookie and your theme choice on this phone.";

document.getElementById("openaccount").addEventListener("click", () => openPanel("openaccount", async () => {
  const [me, { devices }, use] = await Promise.all([api("/auth/me"), api("/auth/devices"), api("/usage")]);
  const meter = document.createElement("progress");
  meter.max = use.limit;
  meter.value = use.requests;
  meter.setAttribute("aria-label", "Requests used this month");
  return [
    element("h2", "Devices"),
    ...devices.filter((d) => !d.revoked_at).map((d) => deviceCard(d, me.device_id)),
    element("h2", "Usage this month"),
    meter,
    element("p", use.requests + " of " + use.limit + " requests, " + use.tokens + " tokens", "meta"),
    element("h2", "Theme"),
    themeChoices(),
    element("h2", "Privacy"),
    element("p", PRIVACY, "meta"),
    element("h2", "About"),
    element("p", "Ibrahim, your private assistant.", "meta"),
  ];
}));

const bar = document.getElementById("bar");
const title = document.getElementById("title");
const TITLES = { openapprovals: "Approvals", openlists: "Tasks and reminders", openaccount: "Settings" };

function selectTab(name) {
  const talking = name === "openchat";
  chatLog.hidden = !talking;
  welcome.hidden = !talking || chatLog.children.length > 0 || Boolean(conversationId);
  composer.hidden = !talking || chat.hidden;
  categoryBox.hidden = !talking || !conversationId;
  title.textContent = TITLES[name] || chatTitle || "Ibrahim";
  panel.hidden = talking;
  signout.hidden = name !== "openaccount";
  if (!talking) { panel.replaceChildren(); statusLine.textContent = ""; scroller.scrollTop = 0; }
  for (const id of Object.keys(TITLES)) {
    document.getElementById(id).toggleAttribute("aria-current", id === name);
  }
  if (!welcome.hidden) loadToday();
  if (!talking || conversationId) keepBack();
}
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

retry.addEventListener("click", connect);
connect();
