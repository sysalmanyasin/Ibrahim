import os
from collections import defaultdict
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from google import genai
from google.genai import types
from ibrahim_prompt import SYSTEM_INSTRUCTION

MODEL = os.environ.get("IBRAHIM_MODEL", "gemini-3.5-flash-lite")
MAX_TURNS = 10  # keep the last 10 messages per conversation

app = FastAPI()
client = genai.Client()  # reads GEMINI_API_KEY from the environment

# In-memory only. Lost on restart. Replaced by the database in Phase 2.
histories = defaultdict(list)


class ChatRequest(BaseModel):
    message: str
    conversation_id: str = Field(default="default", max_length=64)


@app.post("/chat")
def chat(req: ChatRequest):
    history = histories[req.conversation_id]
    history.append(
        types.Content(role="user", parts=[types.Part(text=req.message)])
    )
    try:
        r = client.models.generate_content(
            model=MODEL,
            contents=history,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION
            ),
        )
    except Exception:
        history.pop()  # drop the failed message
        raise HTTPException(status_code=502, detail="AI provider error")
    reply = r.text or ""
    history.append(
        types.Content(role="model", parts=[types.Part(text=reply)])
    )
    del history[:-MAX_TURNS]
    return {"reply": reply, "conversation_id": req.conversation_id}


@app.get("/health")
def health():
    return {"status": "ok"}
