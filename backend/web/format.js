"use strict";
function when(value) {
  if (!value) return "No date";
  return new Date(value).toLocaleString("en-GB", { timeZone: "Asia/Karachi",
    weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

// A value can never fake a new line, or hide text behind an invisible direction override.
const oneLine = (text) => String(text)
  .replace(/\s*[\r\n\u2028\u2029]+\s*/g, " / ")
  .replace(/[\u202A-\u202E\u2066-\u2069]/g, (c) => "[U+" + c.charCodeAt(0).toString(16).toUpperCase() + "]");

// Only these fields are times. Everything else is shown exactly as written.
const TIMES = ["due_at", "remind_at"];

function fields(values) {
  return Object.entries(values || {})
    .filter(([k, v]) => !k.endsWith("_id") && v !== null && v !== "")
    .map(([k, v]) => {
      const text = TIMES.includes(k) ? when(v) + " (Karachi)"
        : typeof v === "object" ? JSON.stringify(v) : String(v);
      return k.replace(/_/g, " ") + ": " + oneLine(text);
    });
}

const HEADLINES = {
  "task.create": (p) => "Create a task: " + p.title,
  "reminder.create": (p) => "Create a reminder: " + p.text,
  "task.complete": (p, t) => "Mark this task as done: " + t.title,
  "reminder.cancel": (p, t) => "Cancel this reminder: " + t.text,
};
const NEEDS_TARGET = ["task.complete", "reminder.cancel"];

// Never offer to approve something whose name cannot be shown.
function canApprove(item) {
  return !NEEDS_TARGET.includes(item.action_type) || Boolean(item.target);
}

function headline(item) {
  if (!canApprove(item)) return "This task or reminder could not be found. Please reject it.";
  const make = HEADLINES[item.action_type];
  return oneLine(make ? make(item.payload, item.target) : item.summary);
}

function approvalLines(item) {
  return [headline(item), ...fields(item.payload), ...fields(item.target),
    item.risk.charAt(0).toUpperCase() + item.risk.slice(1) + " risk. Expires " + when(item.expires_at) + " (Karachi)"];
}
// Replies are shown as text, so drop the Markdown marks the model sometimes adds anyway.
function plain(text) {
  if (text.includes("```")) return text; // code keeps every character
  return text
    .replace(/^\s*\|?[ \t:|-]*-{3,}[ \t:|-]*\r?\n/gm, "") // table divider rows
    .replace(/^\|[ \t]*(.*?)[ \t]*\|[ \t]*$/gm, "$1")
    .replace(/^#{1,6}[ \t]+/gm, "")
    .replace(/\*\*(?=\S)([^\n]*?\S)\*\*/g, "$1")
    .replace(/`([^`\n]+)`/g, "$1");
}
if (typeof module !== "undefined") module.exports = { when, approvalLines, canApprove, headline, plain };
