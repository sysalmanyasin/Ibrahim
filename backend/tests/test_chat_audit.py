"""Phase 2.5: chat actions are audited with ids only, never message text."""
import json
import uuid

import pytest

import db


def _chat(client, token, message="salam", conversation_id=None):
    body = {"message": message}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    return client.post("/chat", json=body, headers={"Authorization": f"Bearer {token}"})


def test_successful_chat_is_audited(client, owner_token, fake_db):
    token, user_id, device_id = owner_token
    r = _chat(client, token, "audit me")
    conv_id = r.json()["conversation_id"]
    rows = fake_db.audits_of("chat_ok")
    assert len(rows) == 1
    row = rows[0]
    assert row["user_id"] == user_id and row["device_id"] == device_id
    assert row["detail"] == {"conversation_id": conv_id, "new_conversation": True, "tokens": 7}


def test_follow_up_is_not_marked_new(client, owner_token, fake_db):
    token, _, _ = owner_token
    conv_id = _chat(client, token, "one").json()["conversation_id"]
    _chat(client, token, "two", conv_id)
    flags = [r["detail"]["new_conversation"] for r in fake_db.audits_of("chat_ok")]
    assert flags == [True, False]


def test_foreign_conversation_attempt_is_audited(client, owner_token, fake_db):
    token, user_id, device_id = owner_token
    foreign = fake_db.add_conversation(str(uuid.uuid4()))
    assert _chat(client, token, "nope", foreign).status_code == 404
    rows = fake_db.audits_of("chat_denied")
    assert len(rows) == 1
    assert rows[0]["user_id"] == user_id and rows[0]["device_id"] == device_id
    assert rows[0]["detail"] == {"reason": "conversation_not_found"}
    assert fake_db.audits_of("chat_ok") == []


def test_monthly_limit_block_is_audited(client, owner_token, fake_db, monkeypatch):
    import usage
    monkeypatch.setattr(usage, "LIMIT", 0)
    token, _, _ = owner_token
    assert _chat(client, token).status_code == 429
    assert [r["detail"] for r in fake_db.audits_of("chat_denied")] == [
        {"reason": "monthly_limit"}
    ]


def test_provider_error_is_audited(client, owner_token, fake_db, monkeypatch):
    import main
    from ai.provider import ProviderError

    def boom(history, system):
        raise ProviderError("down")

    monkeypatch.setattr(main, "generate_reply", boom)
    token, _, _ = owner_token
    assert _chat(client, token).status_code == 502
    assert [r["detail"] for r in fake_db.audits_of("chat_error")] == [
        {"reason": "provider_error"}
    ]


def test_audit_never_contains_message_or_reply_text(client, owner_token, fake_db):
    token, _, _ = owner_token
    conv_id = _chat(client, token, "secret-question-987").json()["conversation_id"]
    _chat(client, token, "secret-followup-654", conv_id)
    dump = json.dumps(fake_db.audit_rows)
    assert "secret-question-987" not in dump
    assert "secret-followup-654" not in dump
    assert "hello owner" not in dump


def test_audit_failure_does_not_break_chat(client, owner_token, fake_db, monkeypatch):
    # db.audit swallows database errors itself; here the whole call blows up.
    import main

    def exploding_audit(*a, **k):
        raise RuntimeError("audit table unreachable")

    monkeypatch.setattr(db, "audit", exploding_audit)
    token, _, _ = owner_token
    assert _chat(client, token).status_code == 200
