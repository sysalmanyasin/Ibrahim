"""Test setup: no network, no real database, no real AI provider."""
import os
import uuid

# Must be set before the backend modules are imported.
os.environ.setdefault("GEMINI_API_KEY", "test-key-not-real")
os.environ["IBRAHIM_TOKEN_SECRET"] = "t" * 48
os.environ.setdefault("SUPABASE_URL", "https://example.invalid")
os.environ.setdefault("SUPABASE_SECRET_KEY", "test-secret-not-real")

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient


class FakeDB:
    """Just enough of db.py for the backend: devices, conversations, messages."""

    def __init__(self):
        self.users = []
        self.devices = []
        self.conversations = []
        self.messages = []
        self.approvals = []
        self.tasks = []
        self.reminders = []
        self.usage_monthly = []
        self._clock = 0
        self.audits = []
        self.audit_rows = []
        self._next_message_id = 1

    def _table(self, name):
        tables = {"users": self.users, "devices": self.devices, "conversations": self.conversations,
                  "messages": self.messages, "approvals": self.approvals,
                  "tasks": self.tasks, "reminders": self.reminders,
                  "usage_monthly": self.usage_monthly}
        assert name in tables, f"unexpected table {name}"
        return tables[name]

    @staticmethod
    def _matches(row, filters):
        for key, cond in filters.items():
            if cond == "eq.false":
                if row.get(key):
                    return False
            elif cond.startswith("eq."):
                if str(row.get(key)) != cond[3:]:
                    return False
            elif cond.startswith("in.("):
                if str(row.get(key)) not in cond[4:-1].split(","):
                    return False
            elif cond.startswith("ilike.*"):
                if cond[7:-1].replace("\\", "").lower() not in str(row.get(key)).lower():
                    return False
            elif cond == "is.null":
                if row.get(key) is not None:
                    return False
            else:
                raise AssertionError(f"unsupported filter {key}={cond}")
        return True

    # --- test helpers -----------------------------------------------------
    def add_user(self, auth_user_id=None):
        """An owner row linked to a Supabase login. Returns (user_id, auth_user_id)."""
        user_id = str(uuid.uuid4())
        auth_user_id = str(auth_user_id or uuid.uuid4())
        self.users.append({"id": user_id, "auth_user_id": auth_user_id})
        return user_id, auth_user_id

    def add_device(self, user_id, revoked=False):
        device_id = str(uuid.uuid4())
        self.devices.append({
            "id": device_id, "user_id": str(user_id),
            "device_name": "test device",
            "registered_at": "2026-01-01T00:00:00Z",
            "last_seen_at": None,
            "refresh_token_hash": None, "refresh_expires_at": None,
            "revoked_at": "2026-01-01T00:00:00Z" if revoked else None,
        })
        return device_id

    def device(self, device_id):
        return next(d for d in self.devices if d["id"] == str(device_id))

    def add_conversation(self, user_id, updated_at="2020-01-01T00:00:00+00:00"):
        conversation_id = str(uuid.uuid4())
        self.conversations.append({
            "id": conversation_id, "user_id": str(user_id),
            "title": None, "updated_at": updated_at,
        })
        return conversation_id

    def add_message(self, conversation_id, role, content):
        self.insert("messages", {
            "conversation_id": conversation_id, "role": role, "content": content,
        })

    def messages_of(self, conversation_id):
        rows = [m for m in self.messages if m["conversation_id"] == conversation_id]
        return sorted(rows, key=lambda m: m["id"])

    # --- the db.py surface the backend uses -------------------------------
    def select(self, table, params):
        params = dict(params)
        columns = params.pop("select", None)  # like PostgREST: only the named columns
        order = params.pop("order", None)
        limit = params.pop("limit", None)
        rows = [r for r in self._table(table) if self._matches(r, params)]
        if order:
            column, direction = order.split(".")
            rows = sorted(rows, key=lambda r: r[column], reverse=(direction == "desc"))
        if limit is not None:
            rows = rows[: int(limit)]
        if columns and columns != "*":
            wanted = columns.split(",")
            return [{c: r.get(c) for c in wanted} for r in rows]
        return [dict(r) for r in rows]

    def insert(self, table, row):
        for r in (row if isinstance(row, list) else [row]):
            r = dict(r)
            if table == "messages":
                assert r["role"] in ("user", "assistant"), "role check constraint"
                r["id"] = self._next_message_id
                self._next_message_id += 1
            if table == "approvals":
                self._clock += 1
                r.setdefault("created_at", f"2026-12-20T00:{self._clock // 60:02d}:{self._clock % 60:02d}+00:00")
                for column in ("decided_at", "decided_device_id", "executed_at", "result"):
                    r.setdefault(column, None)
            if table == "tasks":
                self._clock += 1
                r.setdefault("status", "open")
                r.setdefault("created_at", f"2026-12-20T01:{self._clock // 60:02d}:{self._clock % 60:02d}+00:00")
                for column in ("notes", "due_at", "completed_at"):
                    r.setdefault(column, None)
            if table == "reminders":
                self._clock += 1
                r.setdefault("status", "pending")
                r.setdefault("created_at", f"2026-12-20T02:{self._clock // 60:02d}:{self._clock % 60:02d}+00:00")
            if table == "usage_monthly":
                if any(x["user_id"] == r["user_id"] and x["month"] == r["month"] for x in self.usage_monthly):
                    raise HTTPException(status_code=503, detail="Database unavailable")  # primary key clash
            if table == "devices":
                r.setdefault("registered_at", "2026-01-02T00:00:00Z")
                r.setdefault("revoked_at", None)
            self._table(table).append(r)

    def update(self, table, filters, values):
        rows = [r for r in self._table(table) if self._matches(r, filters)]
        for r in rows:
            r.update(values)
        return [dict(r) for r in rows]

    def audit(self, event_type, user_id=None, device_id=None, detail=None):
        self.audits.append((event_type, str(user_id) if user_id else None))
        self.audit_rows.append({
            "event_type": event_type,
            "user_id": str(user_id) if user_id else None,
            "device_id": str(device_id) if device_id else None,
            "detail": detail or {},
        })

    def tables_rows(self, name):
        return self._table(name)

    def audits_of(self, event_type):
        return [r for r in self.audit_rows if r["event_type"] == event_type]


