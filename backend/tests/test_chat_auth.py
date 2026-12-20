"""Phase 2.4: /chat must only work for the owner on a live device."""
import uuid
from datetime import datetime, timedelta, timezone

import jwt

import auth

BODY = {"message": "assalamu alaikum"}


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_health_is_public(client):
    assert client.get("/health").status_code == 200


def test_chat_rejects_missing_token(client):
    assert client.post("/chat", json=BODY).status_code == 401


def test_chat_rejects_garbage_token(client):
    r = client.post("/chat", json=BODY, headers=_bearer("not.a.jwt"))
    assert r.status_code == 401


def test_chat_rejects_wrong_scheme(client, owner_token):
    token, _, _ = owner_token
    r = client.post("/chat", json=BODY, headers={"Authorization": f"Basic {token}"})
    assert r.status_code == 401


def test_chat_rejects_expired_token(client, fake_db):
    user_id = str(uuid.uuid4())
    device_id = fake_db.add_device(user_id)
    past = datetime.now(timezone.utc) - timedelta(hours=1)
    token = jwt.encode(
        {"iss": auth.TOKEN_ISSUER, "aud": auth.TOKEN_AUDIENCE, "typ": "access",
         "sub": user_id, "did": device_id,
         "iat": past - timedelta(minutes=15), "exp": past},
        "t" * 48, algorithm="HS256",
    )
    assert client.post("/chat", json=BODY, headers=_bearer(token)).status_code == 401


def test_chat_rejects_token_signed_with_other_key(client, fake_db):
    user_id = str(uuid.uuid4())
    device_id = fake_db.add_device(user_id)
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"iss": auth.TOKEN_ISSUER, "aud": auth.TOKEN_AUDIENCE, "typ": "access",
         "sub": user_id, "did": device_id,
         "iat": now, "exp": now + timedelta(minutes=5)},
        "x" * 48, algorithm="HS256",
    )
    assert client.post("/chat", json=BODY, headers=_bearer(token)).status_code == 401


def test_chat_rejects_revoked_device(client, fake_db):
    user_id = str(uuid.uuid4())
    device_id = fake_db.add_device(user_id, revoked=True)
    token = auth._issue_access(user_id, device_id)
    assert client.post("/chat", json=BODY, headers=_bearer(token)).status_code == 401


def test_chat_rejects_unknown_device(client):
    token = auth._issue_access(str(uuid.uuid4()), str(uuid.uuid4()))
    assert client.post("/chat", json=BODY, headers=_bearer(token)).status_code == 401


def test_chat_works_for_owner_on_live_device(client, owner_token):
    token, _, _ = owner_token
    r = client.post("/chat", json=BODY, headers=_bearer(token))
    assert r.status_code == 200
    body = r.json()
    assert body["reply"] == "hello owner"
    uuid.UUID(body["conversation_id"])  # a real conversation id
