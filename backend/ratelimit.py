"""A small in-memory rate limiter (Phase 2.5).

Used on /auth/login and /auth/refresh to slow down guessing. It lives in this
process only: a restart clears it, which is fine for a single-owner backend
with one worker. Blocked attempts are not recorded, so they never extend a block.
"""
import ipaddress
import math
import os
import threading
import time
from collections import deque

from fastapi import HTTPException, Request

DEFAULT_AUTH_PER_MINUTE = 10
FAILURES_PER_MINUTE = 30  # from everyone together


class SlidingWindow:
    """Allow at most `limit` attempts per key in any `window` seconds."""

    def __init__(self, limit, window, clock=time.monotonic, max_keys=10_000):
        self.limit = limit
        self.window = window
        self.max_keys = max_keys
        self._clock = clock
        self._hits = {}
        self._lock = threading.Lock()

    def _forget_old(self, now):
        for key in list(self._hits):
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if not hits:
                del self._hits[key]

    def check(self, key):
        """True if the attempt is allowed (and records it), False if blocked."""
        with self._lock:
            now = self._clock()
            self._forget_old(now)
            hits = self._hits.get(key)
            if hits is not None and len(hits) >= self.limit:
                return False
            if hits is None:
                while len(self._hits) >= self.max_keys:
                    del self._hits[next(iter(self._hits))]  # drop the oldest client
                hits = self._hits[key] = deque()
            hits.append(now)
            return True

    def retry_after(self, key):
        """Whole seconds until this key may try again (at least 1)."""
        with self._lock:
            now = self._clock()
            hits = self._hits.get(key)
            if not hits:
                return 1
            return max(1, math.ceil(hits[0] + self.window - now))

    def __len__(self):
        return len(self._hits)


def _per_minute():
    value = int(os.environ.get("IBRAHIM_AUTH_RATE_PER_MINUTE", DEFAULT_AUTH_PER_MINUTE))
    if value < 1:
        raise ValueError("IBRAHIM_AUTH_RATE_PER_MINUTE must be 1 or more")
    return value


auth_limiter = SlidingWindow(limit=_per_minute(), window=60)


failure_limiter = SlidingWindow(limit=FAILURES_PER_MINUTE, window=60)


def visitor_address(request):
    """The address to count attempts against.

    On Render, requests arrive through Cloudflare, which sets CF-Connecting-IP to the
    real visitor and refuses a request that tries to send its own (checked on the live
    service, 22 Dec 2026: 403, error 1000). Anywhere else the header is ignored.
    """
    if os.environ.get("RENDER") == "true":
        value = request.headers.get("cf-connecting-ip", "")
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            pass
    return request.client.host if request.client else None


def client_key(host):
    """What counts as 'the same client'.

    An IPv6 visitor owns a whole /64 network (billions of addresses), so the network is
    counted, not the single address; otherwise one person could change the last half of
    the address to get unlimited budgets. An IPv4 address written the IPv6 way
    (::ffff:1.2.3.4) is the same client as the plain IPv4 address.
    """
    if not host:
        return "unknown"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host
    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


def auth_limit(request: Request):
    """FastAPI dependency for the auth endpoints. Answers 429 when over the limit."""
    key = client_key(visitor_address(request))
    if not auth_limiter.check(key):
        raise HTTPException(
            status_code=429, detail="Too many attempts, wait a minute",
            headers={"Retry-After": str(auth_limiter.retry_after(key))},
        )
