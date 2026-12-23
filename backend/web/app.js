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
    statusLine.textContent = "Ibrahim is awake. Sign-in is not built yet.";
  } catch {
    statusLine.textContent = navigator.onLine
      ? "Ibrahim did not answer. Try again in a moment."
      : "You are offline. Connect to the internet and try again.";
    retry.hidden = false;
  } finally {
    clearTimeout(slow);
  }
}

retry.addEventListener("click", connect);
connect();
