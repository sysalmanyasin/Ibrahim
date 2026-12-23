"""Approval workflow (Phase 3): propose, ask the owner, execute once.

Statuses: pending -> executing -> executed | failed ; pending -> rejected | expired.
The jump from pending to executing is a single conditional update, so only one
request can ever win it. An action that reaches "executing" is never retried
automatically (a crash there needs a human look, which is safer than running
a consequential action twice).

Audit rows carry ids and reasons only, never the action's input.
"""
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

import actions
import auth
import db
import policy

log = logging.getLogger("ibrahim")
router = APIRouter(prefix="/approvals", tags=["approvals"])

TTL = timedelta(hours=int(os.environ.get("IBRAHIM_APPROVAL_TTL_HOURS", "24")))
EXECUTING_TIMEOUT = timedelta(minutes=10)  # longer than any action should take
STATUSES = ("pending", "executing", "executed", "failed", "rejected", "expired")


def _now():
    return datetime.now(timezone.utc)


def _parse_ts(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _audit(owner, event_type, detail):
    """Best effort. An audit problem must never change what the engine does."""
    try:
        db.audit(event_type, user_id=owner["user_id"],
                 device_id=owner["device_id"], detail=detail)
    except Exception:
        log.warning("audit write failed type=%s", event_type)


def _run(spec, user_id, payload):
    """Run a handler on a freshly validated copy of the stored input."""
    return spec.handler(user_id, spec.schema.model_validate(payload))


# Actions that point at an existing row: (table, payload key, columns the card shows).
TARGETS = {
    "task.complete": ("tasks", "task_id", "title,due_at"),
    "reminder.cancel": ("reminders", "reminder_id", "text,remind_at"),
}


def _target(user_id, row):
    """The owner's task or reminder behind an ID, or None if it cannot be found."""
    table, key, columns = TARGETS[row["action_type"]]
    found = db.select(table, {
        "id": f"eq.{row['payload'].get(key)}", "user_id": f"eq.{user_id}", "select": columns,
    })
    return found[0] if found else None


def submit(owner, action_type, payload):
    """Called by code (later: the agent loop) when something proposes an action.

    Returns a structured answer, never raises for a denial:
      {"decision": "allow", "status": "executed", "result": {...}}
      {"decision": "ask", "approval_id": "..."}
      {"decision": "deny", "reason": "..."}
    """
    d = policy.decide(action_type, payload)
    shown = action_type if isinstance(action_type, str) else "?"
    if d.verdict == policy.DENY:
        _audit(owner, "action_denied", {"action": shown[:80], "reason": d.reason})
        return {"decision": "deny", "reason": d.reason}

    if d.verdict == policy.ALLOW:
        try:
            result = _run(d.spec, owner["user_id"], d.payload)
        except Exception as e:
            _audit(owner, "action_failed", {"action": d.spec.name, "error": type(e).__name__})
            return {"decision": "allow", "status": "failed", "error": type(e).__name__}
        _audit(owner, "action_auto", {"action": d.spec.name, "risk": d.spec.risk})
        return {"decision": "allow", "status": "executed", "result": result}

    approval_id = str(uuid.uuid4())
    correlation_id = str(uuid.uuid4())
    db.insert("approvals", {
        "id": approval_id,
        "user_id": owner["user_id"],
        "requested_device_id": owner["device_id"],
        "action_type": d.spec.name,
        "payload": d.payload,
        "payload_hash": actions.canonical_hash(d.spec.name, d.payload),
        "risk": d.spec.risk,
        "summary": d.spec.summarize(d.spec.schema.model_validate(d.payload))[:300],
        "status": "pending",
        "correlation_id": correlation_id,
        "expires_at": (_now() + TTL).isoformat(),
    })
    _audit(owner, "approval_proposed", {
        "approval_id": approval_id, "action": d.spec.name,
        "risk": d.spec.risk, "correlation_id": correlation_id,
    })
    return {"decision": "ask", "approval_id": approval_id}


def _load(owner, approval_id):
    rows = db.select("approvals", {
        "id": f"eq.{approval_id}", "user_id": f"eq.{owner['user_id']}", "select": "*",
    })
    if not rows:
        raise HTTPException(status_code=404, detail="Approval not found")
    return rows[0]


def _transition(approval_id, user_id, from_status, values):
    """Change status only if it still is `from_status`. Returns True if we won."""
    rows = db.update("approvals", {
        "id": f"eq.{approval_id}", "user_id": f"eq.{user_id}", "status": f"eq.{from_status}",
    }, values)
    return bool(rows)


def expire_stale(owner):
    """No answer means no. Pending items past their deadline become 'expired'."""
    rows = db.select("approvals", {
        "user_id": f"eq.{owner['user_id']}", "status": "eq.pending",
        "select": "id,action_type,correlation_id,expires_at",
    })
    now = _now()
    for r in rows:
        if _parse_ts(r["expires_at"]) <= now and _transition(
            r["id"], owner["user_id"], "pending", {"status": "expired"}
        ):
            _audit(owner, "approval_expired", {
                "approval_id": r["id"], "action": r["action_type"],
                "correlation_id": r["correlation_id"],
            })


def recover_stuck(owner):
    """An approval left 'executing' by a crash is marked failed, never run again.

    Running a consequential action a second time could do real harm, so the safe
    answer is to fail it and let the owner ask again. Returns how many were marked.
    """
    rows = db.select("approvals", {
        "user_id": f"eq.{owner['user_id']}", "status": "eq.executing",
        "select": "id,action_type,correlation_id,decided_at,created_at",
    })
    cutoff = _now() - EXECUTING_TIMEOUT
    count = 0
    for r in rows:
        started = _parse_ts(r["decided_at"] or r["created_at"])
        if started <= cutoff and _transition(
            r["id"], owner["user_id"], "executing",
            {"status": "failed", "result": {"error": "interrupted"}},
        ):
            _audit(owner, "approval_interrupted", {
                "approval_id": r["id"], "action": r["action_type"],
                "correlation_id": r["correlation_id"],
            })
            count += 1
    return count


def approve(owner, approval_id):
    row = _load(owner, approval_id)
    base = {"approval_id": row["id"], "action": row["action_type"],
            "correlation_id": row["correlation_id"]}
    if row["status"] != "pending":
        raise HTTPException(status_code=409, detail=f"Approval is already {row['status']}")

    if _parse_ts(row["expires_at"]) <= _now():
        _transition(row["id"], owner["user_id"], "pending", {"status": "expired"})
        _audit(owner, "approval_expired", base)
        raise HTTPException(status_code=410, detail="Approval expired")

    if actions.canonical_hash(row["action_type"], row["payload"]) != row["payload_hash"]:
        _transition(row["id"], owner["user_id"], "pending",
                    {"status": "failed", "result": {"error": "payload_changed"}})
        _audit(owner, "approval_tampered", base)
        raise HTTPException(status_code=409, detail="Approval payload changed; refused")

    if not _transition(row["id"], owner["user_id"], "pending", {
        "status": "executing", "decided_at": _now().isoformat(),
        "decided_device_id": owner["device_id"],
    }):
        raise HTTPException(status_code=409, detail="Approval was decided by another request")

    # The world may have changed since it was proposed: check the rules again.
    d = policy.decide(row["action_type"], row["payload"])
    if d.verdict == policy.DENY:
        _transition(row["id"], owner["user_id"], "executing",
                    {"status": "failed", "result": {"error": d.reason}})
        _audit(owner, "action_denied", {**base, "reason": d.reason})
        if row["action_type"] == "reminder.create" and d.reason == "invalid_payload":
            raise HTTPException(status_code=403, detail="That time has already passed. Please ask again")
        raise HTTPException(status_code=403, detail=f"No longer allowed: {d.reason}")

    try:
        result = _run(d.spec, owner["user_id"], d.payload)
    except Exception as e:
        _transition(row["id"], owner["user_id"], "executing",
                    {"status": "failed", "result": {"error": type(e).__name__}})
        _audit(owner, "approval_failed", {**base, "error": type(e).__name__})
        raise HTTPException(status_code=500, detail="Action failed")

    _transition(row["id"], owner["user_id"], "executing", {
        "status": "executed", "result": result, "executed_at": _now().isoformat(),
    })
    _audit(owner, "approval_executed", base)
    return {"id": row["id"], "status": "executed", "result": result}


def reject(owner, approval_id):
    row = _load(owner, approval_id)
    if not _transition(row["id"], owner["user_id"], "pending", {
        "status": "rejected", "decided_at": _now().isoformat(),
        "decided_device_id": owner["device_id"],
    }):
        raise HTTPException(status_code=409, detail=f"Approval is already {row['status']}")
    _audit(owner, "approval_rejected", {
        "approval_id": row["id"], "action": row["action_type"],
        "correlation_id": row["correlation_id"],
    })
    return {"id": row["id"], "status": "rejected"}


@router.get("")
def list_approvals(
    status: Literal["pending", "executing", "executed", "failed", "rejected", "expired"] = "pending",
    owner=Depends(auth.require_owner),
):
    expire_stale(owner)
    recover_stuck(owner)
    rows = db.select("approvals", {
        "user_id": f"eq.{owner['user_id']}", "status": f"eq.{status}",
        "select": "id,action_type,summary,risk,status,payload,result,"
                  "created_at,expires_at,decided_at,executed_at",
        "order": "created_at.desc", "limit": "50",
    })
    for row in rows:
        if row["action_type"] in TARGETS:
            row["target"] = _target(owner["user_id"], row)
    return {"approvals": rows}


class Proposal(BaseModel):
    # Only the owner's own list changes. Anything else has no door from the app.
    action_type: Literal["task.create", "task.complete", "reminder.create", "reminder.cancel"]
    payload: dict


@router.post("/propose")
def propose_endpoint(req: Proposal, owner=Depends(auth.require_owner)):
    """Queue a change the owner asked for. It runs only when approved."""
    d = submit(owner, req.action_type, req.payload)
    if d["decision"] != "ask":
        status = 422 if d.get("reason") == "invalid_payload" else 403
        raise HTTPException(status_code=status, detail=(
            "Check the text and time" if status == 422 else "This action is turned off"))
    return _load(owner, d["approval_id"])


@router.post("/{approval_id}/approve")
def approve_endpoint(approval_id: uuid.UUID, owner=Depends(auth.require_owner)):
    return approve(owner, str(approval_id))


@router.post("/{approval_id}/reject")
def reject_endpoint(approval_id: uuid.UUID, owner=Depends(auth.require_owner)):
    return reject(owner, str(approval_id))
