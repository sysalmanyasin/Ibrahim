import hashlib
import logging
import os
import time
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from typing import Literal
from pydantic import BaseModel, Field
from ai.provider import generate_reply, ProviderError
from ibrahim_prompt import SYSTEM_INSTRUCTION
import usage
import auth
import approvals
import conversations
import db
import history as chat_history
import icons
import httpguard
import policy
import reminders
import tasks
import web_auth

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.join(LOG_DIR, "requests.log")),
    ],
)
log = logging.getLogger("ibrahim")

policy.configure()  # read the owner's policy settings once, at startup
tasks.register_actions()
reminders.register_actions()

app = FastAPI()
httpguard.install(app, httpguard.origins_from_env())
app.include_router(auth.router)
app.include_router(web_auth.router)
app.include_router(chat_history.router)
app.include_router(approvals.router)
app.include_router(tasks.router)
app.include_router(reminders.router)

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")


@app.get("/")
def home():
    return FileResponse(os.path.join(WEB_DIR, "index.html"))


class ChatRequest(BaseModel):
    message: str
    # Omit to start a new conversation; otherwise the UUID returned earlier.
    conversation_id: str | None = Field(default=None, max_length=64)


def _cid(conversation_id):
    return hashlib.sha256(conversation_id.encode()).hexdigest()[:8]


def _audit(owner, event_type, detail):
    """Record a chat action. Ids and reasons only, never message or reply text.

    An audit problem must never break a chat, so every error is swallowed here.
    """
    try:
        db.audit(event_type, user_id=owner["user_id"],
                 device_id=owner["device_id"], detail=detail)
    except Exception:
        log.warning("audit write failed type=%s", event_type)


@app.post("/chat")
def chat(req: ChatRequest, background: BackgroundTasks,
         owner=Depends(auth.require_owner)):
    user_id = owner["user_id"]
    conversation_id = None
    if req.conversation_id is not None:
        try:
            conversation_id = conversations.parse_id(req.conversation_id)
        except ValueError:
            raise HTTPException(status_code=422, detail="conversation_id must be a UUID")
        if not conversations.owns(user_id, conversation_id):
            _audit(owner, "chat_denied", {"reason": "conversation_not_found"})
            # Same answer for "does not exist" and "belongs to someone else".
            raise HTTPException(status_code=404, detail="Conversation not found")
    cid = _cid(conversation_id or "new")
    if not usage.allowed(user_id):
        log.info("chat blocked=monthly_limit conv=%s", cid)
        _audit(owner, "chat_denied", {"reason": "monthly_limit"})
        raise HTTPException(status_code=429, detail="Monthly limit reached")
    history = conversations.recent_history(conversation_id) if conversation_id else []
    history.append({"role": "user", "text": req.message})
    start = time.time()
    try:
        reply, tokens = generate_reply(history, SYSTEM_INSTRUCTION)
    except ProviderError as e:
        log.info("chat status=provider_error conv=%s err=%s", cid, e)
        _audit(owner, "chat_error", {"reason": "provider_error"})
        raise HTTPException(status_code=502, detail="AI provider error")
    try:
        d = usage.record(user_id, tokens)  # the model call is paid for even if saving fails
    except Exception:
        # The answer already exists and was paid for: still deliver it, and leave a trace.
        d = None
        log.warning("usage record failed conv=%s", cid)
        _audit(owner, "usage_record_failed", {})
    is_new = conversation_id is None
    if is_new:
        conversation_id = conversations.create(user_id)
    conversations.save_exchange(user_id, conversation_id, req.message, reply)
    if is_new:
        background.add_task(chat_history.label, user_id, conversation_id, req.message)
    _audit(owner, "chat_ok", {
        "conversation_id": conversation_id, "new_conversation": is_new,
        "tokens": tokens,
    })
    log.info(
        "chat status=ok conv=%s tokens=%s ms=%d month_requests=%s/%d",
        _cid(conversation_id), tokens, int((time.time() - start) * 1000),
        d["requests"] if d else "?", usage.LIMIT,
    )
    return {"reply": reply, "conversation_id": conversation_id}


@app.get("/sw.js")
def service_worker():
    # Served from the root so its scope covers the whole app.
    return FileResponse(os.path.join(WEB_DIR, "sw.js"), media_type="text/javascript")


@app.get("/icons/{size}.png")
def icon(size: Literal["192", "512"]):
    return Response(icons.png(int(size)), media_type="image/png")


@app.get("/usage")
def usage_summary(owner=Depends(auth.require_owner)):
    return usage.summary(owner["user_id"])


@app.get("/health")
def health():
    return {"status": "ok"}
