const assert = require("node:assert");
const { dueGroup, planMessage, karachiIso } = require("../web/today.js");
const { plain } = require("../web/format.js");

const now = new Date("2026-12-23T09:00:00Z"); // 14:00 in Pakistan
assert.strictEqual(dueGroup(null, now), "none");
assert.strictEqual(dueGroup("2026-12-23T08:00:00Z", now), "overdue"); // earlier today
assert.strictEqual(dueGroup("2026-12-23T18:00:00Z", now), "today");   // 23:00 local
assert.strictEqual(dueGroup("2026-12-23T19:30:00Z", now), "later");   // 00:30 tomorrow local

assert.strictEqual(karachiIso("2026-12-24T09:30"), "2026-12-24T09:30:00+05:00");
assert.strictEqual(karachiIso(""), null);

const msg = planMessage([{ title: "Reconcile invoices", when: "21 Dec" }]);
assert.match(msg, /plan my day/i);
assert.match(msg, /- Reconcile invoices \(21 Dec\)/);

assert.strictEqual(plain("## Plan\n**Count** the `stock`"), "Plan\nCount the stock");
assert.strictEqual(plain("| Item | Qty |\n|---|---|\n| Panadol | 40 |"), "Item | Qty\nPanadol | 40");
// Things that only look like Markdown stay as they are.
assert.strictEqual(plain("2 * 3 * 4 and file_name_here"), "2 * 3 * 4 and file_name_here");
assert.strictEqual(plain("```\n**raw**\n```"), "```\n**raw**\n```");

// Short dates for list rows; approval cards keep the full date.
const { shortWhen } = require("../web/today.js");
assert.strictEqual(shortWhen(null, now), "");
assert.strictEqual(shortWhen("2026-12-23T18:00:00Z", now), "Today 23:00");
assert.strictEqual(shortWhen("2026-12-24T05:00:00Z", now), "Tomorrow 10:00");
assert.strictEqual(shortWhen("2026-12-28T05:00:00Z", now), "Mon 28 Dec, 10:00");
assert.strictEqual(shortWhen("2027-01-04T05:00:00Z", now), "4 Jan 2027, 10:00");
