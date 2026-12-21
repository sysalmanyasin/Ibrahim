"""Phase 2.2 and 2.3: a size limit on request bodies, and a strict list of allowed web origins."""
import pytest
from fastapi import FastAPI

import httpguard


def _auth(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# --- 2.3 request size ---------------------------------------------------------

def test_default_limit_is_64_kib():
    assert httpguard.DEFAULT_MAX_BODY_BYTES == 65536


def test_a_normal_chat_still_works(client, owner_token):
    token, _, _ = owner_token
    r = client.post("/chat", content=b'{"message": "salam"}', headers=_auth(token))
    assert r.status_code == 200 and r.json()["reply"] == "hello owner"


def test_oversize_body_is_refused_before_anything_runs(client, owner_token, monkeypatch):
    monkeypatch.setattr(httpguard, "max_body_bytes", 200)
    token, _, _ = owner_token
    r = client.post("/chat", content=b"x" * 201, headers=_auth(token))
    assert r.status_code == 413
    assert r.json() == {"detail": "Request too large"}
    assert client.provider_calls == []


def test_oversize_body_without_a_declared_length_is_refused_too(client, owner_token, monkeypatch):
    monkeypatch.setattr(httpguard, "max_body_bytes", 200)
    token, _, _ = owner_token

    def chunks():
        for _ in range(5):
            yield b"x" * 100

    r = client.post("/chat", content=chunks(), headers=_auth(token))  # sent in pieces
    assert r.status_code == 413
    assert client.provider_calls == []


def test_a_body_exactly_at_the_limit_is_let_through(client, owner_token, monkeypatch):
    monkeypatch.setattr(httpguard, "max_body_bytes", 200)
    token, _, _ = owner_token
    r = client.post("/chat", content=b"x" * 200, headers=_auth(token))
    assert r.status_code == 422          # reached the app (it is not valid JSON), not 413


def test_get_requests_are_not_affected(client, monkeypatch):
    monkeypatch.setattr(httpguard, "max_body_bytes", 1)
    assert client.get("/health").status_code == 200


# --- 2.2 allowed origins ------------------------------------------------------

def test_no_origins_configured_means_no_cross_site_access(client):
    r = client.get("/health", headers={"Origin": "https://evil.example"})
    assert r.status_code == 200
    assert "access-control-allow-origin" not in r.headers


def test_origin_list_is_read_from_a_comma_separated_setting():
    assert httpguard.parse_origins("") == []
    assert httpguard.parse_origins(None) == []
    assert httpguard.parse_origins(" https://a.example , http://localhost:8000 ") == [
        "https://a.example", "http://localhost:8000"]


@pytest.mark.parametrize("bad", ["*", "https://a.example,*", "ftp://a.example",
                                 "https://a.example/", "a.example", "https://"])
def test_bad_origins_stop_startup(bad):
    with pytest.raises(ValueError):
        httpguard.parse_origins(bad)


@pytest.fixture
def guarded():
    from fastapi.testclient import TestClient
    app = FastAPI()
    httpguard.install(app, ["https://app.example"])

    @app.get("/ping")
    def ping():
        return {"ok": True}

    return TestClient(app)


def test_only_the_listed_origin_gets_a_cors_header(guarded):
    ok = guarded.get("/ping", headers={"Origin": "https://app.example"})
    assert ok.headers["access-control-allow-origin"] == "https://app.example"
    other = guarded.get("/ping", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_preflight_allows_only_what_the_app_needs(guarded):
    r = guarded.options("/ping", headers={
        "Origin": "https://app.example",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    })
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "https://app.example"
    assert "DELETE" not in r.headers["access-control-allow-methods"]
    assert "access-control-allow-credentials" not in r.headers


def test_install_also_applies_the_size_limit(guarded, monkeypatch):
    monkeypatch.setattr(httpguard, "max_body_bytes", 10)
    assert guarded.post("/ping", content=b"x" * 11).status_code == 413
