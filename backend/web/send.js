"use strict";
// post(body) sends to /chat; renew() gets a fresh access token.
async function sendMessage(post, renew, message, conversationId) {
  const body = { message };
  if (conversationId) body.conversation_id = conversationId;
  try {
    let response = await post(body);
    // 401 means it was refused before anything ran, so sending again is safe.
    if (response.status === 401 && await renew()) response = await post(body);
    const data = await response.json().catch(() => ({}));
    if (response.ok) {
      const done = { reply: data.reply, conversationId: data.conversation_id };
      if (data.approvals?.length) done.approvals = data.approvals;
      return done;
    }
    const detail = typeof data.detail === "string" ? data.detail : "Something went wrong";
    return { error: detail, signedOut: response.status === 401 };
  } catch {
    return { error: "The connection dropped. Your message may or may not have arrived." };
  }
}
if (typeof module !== "undefined") module.exports = { sendMessage };
