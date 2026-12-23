"use strict";
// Only these exact app files are ever stored. Everything else goes straight to the network.
const SHELL = ["/", "/web/app.css", "/web/app.js", "/web/send.js", "/web/format.js", "/web/today.js",
  "/web/fonts/inter.woff2", "/web/fonts/inter-ext.woff2", "/web/fonts/urdu.woff2", "/web/fonts/urdu-bold.woff2",
  "/web/brand/avatar.png", "/web/brand/logo-512.png"];

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin
      || !SHELL.includes(url.pathname) || url.search) return;
  event.respondWith((async () => {
    const cache = await caches.open("ibrahim-shell");
    try {
      const fresh = await fetch(event.request);
      if (fresh.ok) await cache.put(url.pathname, fresh.clone());
      return fresh;
    } catch (error) {
      const saved = await cache.match(url.pathname);
      if (saved) return saved;
      throw error;
    }
  })());
});
