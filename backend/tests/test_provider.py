"""Step 1.4b: the AI provider adapter is provider-neutral."""
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

from ai import gemini, provider
from ai.errors import ProviderError

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _fake_client(text="hi", tokens=11, raises=None):
    seen = {}

    def generate_content(model, contents, config):
        seen.update(model=model, contents=contents, config=config)
        if raises:
            raise raises
        return SimpleNamespace(text=text, usage_metadata=SimpleNamespace(total_token_count=tokens))

    return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)), seen


HISTORY = [
    {"role": "user", "text": "salaam"},
    {"role": "assistant", "text": "wa alaikum salaam"},
    {"role": "user", "text": "how are you"},
]


def test_default_provider_is_gemini(monkeypatch):
    monkeypatch.delenv("IBRAHIM_PROVIDER", raising=False)
    assert provider.provider_name() == "gemini"


def test_unknown_provider_is_refused(monkeypatch):
    monkeypatch.setenv("IBRAHIM_PROVIDER", "mystery")
    with pytest.raises(ProviderError) as e:
        provider.generate_reply(HISTORY, "system")
    assert str(e.value) == "unknown_provider"


def test_generate_reply_goes_to_the_chosen_provider(monkeypatch):
    monkeypatch.setenv("IBRAHIM_PROVIDER", "gemini")
    monkeypatch.setattr(gemini, "generate_reply", lambda h, s: ("from gemini", 5))
    assert provider.generate_reply(HISTORY, "system") == ("from gemini", 5)


def test_gemini_adapter_translates_assistant_to_model(monkeypatch):
    client, seen = _fake_client()
    monkeypatch.setattr(gemini, "_client", client)
    reply, tokens = gemini.generate_reply(HISTORY, "be kind")
    assert (reply, tokens) == ("hi", 11)
    assert [c.role for c in seen["contents"]] == ["user", "model", "user"]
    assert seen["contents"][1].parts[0].text == "wa alaikum salaam"
    assert seen["config"].system_instruction == "be kind"


def test_gemini_adapter_does_not_change_the_callers_history(monkeypatch):
    client, _ = _fake_client()
    monkeypatch.setattr(gemini, "_client", client)
    before = [dict(m) for m in HISTORY]
    gemini.generate_reply(HISTORY, "s")
    assert HISTORY == before


def test_gemini_errors_expose_only_the_type_name(monkeypatch):
    client, _ = _fake_client(raises=RuntimeError("api key abc123 is bad"))
    monkeypatch.setattr(gemini, "_client", client)
    with pytest.raises(ProviderError) as e:
        gemini.generate_reply(HISTORY, "s")
    assert str(e.value) == "RuntimeError" and "abc123" not in str(e.value)


def test_missing_text_and_usage_are_handled(monkeypatch):
    def generate_content(model, contents, config):
        return SimpleNamespace(text=None, usage_metadata=None)
    monkeypatch.setattr(gemini, "_client", SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    assert gemini.generate_reply(HISTORY, "s") == ("", 0)


def _run_clean(code, **env):
    clean = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY" and k != "GOOGLE_API_KEY"}
    clean.update(env)
    return subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {BACKEND!r}); {code}"],
                          capture_output=True, text=True, env=clean)


def test_importing_the_adapter_needs_no_api_key():
    r = _run_clean("import ai.provider, ai.gemini")
    assert r.returncode == 0, r.stderr


def test_missing_key_fails_only_when_gemini_is_used():
    code = ("from ai import provider\n"
            "from ai.errors import ProviderError\n"
            "try:\n"
            "    provider.generate_reply([{'role':'user','text':'x'}], 's')\n"
            "except ProviderError as e:\n"
            "    print('refused:', e)\n")
    r = _run_clean(code)
    assert r.returncode == 0, r.stderr
    assert "refused:" in r.stdout


def test_unused_provider_key_is_not_needed_at_startup():
    r = _run_clean("import main", IBRAHIM_PROVIDER="mystery",
                   IBRAHIM_TOKEN_SECRET="t" * 48, SUPABASE_URL="https://example.invalid",
                   SUPABASE_SECRET_KEY="x")
    assert r.returncode == 0, r.stderr
