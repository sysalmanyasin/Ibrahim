"""Phase 2.6: login, refresh (rotation and reuse detection), devices, revoke."""
import os
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

import auth


class _Key:
    def __init__(self, key):
        self.key = key


class _FakeJWKS:
    def __init__(self, public_key):
        self.public_key = public_key

    def get_signing_key_from_jwt(self, token):
        return _Key(self.public_key)


@pytest.fixture
def supabase(monkeypatch):
    """Stand-in for Supabase Auth: signs tokens with a throwaway ES256 key."""
    private = ec.generate_private_key(ec.SECP256R1())
    monkeypatch.setattr(auth, "_jwks", lambda: _FakeJWKS(private.public_key()))

    def make_token(sub, expires_in=300, audience="authenticated", issuer=None):
        now = datetime.now(timezone.utc)
        return jwt.encode(
            {"iss": issuer or auth._supabase_issuer(), "aud": audience,
             "sub": str(sub), "iat": now, "exp": now + timedelta(seconds=expires_in)},
            private, algorithm="ES256",
        )

    return make_token


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _login(client, token, name="Pixel"):
    return client.post("/auth/login", headers=_bearer(token), json={"device_name": name})


@pytest.fixture
def owner(fake_db):
    user_id, auth_user_id = fake_db.add_user()
    return user_id, auth_user_id


# ---- login -----------------------------------------------------------------

def test_login_creates_device_and_returns_tokens(client, supabase, owner, fake_db):
    user_id, auth_user_id = owner
    r = _login(client, supabase(auth_user_id))
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 900
    device = fake_db.device(body["device_id"])
    assert device["user_id"] == user_id and device["device_name"] == "Pixel"
    # only a hash of the refresh token is stored, never the token itself
    assert device["refresh_token_hash"] and device["refresh_token_hash"] != body["refresh_token"]
    assert ("login_ok", user_id) in fake_db.audits
    # the new access token works
    assert client.get("/auth/me", headers=_bearer(body["access_token"])).status_code == 200


def test_login_rejects_garbage_supabase_token(client, supabase, owner, fake_db):
    assert _login(client, "not.a.jwt").status_code == 401
    assert fake_db.audits_of("login_denied")[0]["detail"] == {"reason": "bad_supabase_token"}


def test_login_rejects_missing_header(client, owner):
    assert client.post("/auth/login", json={"device_name": "x"}).status_code == 401


def test_login_rejects_expired_supabase_token(client, supabase, owner):
    assert _login(client, supabase(owner[1], expires_in=-60)).status_code == 401


def test_login_rejects_wrong_audience_and_issuer(client, supabase, owner):
    assert _login(client, supabase(owner[1], audience="other")).status_code == 401
    assert _login(client, supabase(owner[1], issuer="https://evil.invalid/auth/v1")).status_code == 401


def test_login_rejects_valid_supabase_user_who_is_not_owner(client, supabase, owner, fake_db):
    stranger = uuid.uuid4()
    assert _login(client, supabase(stranger)).status_code == 401
    assert fake_db.audits_of("login_denied")[-1]["detail"] == {"reason": "not_owner"}
    assert fake_db.devices == []


def test_login_enforces_device_limit(client, supabase, owner, fake_db):
    user_id, auth_user_id = owner
    for _ in range(auth.MAX_ACTIVE_DEVICES):
        fake_db.add_device(user_id)
    assert _login(client, supabase(auth_user_id)).status_code == 409
    assert fake_db.audits_of("login_denied")[-1]["detail"] == {"reason": "device_limit"}


def test_revoked_devices_do_not_count_toward_limit(client, supabase, owner, fake_db):
    user_id, auth_user_id = owner
    for _ in range(auth.MAX_ACTIVE_DEVICES):
        fake_db.add_device(user_id, revoked=True)
    assert _login(client, supabase(auth_user_id)).status_code == 200


def test_login_without_token_secret_fails_closed(client, supabase, owner, fake_db, monkeypatch):
    monkeypatch.setenv("IBRAHIM_TOKEN_SECRET", "short")
    assert _login(client, supabase(owner[1])).status_code == 500
    assert fake_db.devices == []  # no half-created device


# ---- refresh ---------------------------------------------------------------

@pytest.fixture
def session(client, supabase, owner):
    r = _login(client, supabase(owner[1]))
    assert r.status_code == 200
    return r.json()


