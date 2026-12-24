"""Phase 6.2: send due reminders. Called every 5 minutes by Supabase's scheduler.

The scheduler proves itself with a secret that the database generated and keeps
in job_secrets, so nobody has to copy it anywhere.
"""
import hmac
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Header, HTTPException

import db
import push

router = APIRouter(prefix="/jobs", tags=["jobs"])

TOO_OLD = timedelta(hours=24)   # a day late is no longer a reminder
PER_RUN = 50


def _check(given):
    if given:
        rows = db.select("job_secrets", {"name": "eq.due_reminders", "select": "secret"})
        if rows and hmac.compare_digest(rows[0]["secret"].encode(), given.encode()):
            return
    raise HTTPException(status_code=401, detail="Not allowed")


def _phones(user_id):
    """The owner's subscribed, unrevoked devices, one per push address."""
    rows = db.select("devices", {"user_id": f"eq.{user_id}", "revoked_at": "is.null",
                                 "select": "id,push_subscription"})
    return list({r["push_subscription"]["endpoint"]: r
                 for r in rows if r.get("push_subscription")}.values())


@router.post("/due-reminders")
def due_reminders(x_job_secret: str | None = Header(default=None)):
    _check(x_job_secret)
    now = datetime.now(timezone.utc)
    due = db.select("reminders", {
        "status": "eq.pending", "notified_at": "is.null", "remind_at": f"lte.{now.isoformat()}",
        "select": "id,user_id,text,remind_at", "order": "remind_at.desc", "limit": str(PER_RUN),
    })
    sent = 0
    for reminder in due:
        if datetime.fromisoformat(reminder["remind_at"].replace("Z", "+00:00")) < now - TOO_OLD:
            continue
        phones = _phones(reminder["user_id"])
        if not phones:
            continue
        mine = {"id": f"eq.{reminder['id']}"}
        # Claim it first, so two overlapping runs cannot both send it.
        if not db.update("reminders", {**mine, "status": "eq.pending", "notified_at": "is.null"},
                         {"notified_at": now.isoformat()}):
            continue
        results = [push.deliver({"id": f"eq.{p['id']}"}, p["push_subscription"],
                                "Reminder", reminder["text"]) for p in phones]
        if any(results):
            sent += 1
            db.audit("reminder_notified", user_id=reminder["user_id"],
                     detail={"reminder_id": reminder["id"]})
        else:
            db.update("reminders", mine, {"notified_at": None})  # try again next run
    return {"sent": sent}
