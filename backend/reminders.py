"""Reminders (Phase 3.1): things Ibrahim should remind the owner about.

The server holds the reminders (ROADMAP rule 19); a phone later keeps only a
copy. Nothing here sends a message: delivery is Phase 5. Ibrahim never writes a
reminder directly. Creating and cancelling are registered actions (moderate
risk), so each waits in the approval queue until the owner says yes. Reading
the list is a plain owner-only endpoint.
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import Field, field_validator

import actions
import auth
import db
from actions import ActionInput, ActionSpec, MODERATE

router = APIRouter(prefix="/reminders", tags=["reminders"])

MAX_PENDING = 200                    # per owner; stops a runaway loop filling the list
MAX_AHEAD = timedelta(days=730)      # two years
LIST_COLUMNS = "id,text,remind_at,status,created_at"


class ReminderCreate(ActionInput):
    text: str = Field(min_length=1, max_length=300)
    remind_at: str = Field(max_length=40)

    @field_validator("remind_at")
    @classmethod
    def _future_time_with_zone(cls, v):
        try:
            when = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("remind_at must be an ISO date and time")
        if when.tzinfo is None:
            raise ValueError("remind_at must include a time zone")
        now = datetime.now(timezone.utc)
        if when <= now:
            raise ValueError("remind_at must be in the future")
        if when > now + MAX_AHEAD:
            raise ValueError("remind_at is too far ahead")
        return v


class ReminderCancel(ActionInput):
    reminder_id: uuid.UUID


def _create(user_id, p):
    pending = db.select("reminders", {
        "user_id": f"eq.{user_id}", "status": "eq.pending", "select": "id",
    })
    if len(pending) >= MAX_PENDING:
        raise OverflowError("too_many_pending_reminders")
    reminder_id = str(uuid.uuid4())
    db.insert("reminders", {
        "id": reminder_id, "user_id": user_id, "text": p.text, "remind_at": p.remind_at,
    })
    return {"reminder_id": reminder_id}


def _cancel(user_id, p):
    # One conditional update: only my own, only if still pending.
    rows = db.update("reminders", {
        "id": f"eq.{p.reminder_id}", "user_id": f"eq.{user_id}", "status": "eq.pending",
    }, {"status": "cancelled"})
    if not rows:
        raise LookupError("reminder_not_found")
    return {"reminder_id": str(p.reminder_id)}


def register_actions():
    """Safe to call more than once."""
    for spec in (
        ActionSpec("reminder.create", MODERATE, ReminderCreate, _create,
                   lambda p: f"Remind you at {p.remind_at}: {p.text}", max_level=3),
        ActionSpec("reminder.cancel", MODERATE, ReminderCancel, _cancel,
                   lambda p: f"Cancel reminder {p.reminder_id}"),
    ):
        if actions.get(spec.name) is None:
            actions.register(spec)


@router.get("")
def list_reminders(status: Literal["pending", "cancelled"] = "pending",
                   limit: int = Query(50, ge=1, le=200), owner=Depends(auth.require_owner)):
    rows = db.select("reminders", {
        "user_id": f"eq.{owner['user_id']}", "status": f"eq.{status}",
        "select": LIST_COLUMNS, "order": "remind_at.asc", "limit": str(limit),
    })
    return {"reminders": rows}
