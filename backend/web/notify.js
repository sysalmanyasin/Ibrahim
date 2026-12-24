"use strict";
// Turns notifications on for this phone, then sends a test one. Uses api() from app.js.
document.getElementById("notify").addEventListener("click", async () => {
  openDrawer(false);
  const say = (text) => { statusLine.textContent = text; };
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    return say("This browser cannot show notifications.");
  }
  try {
    if (await Notification.requestPermission() !== "granted") {
      return say("Notifications are blocked. Allow them for Ibrahim in the phone’s settings.");
    }
    say("Turning on notifications…");
    const { key } = await api("/push/key");
    const bytes = Uint8Array.from(atob(key.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
    const { pushManager } = await navigator.serviceWorker.ready;
    const subscribe = () => pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes });
    // A subscription made with an older server key is refused: drop it and start again.
    const subscription = await subscribe().catch(async () => {
      await (await pushManager.getSubscription())?.unsubscribe();
      return subscribe();
    });
    const { endpoint, keys } = subscription.toJSON();
    await api("/push/subscribe", { method: "POST", body: JSON.stringify({ endpoint, ...keys }) });
    await api("/push/test", { method: "POST" });
    say("Test notification sent.");
  } catch (error) {
    say(error.answered ? error.message : "Could not turn on notifications. Try again.");
  }
});