def _refresh(client, token):
    return client.post("/auth/refresh", json={"refresh_token": token})


def test_refresh_rotates_token(client, session, fake_db):
    r = _refresh(client, session["refresh_token"])
    assert r.status_code == 200
    new = r.json()
    assert new["refresh_token"] != session["refresh_token"]
    assert new["device_id"] == session["device_id"]
    assert client.get("/auth/me", headers=_bearer(new["access_token"])).status_code == 200
    assert fake_db.audits_of("refresh_ok")


def test_old_refresh_token_reuse_revokes_the_device(client, session, fake_db):
    new = _refresh(client, session["refresh_token"]).json()
    assert _refresh(client, session["refresh_token"]).status_code == 401  # reuse
    device = fake_db.device(session["device_id"])
    assert device["revoked_at"] is not None and device["refresh_token_hash"] is None
    assert fake_db.audits_of("device_revoked")[-1]["detail"] == {"reason": "refresh_token_reuse"}
    # the thief's and the owner's newest tokens are both dead now
    assert _refresh(client, new["refresh_token"]).status_code == 401
    assert client.get("/auth/me", headers=_bearer(new["access_token"])).status_code == 401


def test_refresh_rejects_garbage(client):
    assert _refresh(client, "x" * 20).status_code == 401
    assert _refresh(client, f"{uuid.uuid4()}.{'y' * 40}").status_code == 401  # unknown device


def test_refresh_rejects_expired_token(client, session, fake_db):
    fake_db.device(session["device_id"])["refresh_expires_at"] = (
        datetime.now(timezone.utc) - timedelta(seconds=1)
    ).isoformat()
    assert _refresh(client, session["refresh_token"]).status_code == 401
    assert fake_db.audits_of("refresh_denied")[-1]["detail"] == {"reason": "expired"}


def test_refresh_rejects_revoked_device(client, session, fake_db):
    owner_headers = _bearer(session["access_token"])
    assert client.post(f"/auth/devices/{session['device_id']}/revoke", headers=owner_headers).status_code == 200
    assert _refresh(client, session["refresh_token"]).status_code == 401


def test_refresh_token_for_another_device_does_not_work(client, session, supabase, owner, fake_db):
    other = _login(client, supabase(owner[1]), "Tablet").json()
    mixed = session["refresh_token"].split(".", 1)[0] + "." + other["refresh_token"].split(".", 1)[1]
    assert _refresh(client, mixed).status_code == 401  # wrong secret part => treated as reuse


# ---- devices and revoke -----------------------------------------------------

def test_me_requires_login_and_returns_ids(client, session, owner):
    assert client.get("/auth/me").status_code == 401
    r = client.get("/auth/me", headers=_bearer(session["access_token"]))
    assert r.json() == {"user_id": owner[0], "device_id": session["device_id"]}


def test_devices_list_shows_only_my_devices_and_no_secrets(client, session, owner, fake_db):
    other_user, _ = fake_db.add_user()
    fake_db.add_device(other_user)
    r = client.get("/auth/devices", headers=_bearer(session["access_token"]))
    devices = r.json()["devices"]
    assert [d["id"] for d in devices] == [session["device_id"]]
    assert not any("refresh" in key for key in devices[0])


def test_owner_can_revoke_own_device_and_it_stops_working(client, session, fake_db):
    headers = _bearer(session["access_token"])
    r = client.post(f"/auth/devices/{session['device_id']}/revoke", headers=headers)
    assert r.status_code == 200 and r.json() == {"revoked": True}
    assert client.get("/auth/me", headers=headers).status_code == 401
    assert client.post("/chat", headers=headers, json={"message": "hi"}).status_code == 401
    assert fake_db.audits_of("device_revoked")[-1]["detail"] == {"reason": "owner_request"}


def test_revoke_other_users_device_is_404_and_changes_nothing(client, session, fake_db):
    other_user, _ = fake_db.add_user()
    foreign = fake_db.add_device(other_user)
    r = client.post(f"/auth/devices/{foreign}/revoke", headers=_bearer(session["access_token"]))
    assert r.status_code == 404
    assert fake_db.device(foreign)["revoked_at"] is None


def test_revoke_requires_login(client):
    assert client.post(f"/auth/devices/{uuid.uuid4()}/revoke").status_code == 401
