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
  return [oneLine(item.summary), ...details, item.risk + " risk. Expires " + when(item.expires_at)];
}
if (typeof module !== "undefined") module.exports = { when, approvalLines };
