import datetime as dt

import auth
import ratelimit

H = {"X-Ibrahim": "web"}


def _owner(fake_db, monkeypatch, expires_in_days):
    user_id, sub = fake_db.add_user()
    monkeypatch.setattr(auth.jwt, "decode", lambda *a, **k: {"sub": sub})
    key = type("K", (), {"key": "k"})()
    monkeypatch.setattr(auth, "_jwks", lambda: type("J", (), {"get_signing_key_from_jwt": lambda s, t: key})())
    ids = []
    for days in expires_in_days:
        i = fake_db.add_device(user_id)
        until = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=days)).isoformat()
        fake_db.device(i).update(device_name="Phone web app", refresh_expires_at=until,
                                 last_seen_at=until)
        ids.append(i)
    return ids


def _sign_in(client, name):
    return client.post("/auth/login", json={"device_name": name},
                       headers={"Authorization": "Bearer t"}).status_code


def test_expired_devices_do_not_block_sign_in(client, fake_db, monkeypatch):
    _owner(fake_db, monkeypatch, [-1] * 5)
    assert _sign_in(client, "laptop") == 200


def test_the_web_app_replaces_its_own_oldest_sign_in_at_the_limit(client, fake_db, monkeypatch):
    ids = _owner(fake_db, monkeypatch, [5, 6, 7, 8, 9])
    assert _sign_in(client, "laptop") == 409  # other clients keep the hard limit
    assert _sign_in(client, "Phone web app") == 200
    assert fake_db.device(ids[0])["revoked_at"] is not None
    assert fake_db.device(ids[1])["revoked_at"] is None


def test_opening_the_app_signed_out_is_not_a_failed_attempt(client, monkeypatch):
    monkeypatch.setattr(ratelimit, "failure_limiter", ratelimit.SlidingWindow(limit=1, window=60))
    assert [client.post("/auth/web/refresh", headers=H).status_code for _ in range(3)] == [401] * 3


def test_tests_never_reach_the_real_model():
    import history
    assert history.generate_reply.__module__ != "ai.provider"
