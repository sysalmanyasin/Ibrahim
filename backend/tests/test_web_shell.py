def test_home_serves_the_app(client):
    r = client.get("/")
    assert r.status_code == 200 and "Ibrahim" in r.text
    assert client.get("/web/app.js").status_code == 200
    assert client.get("/web/app.css").status_code == 200


def test_every_response_carries_strict_headers(client):
    for path in ("/", "/web/app.js", "/health", "/nowhere"):
        h = client.get(path).headers
        csp = h["content-security-policy"]
        assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp
        assert "unsafe" not in csp
        assert h["x-content-type-options"] == "nosniff"
        assert h["referrer-policy"] == "no-referrer"
        assert "max-age=" in h["strict-transport-security"]


def test_api_replies_are_never_stored(client):
    assert client.get("/health").headers["cache-control"] == "no-store"


def test_the_page_has_no_inline_script_or_style(client):
    page = client.get("/").text
    assert "<style" not in page and "style=" not in page
    assert page.count("<script") == page.count('<script src="/web/')
