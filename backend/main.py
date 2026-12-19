import hashlib
import logging
import os
import time
from collections import defaultdict
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field
from ai.provider import generate_reply, ProviderError
from ibrahim_prompt import SYSTEM_INSTRUCTION
import usage
import auth

MAX_TURNS = 10  # keep the last 10 messages per conversation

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

app = FastAPI()
app.include_router(auth.router)

# In-memory only. Lost on restart. Replaced by the database in Phase 2.
histories = defaultdict(list)


class ChatRequest(BaseModel):
    message: str
    conversation_id: str = Field(default="default", max_length=64)


def _cid(conversation_id):
    return hashlib.sha256(conversation_id.encode()).hexdigest()[:8]


@app.post("/chat")
def chat(req: ChatRequest, owner=Depends(auth.require_owner)):
    cid = _cid(req.conversation_id)
    if not usage.allowed():
        log.info("chat blocked=monthly_limit conv=%s", cid)
        raise HTTPException(status_code=429, detail="Monthly limit reached")
    history = histories[req.conversation_id]
    history.append({"role": "user", "text": req.message})
    start = time.time()
    try:
        reply, tokens = generate_reply(history, SYSTEM_INSTRUCTION)
    except ProviderError as e:
        history.pop()  # drop the failed message
        log.info("chat status=provider_error conv=%s err=%s", cid, e)
        raise HTTPException(status_code=502, detail="AI provider error")
    history.append({"role": "model", "text": reply})
    del history[:-MAX_TURNS]
    d = usage.record(tokens)
    log.info(
        "chat status=ok conv=%s tokens=%s ms=%d month_requests=%d/%d",
        cid, tokens, int((time.time() - start) * 1000),
        d["requests"], usage.LIMIT,
    )
    return {"reply": reply, "conversation_id": req.conversation_id}


@app.get("/health")
def health():
    return {"status": "ok"}
