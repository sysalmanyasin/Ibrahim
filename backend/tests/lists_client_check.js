const assert = require("node:assert");
const { when, approvalLines } = require("../web/format.js");

assert.strictEqual(when(null), "No date");
assert.match(when("2026-12-23T05:00:00+00:00"), /23 Dec.*10:00/); // Pakistan time

const lines = approvalLines({ summary: "Create a reminder", risk: "low",
  expires_at: "2026-12-24T05:00:00+00:00", payload: { text: "Call the supplier", note: null } });
assert.strictEqual(lines[0], "Create a reminder");
// Every detail that will be acted on is shown, so nothing is approved unseen.
assert.ok(lines.includes("text: Call the supplier"));
assert.ok(lines.some((l) => /low risk.*24 Dec/i.test(l)));

const tricky = approvalLines({ summary: "x", risk: "low", expires_at: null,
  payload: { note: "a\nlow risk. Expires never", remind_at: "2026-12-23T04:00:00Z" } });
assert.ok(tricky.every((l) => !l.includes("\n")));
assert.ok(tricky.some((l) => /remind at: 23 Dec.*09:00/.test(l)));
