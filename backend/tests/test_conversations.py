"""Phase 2.4b: conversations live in the database, owned by one user."""
import logging
import uuid

import pytest

import db
import usage


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _chat(client, token, message="salam", conversation_id=None):
    body = {"message": message}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    return client.post("/chat", json=body, headers=_auth(token))


def test_new_conversation_is_created_and_saved(client, owner_token, fake_db):
    token, user_id, _ = owner_token
    r = _chat(client, token, "hello there")
    assert r.status_code == 200
    conv_id = r.json()["conversation_id"]
    uuid.UUID(conv_id)
    assert [c["user_id"] for c in fake_db.conversations] == [user_id]
    msgs = fake_db.messages_of(conv_id)
    assert [(m["role"], m["content"]) for m in msgs] == [
        ("user", "hello there"), ("assistant", "hello owner"),
    ]


def test_conversation_continues_with_history(client, owner_token, fake_db):
    token, _, _ = owner_token
    conv_id = _chat(client, token, "first").json()["conversation_id"]
    r = _chat(client, token, "second", conv_id)
    assert r.status_code == 200
    assert r.json()["conversation_id"] == conv_id
    # The model saw the saved turns (roles stay user/assistant; each adapter translates).
    assert client.provider_calls[1] == [
        {"role": "user", "text": "first"},
        {"role": "assistant", "text": "hello owner"},
        {"role": "user", "text": "second"},
    ]
    assert len(fake_db.messages_of(conv_id)) == 4
    assert len(fake_db.conversations) == 1


def test_history_window_is_last_ten_messages(client, owner_token, fake_db):
    token, user_id, _ = owner_token
    conv_id = fake_db.add_conversation(user_id)
    for i in range(14):
        fake_db.add_message(conv_id, "user" if i % 2 == 0 else "assistant", f"m{i}")
    assert _chat(client, token, "latest", conv_id).status_code == 200
    sent = client.provider_calls[0]
    assert [m["text"] for m in sent] == [f"m{i}" for i in range(4, 14)] + ["latest"]


def test_chat_touches_updated_at(client, owner_token, fake_db):
    token, user_id, _ = owner_token
    conv_id = fake_db.add_conversation(user_id)
    _chat(client, token, "hi", conv_id)
    row = next(c for c in fake_db.conversations if c["id"] == conv_id)
    assert row["updated_at"] > "2020-01-01T00:00:00+00:00"


def test_other_users_conversation_is_not_found(client, owner_token, fake_db):
    token, _, _ = owner_token
    foreign = fake_db.add_conversation(str(uuid.uuid4()))
    r = _chat(client, token, "let me in", foreign)
    assert r.status_code == 404
    assert client.provider_calls == []
    assert fake_db.messages_of(foreign) == []


def test_unknown_conversation_is_not_found(client, owner_token):
    token, _, _ = owner_token
    assert _chat(client, token, "hi", str(uuid.uuid4())).status_code == 404


@pytest.mark.parametrize("bad", ["default", "t1", "not-a-uuid"])
def test_non_uuid_conversation_id_is_rejected(client, owner_token, bad):
    token, _, _ = owner_token
    assert _chat(client, token, "hi", bad).status_code == 422
    assert client.provider_calls == []


def test_provider_error_saves_nothing(client, owner_token, fake_db, monkeypatch):
    import main
    from ai.provider import ProviderError

    def boom(history, system):
        raise ProviderError("down")

    token, user_id, _ = owner_token
    conv_id = fake_db.add_conversation(user_id)
    monkeypatch.setattr(main, "generate_reply", boom)
    assert _chat(client, token, "hi", conv_id).status_code == 502
    assert _chat(client, token, "hi").status_code == 502  # new conversation too
    assert fake_db.messages == []
    assert [c["id"] for c in fake_db.conversations] == [conv_id]


def test_save_failure_is_503_and_usage_is_still_counted(
    client, owner_token, fake_db, monkeypatch
):
    token, user_id, _ = owner_token
    conv_id = fake_db.add_conversation(user_id)

    def failing_insert(table, row):
        if table == "messages":
            raise db.DBError()
        return fake_db.insert(table, row)

    monkeypatch.setattr(db, "insert", failing_insert)
    assert _chat(client, token, "hi", conv_id).status_code == 503
    assert usage._load()["requests"] == 1  # the model call happened and cost money


def test_message_text_is_never_logged(client, owner_token, caplog):
    token, _, _ = owner_token
    caplog.set_level(logging.INFO)
    _chat(client, token, "very-private-phrase-123")
    assert "very-private-phrase-123" not in caplog.text
    assert "hello owner" not in caplog.text
