"""Phase 2.4: an approval left 'executing' by a crash is marked failed, never run again."""
import uuid
from datetime import datetime, timedelta, timezone

import approvals


def _ago(minutes):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


def _row(fake_db, user_id, status="executing", decided_minutes_ago=30, **extra):
    row = {
        "id": str(uuid.uuid4()), "user_id": user_id, "action_type": "task.create",
        "payload": {"title": "secret-title-123"}, "payload_hash": "h", "risk": "moderate",
        "summary": "Create task: secret-title-123", "status": status,
        "correlation_id": str(uuid.uuid4()), "expires_at": _ago(-60),
        "decided_at": _ago(decided_minutes_ago) if decided_minutes_ago is not None else None,
    }
    row.update(extra)
    fake_db.insert("approvals", row)
    return row


def _owner(user_id):
    return {"user_id": user_id, "device_id": str(uuid.uuid4())}


def _status(fake_db, row):
    return next(r for r in fake_db.approvals if r["id"] == row["id"])


def test_a_long_stuck_approval_is_marked_failed_as_interrupted(fake_db):
    user_id = str(uuid.uuid4())
    row = _row(fake_db, user_id, decided_minutes_ago=30)
    assert approvals.recover_stuck(_owner(user_id)) == 1
    stored = _status(fake_db, row)
    assert stored["status"] == "failed"
    assert stored["result"] == {"error": "interrupted"}


def test_it_is_audited_with_ids_only(fake_db):
    user_id = str(uuid.uuid4())
    row = _row(fake_db, user_id)
    approvals.recover_stuck(_owner(user_id))
    (event,) = fake_db.audits_of("approval_interrupted")
    assert event["detail"] == {"approval_id": row["id"], "action": "task.create",
                               "correlation_id": row["correlation_id"]}
    assert "secret-title-123" not in str(fake_db.audit_rows)


def test_a_recent_executing_approval_is_left_alone(fake_db):
    user_id = str(uuid.uuid4())
    row = _row(fake_db, user_id, decided_minutes_ago=1)   # may still be running
    assert approvals.recover_stuck(_owner(user_id)) == 0
    assert _status(fake_db, row)["status"] == "executing"
    assert fake_db.audits_of("approval_interrupted") == []


def test_no_decision_time_falls_back_to_the_creation_time(fake_db):
    user_id = str(uuid.uuid4())
    row = _row(fake_db, user_id, decided_minutes_ago=None, created_at=_ago(60))
    assert approvals.recover_stuck(_owner(user_id)) == 1
    assert _status(fake_db, row)["status"] == "failed"


def test_other_statuses_and_other_owners_are_untouched(fake_db):
    mine, someone_else = str(uuid.uuid4()), str(uuid.uuid4())
    rows = [_row(fake_db, mine, status=s) for s in ("pending", "executed", "failed", "rejected")]
    theirs = _row(fake_db, someone_else)
    assert approvals.recover_stuck(_owner(mine)) == 0
    assert [_status(fake_db, r)["status"] for r in rows] == ["pending", "executed", "failed", "rejected"]
    assert _status(fake_db, theirs)["status"] == "executing"


def test_if_it_finished_in_the_meantime_nothing_is_changed_or_audited(fake_db, monkeypatch):
    user_id = str(uuid.uuid4())
    _row(fake_db, user_id)
    monkeypatch.setattr(approvals, "_transition", lambda *a, **k: False)   # someone else won
    assert approvals.recover_stuck(_owner(user_id)) == 0
    assert fake_db.audits_of("approval_interrupted") == []


def test_listing_approvals_cleans_up_first(client, owner_token, fake_db):
    token, user_id, _ = owner_token
    row = _row(fake_db, user_id)
    r = client.get("/approvals?status=failed", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert [a["id"] for a in r.json()["approvals"]] == [row["id"]]
