const assert = require("node:assert");
const { sendMessage } = require("../web/send.js");
const reply = (status, body = {}) => ({ status, ok: status < 300, json: async () => body });

async function run(answers) {
  const calls = [];
  let renewed = 0;
  const post = async (body) => { calls.push(body); const a = answers.shift(); if (a instanceof Error) throw a; return a; };
  const result = await sendMessage(post, async () => { renewed++; return true; }, "hi", "c1");
  return { result, calls, renewed };
}

(async () => {
  let t = await run([reply(200, { reply: "yo", conversation_id: "c1" })]);
  assert.deepStrictEqual(t.result, { reply: "yo", conversationId: "c1" });
  assert.deepStrictEqual(t.calls[0], { message: "hi", conversation_id: "c1" });
  t = await run([reply(200, { reply: "ok", conversation_id: "c1", approvals: ["a1"] })]);
  assert.deepStrictEqual(t.result.approvals, ["a1"]);
  t = await run([reply(401), reply(200, { reply: "yo", conversation_id: "c1" })]);
  assert.strictEqual(t.renewed, 1);
  assert.strictEqual(t.calls.length, 2);
  t = await run([reply(429, { detail: "Monthly limit reached" })]);
  assert.strictEqual(t.result.error, "Monthly limit reached");
  // A lost connection is never retried: the message may already have been acted on.
  t = await run([new Error("lost")]);
  assert.strictEqual(t.calls.length, 1);
  assert.match(t.result.error, /may or may not/);
})().catch((e) => { console.error(e); process.exit(1); });
