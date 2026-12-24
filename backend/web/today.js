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

// A list row only needs enough to tell the day. Approval cards keep the full date.
function shortWhen(value, now = new Date()) {
  if (!value) return "";
  const date = new Date(value);
  const zone = { timeZone: "Asia/Karachi" };
  const time = date.toLocaleTimeString("en-GB", { ...zone, hour: "2-digit", minute: "2-digit" });
  const day = karachiDay(date);
  if (day === karachiDay(now)) return "Today " + time;
  if (day === karachiDay(now.getTime() + 86400000)) return "Tomorrow " + time;
  const part = (options) => date.toLocaleDateString("en-GB", { ...zone, ...options });
  const sameYear = day.slice(0, 4) === karachiDay(now).slice(0, 4);
  const text = sameYear ? part({ weekday: "short" }) + " " + part({ day: "numeric", month: "short" })
    : part({ day: "numeric", month: "short", year: "numeric" });
  return text + ", " + time;
}

if (typeof module !== "undefined") module.exports = { dueGroup, karachiIso, planMessage, shortWhen };
