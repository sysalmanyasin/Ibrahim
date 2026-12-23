"""Monthly usage counter (Phase 2.1).

Kept in the database (table usage_monthly: one row per owner per UTC month), so a
restart or a rebuilt server cannot reset it. A change is made only if the row still
holds the numbers we just read, so two requests at the same moment cannot lose a count.
"""
import logging
import os
from datetime import datetime, timezone

from fastapi import HTTPException

import db

log = logging.getLogger("ibrahim")
LIMIT = int(os.environ.get("IBRAHIM_MONTHLY_LIMIT", "500"))
MAX_TRIES = 5


def _month():
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _where(user_id, month):
    return {"user_id": f"eq.{user_id}", "month": f"eq.{month}"}


def allowed(user_id):
    """True while this month's request count is below the limit.

    If the database cannot be read this raises, and the chat is refused: no
    guessing the owner is under the limit.
    """
    rows = db.select("usage_monthly", {**_where(user_id, _month()), "select": "requests"})
    return (rows[0]["requests"] if rows else 0) < LIMIT


def record(user_id, tokens):
    """Count one request and its tokens. Returns {"requests": n, "tokens": n}."""
    tokens = tokens or 0
    month = _month()
    for _ in range(MAX_TRIES):
        rows = db.select("usage_monthly", {**_where(user_id, month), "select": "requests,tokens"})
        if not rows:
            try:
                db.insert("usage_monthly", {
                    "user_id": user_id, "month": month, "requests": 1, "tokens": tokens,
                })
            except HTTPException:
                continue  # another request created the row first: read it and add to it
            return {"requests": 1, "tokens": tokens}
        old = rows[0]
        done = db.update(
            "usage_monthly",
            {**_where(user_id, month), "requests": f"eq.{old['requests']}"},  # only if unchanged
            {"requests": old["requests"] + 1, "tokens": old["tokens"] + tokens,
             "updated_at": datetime.now(timezone.utc).isoformat()},
        )
        if done:
            return {"requests": old["requests"] + 1, "tokens": old["tokens"] + tokens}
    raise RuntimeError("usage_record_conflict")


def summary(user_id):
    month = _month()
    rows = db.select("usage_monthly", {**_where(user_id, month), "select": "requests,tokens"})
    row = rows[0] if rows else {"requests": 0, "tokens": 0}
    return {"month": month, "requests": row["requests"], "tokens": row["tokens"], "limit": LIMIT}
