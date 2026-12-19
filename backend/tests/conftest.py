"""Test setup: no network, no real database, no real AI provider."""
import os
import uuid

# Must be set before the backend modules are imported.
os.environ.setdefault("GEMINI_API_KEY", "test-key-not-real")
os.environ["IBRAHIM_TOKEN_SECRET"] = "t" * 48
os.environ.setdefault("SUPABASE_URL", "https://example.invalid")
os.environ.setdefault("SUPABASE_SECRET_KEY", "test-secret-not-real")

import pytest
from fastapi.testclient import TestClient


class FakeDB:
    """Just enough of db.py for the auth dependency: a devices table."""

    def __init__(self):
        self.devices = []
        self.audits = []

    def add_device(self, user_id, revoked=False):
        device_id = str(uuid.uuid4())
        self.devices.append({
            "id": device_id, "user_id": str(user_id),
            "revoked_at": "2026-01-01T00:00:00Z" if revoked else None,
        })
        return device_id

    def select(self, table, params):
        assert table == "devices", f"unexpected table {table}"
        rows = self.devices
        for key, cond in params.items():
            if key == "select":
                continue
            if cond.startswith("eq."):
                rows = [r for r in rows if r[key] == cond[3:]]
            elif cond == "is.null":
                rows = [r for r in rows if r[key] is None]
            else:
                raise AssertionError(f"unsupported filter {key}={cond}")
        return [dict(r) for r in rows]

    def audit(self, event_type, user_id=None, device_id=None, detail=None):
        self.audits.append((event_type, str(user_id) if user_id else None))


@pytest.fixture
def fake_db(monkeypatch):
    import db
    f = FakeDB()
    monkeypatch.setattr(db, "select", f.select)
    monkeypatch.setattr(db, "audit", f.audit)
    return f


@pytest.fixture
def client(fake_db, monkeypatch, tmp_path):
    import main
    import usage
    monkeypatch.setattr(usage, "PATH", str(tmp_path / "usage.json"))
    monkeypatch.setattr(
        main, "generate_reply", lambda history, system: ("hello owner", 7)
    )
    main.histories.clear()
    return TestClient(main.app)


@pytest.fixture
def owner_token(fake_db):
    """A valid access token for a live (non-revoked) device."""
    import auth
    user_id = str(uuid.uuid4())
    device_id = fake_db.add_device(user_id)
    return auth._issue_access(user_id, device_id), user_id, device_id
