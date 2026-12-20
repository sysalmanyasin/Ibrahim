"""One door to the AI. Everything else calls generate_reply and nothing more.

IBRAHIM_PROVIDER picks the vendor (default "gemini"). Each vendor lives in its
own module behind the same function, and is imported only when chosen, so a
missing key or library for an unused vendor never matters.
history is a list of {"role": "user"|"assistant", "text": str}; each adapter
translates roles into its vendor's format. Returns (reply_text, total_tokens).
"""
import importlib
import os

from ai.errors import ProviderError

KNOWN = ("gemini",)  # add "anthropic" in step 1.4c, only when the owner decides


def provider_name():
    return os.environ.get("IBRAHIM_PROVIDER", "gemini").strip().lower()


def generate_reply(history, system_instruction):
    name = provider_name()
    if name not in KNOWN:
        raise ProviderError("unknown_provider")
    adapter = importlib.import_module(f"ai.{name}")
    return adapter.generate_reply(history, system_instruction)
