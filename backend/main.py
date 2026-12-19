from collections import defaultdict
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from ai.provider import generate_reply, ProviderError
from ibrahim_prompt import SYSTEM_INSTRUCTION

MAX_TURNS = 10  # keep the last 10 messages per conversation

app = FastAPI()

# In-memory only. Lost on restart. Replaced by the database in Phase 2.
histories = defaultdict(list)


class ChatRequest(BaseModel):
    message: str
    conversation_id: str = Field(default="default", max_length=64)


@app.post("/chat")
def chat(req: ChatRequest):
    history = histories[req.conversation_id]
    history.append({"role": "user", "text": req.message})
    try:
        reply = generate_reply(history, SYSTEM_INSTRUCTION)
    except ProviderError:
        history.pop()  # drop the failed message
        raise HTTPException(status_code=502, detail="AI provider error")
    history.append({"role": "model", "text": reply})
    del history[:-MAX_TURNS]
    return {"reply": reply, "conversation_id": req.conversation_id}


@app.get("/health")
def health():
    return {"status": "ok"}
