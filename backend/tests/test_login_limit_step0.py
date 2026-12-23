"""Phase 4 step 0: limit per real visitor, plus a cap on failures from everyone together."""
import pytest

import ratelimit

LOGIN_BODY = {"device_name": "x"}
BAD_REFRESH = {"refresh_token": "x" * 12}


def _login(client, ip=None):
    headers = {} if ip is None else {"CF-Connecting-IP": ip}
    return client.post("/auth/login", json=LOGIN_BODY, headers=headers).status_code


@pytest.fixture
def two_each(monkeypatch):
    monkeypatch.setattr(ratelimit, "auth_limiter", ratelimit.SlidingWindow(limit=2, window=60))


@pytest.fixture
def three_failures(monkeypatch):
    monkeypatch.setattr(ratelimit, "failure_limiter", ratelimit.SlidingWindow(limit=3, window=60))


def test_on_render_each_visitor_has_their_own_budget(client, two_each, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    assert [_login(client, "198.51.100.7") for _ in range(3)] == [401, 401, 429]
    assert _login(client, "198.51.100.8") == 401


def test_away_from_render_the_header_is_ignored(client, two_each, monkeypatch):
    monkeypatch.delenv("RENDER", raising=False)
    assert [_login(client, f"198.51.100.{n}") for n in range(3)] == [401, 401, 429]


def test_a_junk_header_falls_back_to_the_connection_address(client, two_each, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    assert [_login(client, f"junk-{n}") for n in range(3)] == [401, 401, 429]


def test_failures_from_many_visitors_are_capped_and_stop_filling_the_audit(
        client, fake_db, three_failures, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    codes = [client.post("/auth/login", json=LOGIN_BODY,
                         headers={"CF-Connecting-IP": f"198.51.100.{n}",
                                  "Authorization": "Bearer junk"}).status_code
             for n in range(5)]
    assert codes == [401, 401, 401, 429, 429]
    assert len(fake_db.audits_of("login_denied")) == 3


def test_the_owner_still_gets_in_while_the_cap_is_full(client, fake_db, three_failures):
    import auth
    user_id, _ = fake_db.add_user()
    device_id = fake_db.add_device(user_id)
    token, token_hash, expires = auth._new_refresh(device_id)
    fake_db.device(device_id).update(refresh_token_hash=token_hash, refresh_expires_at=expires)
    for _ in range(5):
        client.post("/auth/refresh", json=BAD_REFRESH)
    r = client.post("/auth/refresh", json={"refresh_token": token})
    assert r.status_code == 200


def test_a_reused_refresh_token_still_revokes_the_device_when_the_cap_is_full(
        client, fake_db, three_failures):
    import auth
    user_id, _ = fake_db.add_user()
    device_id = fake_db.add_device(user_id)
    old, _, _ = auth._new_refresh(device_id)
    _, current_hash, expires = auth._new_refresh(device_id)
    fake_db.device(device_id).update(refresh_token_hash=current_hash, refresh_expires_at=expires)
    for _ in range(5):
        client.post("/auth/refresh", json=BAD_REFRESH)
    assert client.post("/auth/refresh", json={"refresh_token": old}).status_code == 429
    assert fake_db.device(device_id)["revoked_at"] is not None
    assert len(fake_db.audits_of("device_revoked")) == 1
