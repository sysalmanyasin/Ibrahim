"use strict";
function when(value) {
  if (!value) return "No date";
  return new Date(value).toLocaleString("en-GB", { timeZone: "Asia/Karachi",
    day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function approvalLines(item) {
  const details = Object.entries(item.payload || {})
    .filter(([, v]) => v !== null && v !== "")
    .map(([k, v]) => k.replace(/_/g, " ") + ": " + (typeof v === "object" ? JSON.stringify(v) : v));
  return [item.summary, ...details, item.risk + " risk. Expires " + when(item.expires_at)];
}
if (typeof module !== "undefined") module.exports = { when, approvalLines };
