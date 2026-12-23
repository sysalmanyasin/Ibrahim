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
  signout.hidden = true;
  tabs.hidden = !signedIn;
  openAccount.hidden = !signedIn;
  chat.hidden = !signedIn;
  if (!signedIn) newChat();
  statusLine.textContent = signedIn ? "" : "Please sign in.";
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

let view = 0;
function newChat() {
  view++;
  conversationId = null;
  chatLog.replaceChildren();
  categoryBox.hidden = true;
  selectTab("openchat");
}

function addLine(text, who) {
  const line = document.createElement("p");
  line.textContent = text; // never innerHTML: replies are shown as plain text
  line.className = who;
  line.dir = "auto"; // Urdu reads right to left
  chatLog.append(line);
  line.scrollIntoView({ block: "nearest" });
  return line;
}

composer.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = box.value.trim();
  if (!text || send.disabled) return;
  send.disabled = true;
  const asked = view;
  const mine = addLine(text, "me");
  box.value = "";
  statusLine.textContent = "Ibrahim is thinking…";
  const post = (body) => fetch("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + accessToken },
    body: JSON.stringify(body),
  });
  const again = () => renew().catch(() => false);
  const result = await sendMessage(post, again, text, conversationId);
  send.disabled = false;
  if (asked !== view) { statusLine.textContent = ""; return; } // another chat is open now
  statusLine.textContent = result.error || "";
  if (result.error) {
    box.value = text; // keep what was typed
    mine.remove(); // so a retry does not show it twice
    if (result.signedOut) show(false);
  } else {
    conversationId = result.conversationId;
    addLine(result.reply, "them");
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

const failed = () => { statusLine.textContent = "Could not load history. Try again."; };

async function openChat(item) {
  const rows = await api("/conversations/" + item.id);
  newChat();
  conversationId = item.id;
  categoryBox.value = item.category || "";
  categoryBox.hidden = false;
  rows.forEach((m) => addLine(m.content, m.role === "user" ? "me" : "them"));
}

let latest = 0; // ignore a slow, older search that answers late
async function loadHistory() {
  const mine = ++latest;
  const query = new URLSearchParams({ q: search.value });
  if (filter.value) query.set("category", filter.value);
  const items = await api("/conversations?" + query);
  if (mine !== latest) return;
  results.replaceChildren(...items.map((item) => {
    const row = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = (item.title || "Untitled chat") + " · " + (item.category || "Unsorted")
      + " · " + new Date(item.updated_at).toLocaleDateString("en-GB", { timeZone: "Asia/Karachi" });
    button.addEventListener("click", () => openChat(item).catch(failed));
    row.append(button);
    return row;
  }));
  statusLine.textContent = items.length ? "" : "No conversations found.";
}

document.getElementById("openhistory").addEventListener("click", () => {
  selectTab("openhistory");
  loadHistory().catch(failed);
});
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

function approvalCard(item) {
  const card = element("div", approvalLines(item).join("\n") + "\n", "card");
  for (const [word, path] of [["Reject", "reject"], ["Approve", "approve"]]) {
    const button = element("button", word);
    button.type = "button";
    button.addEventListener("click", async () => {
      card.querySelectorAll("button").forEach((b) => { b.disabled = true; }); // no double taps
      try {
        const result = await api("/approvals/" + item.id + "/" + path, { method: "POST" });
        card.replaceChildren(element("p", item.summary + "\nResult: " + result.status));
      } catch (error) {
        // Not re-enabled: reopen the screen to see where it stands.
        card.append(element("p", (error.answered ? "Not done: " + error.message : "No confirmation")
          + ". Tap Approvals again to check."));
      }
    });
    card.append(button);
  }
  return card;
}

let asked = 0;
async function openPanel(load) {
  const mine = ++asked;
  panel.hidden = false;
  historyPanel.hidden = true;
  panel.replaceChildren(element("p", "Loading…"));
  try {
    const nodes = await load();
    if (mine === asked) panel.replaceChildren(...nodes);
  } catch {
    if (mine === asked) panel.replaceChildren(element("p", "Could not load. Try again."));
  }
}

document.getElementById("openapprovals").addEventListener("click", () => openPanel(async () => {
  const { approvals } = await api("/approvals");
  return approvals.length ? approvals.map(approvalCard)
    : [element("p", "Nothing is waiting for your approval.")];
}));

document.getElementById("openlists").addEventListener("click", () => openPanel(async () => {
  const [{ tasks }, { reminders }] = await Promise.all([api("/tasks"), api("/reminders")]);
  return [
    element("h2", "Tasks"),
    ...(tasks.length ? tasks.map((t) => element("p",
      t.title + "\n" + when(t.due_at) + (t.notes ? "\n" + t.notes : ""), "card")) : [element("p", "No open tasks.")]),
    element("h2", "Reminders"),
    ...(reminders.length ? reminders.map((r) => element("p",
      r.text + "\n" + when(r.remind_at), "card")) : [element("p", "No reminders.")]),
  ];
}));

function applyTheme(name) {
  if (name === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = name;
  try { localStorage.setItem("theme", name); } catch { /* storage blocked */ }
}
let theme = "system";
try { theme = localStorage.getItem("theme") || "system"; } catch { /* storage blocked */ }
applyTheme(theme);

function actionButton(label, action) {
  const button = element("button", label);
  button.type = "button";
  button.addEventListener("click", action);
  return button;
}

function deviceCard(device, current) {
  const mine = device.id === current;
  const card = element("div", device.device_name + (mine ? " (this phone)" : "")
    + "\nLast used " + when(device.last_seen_at || device.registered_at) + "\n", "card");
  if (mine) return card; // this phone is removed with "Sign out this phone"
  let armed = false;
  const button = actionButton("Remove", async () => {
    if (!armed) { armed = true; button.textContent = "Tap again to remove"; return; }
    button.disabled = true;
    try {
      await api("/auth/devices/" + device.id + "/revoke", { method: "POST" });
      card.replaceChildren(element("p", "Removed."));
    } catch {
      card.append(element("p", "Not confirmed. Open Account again to check."));
    }
  });
  card.append(button);
  return card;
}

const PRIVACY = "Your chats are saved in your own Supabase database and sent to Google's Gemini to get replies. "
  + "If your Gemini key is on the free tier, Google may use them to improve its products and human reviewers may read them, "
  + "so do not type sensitive or confidential information. "
  + "This app keeps a locked sign-in cookie and your theme choice on this phone.";

document.getElementById("openaccount").addEventListener("click", () => openPanel(async () => {
  const [me, { devices }, use] = await Promise.all([api("/auth/me"), api("/auth/devices"), api("/usage")]);
  return [
    element("h2", "Devices"),
    ...devices.filter((d) => !d.revoked_at).map((d) => deviceCard(d, me.device_id)),
    element("h2", "Usage this month"),
    element("p", use.requests + " of " + use.limit + " requests, " + use.tokens + " tokens"),
    element("h2", "Theme"),
    ...["system", "light", "dark"].map((t) => actionButton(t[0].toUpperCase() + t.slice(1), () => applyTheme(t))),
    element("h2", "Privacy"),
    element("p", PRIVACY),
    element("h2", "About"),
    element("p", "Ibrahim, your private assistant. Phone web app, Phase 4."),
  ];
}));

const tabs = document.getElementById("tabs");
const openAccount = document.getElementById("openaccount");

function selectTab(name) {
  const talking = name === "openchat";
  for (const node of [chatLog, composer, document.getElementById("newchat")]) node.hidden = !talking;
  categoryBox.hidden = !talking || !conversationId;
  historyPanel.hidden = name !== "openhistory";
  panel.hidden = talking || name === "openhistory";
  signout.hidden = name !== "openaccount";
  if (!panel.hidden) panel.replaceChildren();
  for (const button of tabs.children) button.toggleAttribute("aria-current", button.id === name);
}
// Capture phase: the tab switches first, then that screen loads its content.
for (const id of ["openchat", "openhistory", "openapprovals", "openlists", "openaccount"]) {
  document.getElementById(id).addEventListener("click", () => selectTab(id), true);
}
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

retry.addEventListener("click", connect);
connect();
