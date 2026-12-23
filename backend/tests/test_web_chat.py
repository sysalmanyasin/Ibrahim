import os
import shutil
import subprocess

import pytest


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_sending_a_message_in_the_browser_code():
    script = os.path.join(os.path.dirname(__file__), "chat_client_check.js")
    done = subprocess.run(["node", script], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_dates_and_approval_text_in_the_browser_code():
    script = os.path.join(os.path.dirname(__file__), "lists_client_check.js")
    done = subprocess.run(["node", script], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr


def test_privacy_note_matches_the_paid_gemini_tier():
    """Owner confirmed on 23 Dec 2026 that the key in use is paid (Tier 1)."""
    source = open(os.path.join(os.path.dirname(__file__), "..", "web", "app.js"), encoding="utf-8").read()
    note = source[source.index("const PRIVACY"):source.index("document.getElementById(\"openaccount\")")]
    assert "free tier" not in note
    for fact in ("paid", "not to improve", "55 days", "patient"):
        assert fact in note


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_today_view_logic():
    script = os.path.join(os.path.dirname(__file__), "today_client_check.js")
    done = subprocess.run(["node", script], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
