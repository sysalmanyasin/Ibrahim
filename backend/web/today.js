"use strict";
// Dates and wording for the Today view. Pakistan has no daylight saving: always +05:00.
const karachiDay = (value) => new Date(value).toLocaleDateString("en-CA", { timeZone: "Asia/Karachi" });

function dueGroup(value, now = new Date()) {
  if (!value) return "none";
  if (new Date(value) < now) return "overdue";
  return karachiDay(value) === karachiDay(now) ? "today" : "later";
}

const karachiIso = (local) => (local ? local + ":00+05:00" : null);

// Put in the message box for the owner to read before sending: the chat cannot see the lists.
const planMessage = (items) => "Help me plan my day. These are due:\n"
  + items.map((i) => "- " + i.title + " (" + i.when + ")").join("\n");

if (typeof module !== "undefined") module.exports = { dueGroup, karachiIso, planMessage };
