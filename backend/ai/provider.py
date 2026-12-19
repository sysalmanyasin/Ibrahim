import os
from google import genai
from google.genai import types

MODEL = os.environ.get("IBRAHIM_MODEL", "gemini-3.5-flash-lite")

_client = genai.Client()  # reads GEMINI_API_KEY from the environment


class ProviderError(Exception):
    pass


def generate_reply(history, system_instruction):
    """history: list of {"role": "user"|"model", "text": str}"""
    contents = [
        types.Content(role=m["role"], parts=[types.Part(text=m["text"])])
        for m in history
    ]
    try:
        r = _client.models.generate_content(
            model=MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction
            ),
        )
    except Exception as e:
        raise ProviderError(type(e).__name__) from e
    return r.text or ""
