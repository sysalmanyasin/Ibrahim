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

const scroller = document.getElementById("scroll");
const welcome = document.getElementById("welcome");
// Nastaliq needs tall lines, so only mostly-Urdu text gets them.
const isUrdu = (text) => (text.match(/[\u0600-\u06FF]/g) || []).length > (text.match(/[A-Za-z]/g) || []).length;

let view = 0;
function newChat() {
  view++;
  conversationId = null;
  chatLog.replaceChildren();
  categoryBox.value = "";
  selectTab("openchat");
}

function addLine(text, who) {
  const line = document.createElement("p");
  line.textContent = text; // never innerHTML: replies are shown as plain text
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
  const mine = addLine(text, "me");
  box.value = "";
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
  if (asked !== view) { statusLine.textContent = ""; return; } // another chat is open now
  statusLine.textContent = result.error || "";
  if (result.error) {
    box.value = text; // keep what was typed
    fitBox();
    mine.remove(); // so a retry does not show it twice
    welcome.hidden = chatLog.children.length > 0;
    if (result.signedOut) show(false);
  } else {
    conversationId = result.conversationId;
    const answer = addLine(result.reply, "them"); // a long answer is read from its first line
    answer.scrollIntoView({ block: answer.offsetHeight > scroller.clientHeight ? "start" : "nearest" });
    refreshPending();
    if (result.approvals) await showProposals(result.approvals, asked);
    if (wide.matches) loadHistory().catch(failed);
  }
});

document.getElementById("newchat").addEventListener("click", newChat);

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
  const rows = await api("/conversations/" + item.id);
  newChat();
  conversationId = item.id;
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

function approvalCard(item) {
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
  node.append(name, element("p", meta, "meta"));
  if (extra) { const more = element("p", extra, "meta"); more.dir = "auto"; node.append(more); }
  return node;
}

let asked = 0;
async function openPanel(name, load) {
  const mine = ++asked;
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
  return approvals.length ? approvals.map(approvalCard)
    : [empty("Nothing is waiting for your approval.")];
}));

document.getElementById("openlists").addEventListener("click", () => openPanel("openlists", async () => {
  const [{ tasks }, { reminders }] = await Promise.all([api("/tasks"), api("/reminders")]);
  return [
    element("h2", "Tasks"),
    ...(tasks.length ? tasks.map((t) => entry(t.title, when(t.due_at), t.notes || "")) : [empty("No open tasks.")]),
    element("h2", "Reminders"),
    ...(reminders.length ? reminders.map((r) => entry(r.text, when(r.remind_at))) : [empty("No reminders.")]),
  ];
}));

const themeColor = document.querySelector('meta[name="theme-color"]');
const paint = () => { themeColor.content = getComputedStyle(document.body).backgroundColor; };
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
  title.hidden = !categoryBox.hidden;
  title.textContent = TITLES[name] || "Ibrahim";
  panel.hidden = talking;
  signout.hidden = name !== "openaccount";
  if (!talking) { panel.replaceChildren(); statusLine.textContent = ""; scroller.scrollTop = 0; }
  for (const id of Object.keys(TITLES)) {
    document.getElementById(id).toggleAttribute("aria-current", id === name);
  }
}
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

retry.addEventListener("click", connect);
connect();
