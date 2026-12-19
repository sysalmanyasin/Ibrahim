"""Tiny Supabase REST helper. Backend-only, uses the secret key."""
import logging
import os

import httpx
from fastapi import HTTPException

log = logging.getLogger("ibrahim")
_client = httpx.Client(timeout=10.0)


class DBError(HTTPException):
    def __init__(self):
        super().__init__(status_code=503, detail="Database unavailable")


def _call(method, table, params=None, body=None, prefer=None):
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SECRET_KEY", "")
    if not url or not key:
        log.error("db error=env_missing")
        raise DBError()
    # New-format secret keys go on the apikey header ONLY, never Authorization.
    headers = {"apikey": key}
    if prefer:
        headers["Prefer"] = prefer
    try:
        r = _client.request(
            method, f"{url}/rest/v1/{table}",
            params=params, json=body, headers=headers,
        )
    except httpx.HTTPError:
        log.error("db error=unreachable table=%s", table)
        raise DBError()
    if r.status_code >= 400:
        log.error("db error=status_%d table=%s", r.status_code, table)
        raise DBError()
    return r.json() if r.content else None


def select(table, params):
    return _call("GET", table, params=params)


def insert(table, row):
    _call("POST", table, body=row, prefer="return=minimal")


def update(table, filters, values):
    return _call("PATCH", table, params=filters, body=values,
                 prefer="return=representation")


def audit(event_type, user_id=None, device_id=None, detail=None):
    """Best-effort audit row. Never put tokens or message text in detail."""
    try:
        insert("audit_events", {
            "event_type": event_type,
            "user_id": str(user_id) if user_id else None,
            "device_id": str(device_id) if device_id else None,
            "detail": detail or {},
        })
    except HTTPException:
        log.warning("audit write failed type=%s", event_type)
