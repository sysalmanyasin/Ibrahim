import auth

H = {"X-Ibrahim": "web"}


def _signed_in(fake_db):
    user_id, _ = fake_db.add_user()
    device_id = fake_db.add_device(user_id)
    token, digest, expires = auth._new_refresh(device_id)
    fake_db.device(device_id).update(refresh_token_hash=digest, refresh_expires_at=expires)
    return device_id, {**H, "Cookie": f"ibr_rt={token}"}


def test_login_puts_the_refresh_token_only_in_a_locked_cookie(client, monkeypatch):
    monkeypatch.setattr(auth, "login", lambda req, authorization: {
        "access_token": "a", "refresh_token": "SECRET"})
    r = client.post("/auth/web/login", json={"device_name": "phone"}, headers=H)
    cookie = r.headers["set-cookie"].lower()
    assert r.json() == {"access_token": "a"}
    for flag in ("httponly", "secure", "samesite=strict", "path=/auth/web"):
        assert flag in cookie


def test_refresh_rotates_the_cookie(client, fake_db):
    _, headers = _signed_in(fake_db)
    r = client.post("/auth/web/refresh", headers=headers)
    assert r.status_code == 200 and "refresh_token" not in r.json()
    assert "ibr_rt=" in r.headers["set-cookie"]


def test_logout_revokes_this_device(client, fake_db):
    device_id, headers = _signed_in(fake_db)
    assert client.post("/auth/web/logout", headers=headers).status_code == 200
    assert fake_db.device(device_id)["revoked_at"] is not None


def test_requests_without_the_app_header_are_refused(client, fake_db):
    _, headers = _signed_in(fake_db)
    del headers["X-Ibrahim"]
    for path in ("refresh", "logout"):
        assert client.post(f"/auth/web/{path}", headers=headers).status_code == 403


def test_config_and_csp_allow_only_our_supabase(client, monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    r = client.get("/auth/web/config")
    assert r.json() == {"supabase_url": "https://example.supabase.co",
                        "publishable_key": "sb_publishable_test"}
    assert "connect-src 'self' https://example.supabase.co;" in r.headers["content-security-policy"]


# Staying signed in: the phone can miss the reply that carries the new cookie
# (weak signal, app closed, server waking). It then sends the old one again.

def _cookie_from(client, headers):
    r = client.post("/auth/web/refresh", headers=headers)
    assert r.status_code == 200
    return {**H, "Cookie": r.headers["set-cookie"].split(";")[0]}


def test_a_lost_reply_does_not_sign_the_phone_out(client, fake_db):
    device_id, old = _signed_in(fake_db)
    first = _cookie_from(client, old)   # this reply never reaches the phone
    again = _cookie_from(client, old)
    assert again == first
    assert _cookie_from(client, again) != again
    assert fake_db.device(device_id)["revoked_at"] is None


def test_a_token_two_steps_old_still_signs_the_device_out(client, fake_db):
    device_id, old = _signed_in(fake_db)
    _cookie_from(client, _cookie_from(client, old))
    assert client.post("/auth/web/refresh", headers=old).status_code == 401
    assert fake_db.device(device_id)["revoked_at"] is not None


def test_a_lost_reply_cannot_revive_a_removed_or_expired_phone(client, fake_db):
    for change in ({"revoked_at": "2026-01-01T00:00:00+00:00"},
                   {"refresh_expires_at": "2026-01-01T00:00:00+00:00"}):
        device_id, old = _signed_in(fake_db)
        _cookie_from(client, old)
        fake_db.device(device_id).update(change)
        assert client.post("/auth/web/refresh", headers=old).status_code == 401


def test_sign_out_works_after_a_lost_reply(client, fake_db):
    device_id, old = _signed_in(fake_db)
    _cookie_from(client, old)
    assert client.post("/auth/web/logout", headers=old).status_code == 200
    assert fake_db.device(device_id)["revoked_at"] is not None
