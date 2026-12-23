"use strict";
function when(value) {
  if (!value) return "No date";
  return new Date(value).toLocaleString("en-GB", { timeZone: "Asia/Karachi",
    day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

const oneLine = (text) => String(text).replace(/\s*[\r\n\u2028\u2029]+\s*/g, " / ");

function approvalLines(item) {
  const details = Object.entries(item.payload || {})
    .filter(([, v]) => v !== null && v !== "")
    .map(([k, v]) => {
      let text = typeof v === "object" ? JSON.stringify(v) : String(v);
      if (/^\d{4}-\d\d-\d\dT/.test(text)) text = when(text);
      return k.replace(/_/g, " ") + ": " + oneLine(text); // a value can never fake a new line
    });
  return [oneLine(item.summary), ...details, item.risk.charAt(0).toUpperCase() + item.risk.slice(1) + " risk. Expires " + when(item.expires_at)];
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
if (typeof module !== "undefined") module.exports = { when, approvalLines, plain };
