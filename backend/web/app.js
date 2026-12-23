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
  signout.hidden = !signedIn;
  statusLine.textContent = signedIn ? "Signed in. Chat comes next." : "Please sign in.";
}

// One tab at a time: two refreshes with the same token would revoke this phone.
function web(path, options = {}) {
  return navigator.locks.request("ibrahim-session", () => fetch("/auth/web/" + path, {
    method: "POST", ...options, headers: { "X-Ibrahim": "web", ...options.headers },
  }));
}

async function resume() {
  const reply = await web("refresh");
  if (reply.status !== 401 && !reply.ok) throw new Error("not ready");
  accessToken = reply.ok ? (await reply.json()).access_token : null;
  show(reply.ok);
}

signin.addEventListener("submit", async (event) => {
  event.preventDefault();
  statusLine.textContent = "Signing in…";
  try {
    const config = await (await fetch("/auth/web/config")).json();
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
    if (!reply.ok) throw new Error("refused");
    accessToken = (await reply.json()).access_token;
    show(true);
  } catch {
    statusLine.textContent = "Sign-in did not work. Check your email and password.";
  }
});

signout.addEventListener("click", async () => {
  const reply = await web("logout").catch(() => null);
  if (reply && reply.ok) show(false);
  else statusLine.textContent = "Could not sign out. Try again.";
});

retry.addEventListener("click", connect);
connect();