@pytest.fixture(autouse=True)
def _fresh_auth_limiter(monkeypatch):
    """Every test starts with an empty, generous login limiter (one test limiter per test)."""
    import ratelimit
    monkeypatch.setattr(ratelimit, "auth_limiter", ratelimit.SlidingWindow(limit=1000, window=60))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    import history
    monkeypatch.setattr(history, "generate_reply", lambda h, s: ("{}", 0))
    monkeypatch.setattr(ratelimit, "failure_limiter",
                        ratelimit.SlidingWindow(limit=1000, window=60), raising=False)


@pytest.fixture
def fake_db(monkeypatch):
    import db
    f = FakeDB()
    monkeypatch.setattr(db, "select", f.select)
    monkeypatch.setattr(db, "insert", f.insert)
    monkeypatch.setattr(db, "update", f.update)
    monkeypatch.setattr(db, "audit", f.audit)
    return f


@pytest.fixture
def client(fake_db, monkeypatch):
    import agent
    import main
    calls = []

    class Chat:
        def send(self, results, timeout):
            return agent.Turn("hello owner", [], 7)

    def fake_start(history, system, tools):
        calls.append([dict(m) for m in history])
        return Chat()

    monkeypatch.setattr(agent, "start_chat", fake_start)
    test_client = TestClient(main.app)
    test_client.provider_calls = calls  # what the model was sent, per request
    return test_client


@pytest.fixture
def owner_token(fake_db):
    """A valid access token for a live (non-revoked) device."""
    import auth
    user_id = str(uuid.uuid4())
    device_id = fake_db.add_device(user_id)
    return auth._issue_access(user_id, device_id), user_id, device_id
