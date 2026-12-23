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


def _contents(history):
    return [types.Content(role=_ROLE[m["role"]], parts=[types.Part(text=m["text"])])
            for m in history]


class _Chat:
    def __init__(self, history, system_instruction, tools):
        self.contents = _contents(history)
        self.system = system_instruction
        self.tools = [types.Tool(function_declarations=[
            types.FunctionDeclaration(name=t["name"], description=t["description"],
                                      parameters_json_schema=t["parameters"])
            for t in tools])]

    def send(self, results, timeout):
        from ai.provider import Call, Turn
        try:
            if results:
                self.contents.append(types.Content(role="user", parts=[
                    types.Part(function_response=types.FunctionResponse(
                        id=call.id, name=call.name, response=result))
                    for call, result in results]))
            r = _get_client().models.generate_content(
                model=MODEL,
                contents=self.contents,
                config=types.GenerateContentConfig(
                    system_instruction=self.system, tools=self.tools,
                    http_options=types.HttpOptions(timeout=int(timeout * 1000))),
            )
            content = r.candidates[0].content if r.candidates else None
            parts = (content.parts if content else None) or []
            if content:
                self.contents.append(content)  # unchanged: it carries Gemini's thought signature
            calls = [Call(p.function_call.id, p.function_call.name, dict(p.function_call.args or {}))
                     for p in parts if p.function_call]
            text = "".join(p.text for p in parts if p.text and not p.thought)
        except Exception as e:
            raise ProviderError(type(e).__name__) from e
        u = r.usage_metadata
        return Turn(text, calls, (u.total_token_count or 0) if u else 0)


def start_chat(history, system_instruction, tools):
    return _Chat(history, system_instruction, tools)


def generate_reply(history, system_instruction):
    """history: list of {"role": "user"|"assistant", "text": str}.
    Returns (reply_text, total_tokens)."""
    try:
        contents = _contents(history)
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
