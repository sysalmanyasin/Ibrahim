"""Tasks (Phase 3.2): the owner's to-do list.

Ibrahim never writes a task directly. Creating and completing are registered
actions (moderate risk), so each one waits in the approval queue until the
owner says yes. Reading the list is a plain owner-only endpoint.
"""
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import Field, field_validator

import actions
import auth
import db
from actions import ActionInput, ActionSpec, MODERATE

router = APIRouter(prefix="/tasks", tags=["tasks"])

LIST_COLUMNS = "id,title,notes,due_at,status,created_at,completed_at"


class TaskCreate(ActionInput):
    title: str = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    due_at: str | None = Field(default=None, max_length=40)

    @field_validator("due_at")
    @classmethod
    def _real_datetime_with_zone(cls, v):
        if v is None:
            return v
        try:
            when = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("due_at must be an ISO date and time")
        if when.tzinfo is None:
            raise ValueError("due_at must include a time zone")
        return v


class TaskComplete(ActionInput):
    task_id: uuid.UUID


def _create(user_id, p):
    task_id = str(uuid.uuid4())
    db.insert("tasks", {
        "id": task_id, "user_id": user_id, "title": p.title,
        "notes": p.notes, "due_at": p.due_at,
    })
    return {"task_id": task_id}


def _complete(user_id, p):
    # One conditional update: only my own, only if still open.
    rows = db.update("tasks", {
        "id": f"eq.{p.task_id}", "user_id": f"eq.{user_id}", "status": "eq.open",
    }, {"status": "done", "completed_at": datetime.now(timezone.utc).isoformat()})
    if not rows:
        raise LookupError("task_not_found")
    return {"task_id": str(p.task_id)}


def _summarize_create(p):
    due = f" (due {p.due_at})" if p.due_at else ""
    return f"Create task: {p.title}{due}"


def register_actions():
    """Safe to call more than once."""
    for spec in (
        ActionSpec("task.create", MODERATE, TaskCreate, _create, _summarize_create),
        ActionSpec("task.complete", MODERATE, TaskComplete, _complete,
                   lambda p: f"Mark task {p.task_id} as done"),
    ):
        if actions.get(spec.name) is None:
            actions.register(spec)


@router.get("")
def list_tasks(status: Literal["open", "done"] = "open", limit: int = Query(50, ge=1, le=200),
               owner=Depends(auth.require_owner)):
    rows = db.select("tasks", {
        "user_id": f"eq.{owner['user_id']}", "status": f"eq.{status}",
        "select": LIST_COLUMNS, "order": "created_at.desc", "limit": str(limit),
    })
    return {"tasks": rows}
