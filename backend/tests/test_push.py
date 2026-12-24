"""Phase 6.1: turning notifications on, and the test notification."""
import base64
import json
import os

import http_ece
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import push


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def public_bytes(key):
    return key.public_key().public_bytes(serialization.Encoding.X962,
                                         serialization.PublicFormat.UncompressedPoint)


@pytest.fixture
def phone():
    key, secret = ec.generate_private_key(ec.SECP256R1()), os.urandom(16)
    return key, secret, {"endpoint": "https://fcm.googleapis.com/fcm/send/abc",
                         "p256dh": b64(public_bytes(key)), "auth": b64(secret)}


@pytest.fixture
def sent(monkeypatch):
    calls, status = [], [201]

    def post(url, content, headers):
        calls.append((url, content, headers))
        return status[0]

    monkeypatch.setattr(push, "_post", post)
    return calls, status


def auth_header(owner_token):
    return {"Authorization": f"Bearer {owner_token[0]}"}


def test_every_push_route_needs_the_owner(client, phone):
    assert client.get("/push/key").status_code == 401
    assert client.post("/push/subscribe", json=phone[2]).status_code == 401
    assert client.post("/push/test").status_code == 401


def test_the_key_is_stable_and_follows_the_server_secret(client, owner_token, monkeypatch):
    first = client.get("/push/key", headers=auth_header(owner_token)).json()["key"]
    assert first == client.get("/push/key", headers=auth_header(owner_token)).json()["key"]
    assert len(base64.urlsafe_b64decode(first + "=")) == 65
    monkeypatch.setenv("IBRAHIM_TOKEN_SECRET", "u" * 48)
    assert b64(public_bytes(push.vapid_key())) != first


def test_the_message_is_encrypted_and_signed_for_the_phone(client, owner_token, phone, sent):
    key, secret, sub = phone
    headers = auth_header(owner_token)
    assert client.post("/push/subscribe", json=sub, headers=headers).status_code == 200
    assert client.post("/push/test", headers=headers).status_code == 200
    (url, body, sent_headers), = sent[0]
    assert url == sub["endpoint"] and b"Notifications" not in body
    plain = http_ece.decrypt(body, private_key=key, auth_secret=secret, version="aes128gcm")
    assert json.loads(plain)["title"] == "Ibrahim"
    token, public = sent_headers["Authorization"].removeprefix("vapid t=").split(", k=")
    claims = jwt.decode(token, push.vapid_key().public_key(), algorithms=["ES256"],
                        audience="https://fcm.googleapis.com")
    assert claims["sub"].startswith("https://")
    assert public == b64(public_bytes(push.vapid_key()))


@pytest.mark.parametrize("endpoint", [
    "http://fcm.googleapis.com/x", "https://example.com/x", "https://127.0.0.1/x",
    "https://fcm.googleapis.com.evil.test/x", "https://user@fcm.googleapis.com/x",
    "https://fcm.googleapis.com:8443/x", "https://evil.test/?u=fcm.googleapis.com",
])
def test_only_real_push_services_are_accepted(client, owner_token, phone, endpoint):
    r = client.post("/push/subscribe", json={**phone[2], "endpoint": endpoint},
                    headers=auth_header(owner_token))
    assert r.status_code == 422


def test_bad_phone_keys_are_refused(client, owner_token, phone):
    for bad in ({"p256dh": "A" * 87}, {"auth": "abcd"}):
        r = client.post("/push/subscribe", json={**phone[2], **bad}, headers=auth_header(owner_token))
        assert r.status_code == 422


def test_test_without_notifications_on_says_so(client, owner_token, sent):
    assert client.post("/push/test", headers=auth_header(owner_token)).status_code == 409
    assert not sent[0]


@pytest.mark.parametrize("status,forgotten", [(410, True), (404, True), (500, False), (None, False)])
def test_a_refused_push_is_reported_and_dead_ones_forgotten(
        client, fake_db, owner_token, phone, sent, status, forgotten):
    headers = auth_header(owner_token)
    client.post("/push/subscribe", json=phone[2], headers=headers)
    sent[1][0] = status
    assert client.post("/push/test", headers=headers).status_code == 502
    assert (fake_db.device(owner_token[2])["push_subscription"] is None) is forgotten
