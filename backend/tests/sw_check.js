const assert = require("node:assert");
const handlers = {};
global.self = { addEventListener: (n, f) => { handlers[n] = f; }, location: { origin: "https://x.test" } };
global.caches = { open: () => new Promise(() => {}) };  // never settles: only routing is tested
require("../web/sw.js");
const handled = (path, method = "GET", origin = "https://x.test") => {
  let yes = false;
  global.fetch = () => new Promise(() => {});
  handlers.fetch({ request: { url: origin + path, method }, respondWith: () => { yes = true; } });
  return yes;
};
assert.ok(handled("/") && handled("/web/app.js"));
// API replies and tokens must never pass through the cache.
for (const p of ["/chat", "/auth/web/refresh", "/auth/me", "/conversations", "/approvals", "/tasks", "/usage", "/health", "/web/other"])
  assert.ok(!handled(p), p);
assert.ok(!handled("/", "POST") && !handled("/web/app.js", "GET", "https://other.test"));
