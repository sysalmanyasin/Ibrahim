"""Phase 2.6: /health says "ok" and nothing else (no versions, paths or settings)."""


def test_health_reveals_nothing_but_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
