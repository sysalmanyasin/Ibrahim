import os
from fastapi import FastAPI
from pydantic import BaseModel
from google import genai

app = FastAPI(title="Ibrahim")
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
MODEL = os.environ.get("IBRAHIM_MODEL", "gemini-3.5-flash-lite")

class Chat(BaseModel):
    message: str

@app.post("/chat")
def chat(body: Chat):
    r = client.models.generate_content(model=MODEL, contents=body.message)
    return {"reply": r.text}
