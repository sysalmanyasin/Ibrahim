import os
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from google import genai
from google.genai import types
from ibrahim_prompt import SYSTEM_INSTRUCTION

MODEL = os.environ.get("IBRAHIM_MODEL", "gemini-3.5-flash-lite")

app = FastAPI()
client = genai.Client()  # reads GEMINI_API_KEY from the environment


class ChatRequest(BaseModel):
    message: str


@app.post("/chat")
def chat(req: ChatRequest):
    try:
        r = client.models.generate_content(
            model=MODEL,
            contents=req.message,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION
            ),
        )
    except Exception:
        raise HTTPException(status_code=502, detail="AI provider error")
    return {"reply": r.text}


@app.get("/health")
def health():
    return {"status": "ok"}
