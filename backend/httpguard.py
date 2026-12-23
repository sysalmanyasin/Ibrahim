"""Two guards at the front door (Phase 2.2 and 2.3).

1. A size limit on request bodies, so nobody can send the backend a huge body.
2. A strict list of web origins that may call the API from a browser (CORS).
   The default is an empty list, which means no other website gets access.
   The wildcard "*" is refused on purpose.
"""
import os
import re

from starlette.middleware.cors import CORSMiddleware

DEFAULT_MAX_BODY_BYTES = 65536
max_body_bytes = int(os.environ.get("IBRAHIM_MAX_BODY_BYTES", DEFAULT_MAX_BODY_BYTES))

_ORIGIN = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d{1,5})?$")


def parse_origins(raw):
    """'https://a.example, http://localhost:8000' -> ['https://a.example', ...]."""
    origins = [o.strip() for o in (raw or "").split(",") if o.strip()]
    for origin in origins:
        if not _ORIGIN.match(origin):
            raise ValueError(
                f"Bad origin {origin!r}: use the form https://host or http://host:port "
                "(no '*', no path, no trailing slash)"
            )
    return origins


def origins_from_env():
    return parse_origins(os.environ.get("IBRAHIM_ALLOWED_ORIGINS"))


async def _too_large(send):
    body = b'{"detail":"Request too large"}'
    await send({"type": "http.response.start", "status": 413, "headers": [
        (b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
    ]})
    await send({"type": "http.response.body", "body": body})


class BodySizeLimit:
    """Refuses a request body bigger than max_body_bytes with 413, before the app sees it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = max_body_bytes
        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None:
            try:
                too_big = int(declared) > limit
            except ValueError:
                too_big = True
            if too_big:
                return await _too_large(send)
        chunks, total = [], 0
        while True:  # bodies here are small, so read it all, counting as we go
            message = await receive()
            if message["type"] != "http.request":
                return
            chunks.append(message.get("body", b""))
            total += len(chunks[-1])
            if total > limit:
                return await _too_large(send)
            if not message.get("more_body", False):
                break
        replayed = False

        async def replay():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


SECURITY_HEADERS = [
    (b"content-security-policy",
     b"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
     b"font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; "
     b"form-action 'none'; frame-ancestors 'none'"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"strict-transport-security", b"max-age=31536000"),
]


class SecurityHeaders:
    """Strict headers on every response. Nothing but the app's own files may be cached."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        cache = b"no-cache" if path == "/" or path.startswith("/web/") else b"no-store"

        supabase = os.environ.get("SUPABASE_URL", "").rstrip("/")
        headers = SECURITY_HEADERS
        if supabase.startswith("https://"):
            own = b"connect-src 'self'"
            headers = [(k, v.replace(own, own + b" " + supabase.encode())) for k, v in headers]

        async def add_headers(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + headers + [
                    (b"cache-control", cache)]
            await send(message)

        await self.app(scope, receive, add_headers)


def install(app, origins):
    app.add_middleware(BodySizeLimit)
    if origins:
        app.add_middleware(
            CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
            allow_credentials=False, max_age=600,
        )
    app.add_middleware(SecurityHeaders)  # added last, so it wraps everything
