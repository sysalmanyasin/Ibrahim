"""Gemini adapter. The only place that knows Gemini's roles and request objects."""
import os

from google import genai
from google.genai import types

from ai.errors import ProviderError

MODEL = os.environ.get("IBRAHIM_MODEL", "gemini-3.5-flash-lite")

_client = None  # made on first use, so a missing key never breaks startup

_ROLE = {"user": "user", "assistant": "model"}  # Gemini calls assistant turns "model"


def _get_client():
    global _client
    if _client is None:
        _client = genai.Client()  # reads GEMINI_API_KEY from the environment
    return _client


def generate_reply(history, system_instruction):
    """history: list of {"role": "user"|"assistant", "text": str}.
    Returns (reply_text, total_tokens)."""
    try:
        contents = [
            types.Content(role=_ROLE[m["role"]], parts=[types.Part(text=m["text"])])
            for m in history
        ]
        r = _get_client().models.generate_content(
            model=MODEL,
            contents=contents,
            config=types.GenerateContentConfig(system_instruction=system_instruction),
        )
    except Exception as e:
        raise ProviderError(type(e).__name__) from e
    u = r.usage_metadata
    tokens = (u.total_token_count or 0) if u else 0
    return (r.text or ""), tokens
