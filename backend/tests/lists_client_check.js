const assert = require("node:assert");
const { when, approvalLines, canApprove } = require("../web/format.js");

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
assert.ok(tricky.some((l) => /remind at: .*23 Dec 2026.*09:00/.test(l)));

// Phase 5: a card names the thing, never an ID, and hides nothing.
const base = { summary: "raw 3f2a", risk: "moderate", expires_at: "2026-12-24T05:00:00+00:00" };
const made = approvalLines({ ...base, action_type: "task.create",
  payload: { title: "2026-12-25T10:00 pay supplier", due_at: "2028-12-24T10:00:00+05:00" } });
assert.strictEqual(made[0], "Create a task: 2026-12-25T10:00 pay supplier"); // text is never read as a date
assert.ok(made.includes("title: 2026-12-25T10:00 pay supplier"));
assert.ok(made.some((l) => /^due at: .*24 Dec 2028.*10:00.*Karachi/.test(l))); // year and zone shown
assert.ok(made.every((l) => !l.includes("raw 3f2a")));

const done = approvalLines({ ...base, action_type: "task.complete", payload: { task_id: "3f2a" },
  target: { title: "Call the bank", due_at: null } });
assert.strictEqual(done[0], "Mark this task as done: Call the bank");
assert.ok(done.every((l) => !l.includes("3f2a")));

const cancel = approvalLines({ ...base, action_type: "reminder.cancel", payload: { reminder_id: "3f2a" },
  target: { text: "Pay rent", remind_at: "2026-12-31T05:00:00+00:00" } });
assert.strictEqual(cancel[0], "Cancel this reminder: Pay rent");
assert.ok(cancel.some((l) => /31 Dec 2026.*10:00/.test(l)));

const lost = { ...base, action_type: "task.complete", payload: { task_id: "3f2a" }, target: null };
assert.ok(approvalLines(lost)[0].includes("could not be found"));
assert.strictEqual(canApprove(lost), false);
assert.strictEqual(canApprove({ action_type: "task.create", payload: { title: "a" } }), true);

// Invisible direction overrides would let text read differently from what is saved.
const flipped = approvalLines({ ...base, action_type: "task.create", payload: { title: "pay \u202E001" } });
assert.ok(flipped.every((l) => !l.includes("\u202E")) && flipped[0].includes("[U+202E]"));
