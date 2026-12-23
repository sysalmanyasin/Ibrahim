"""Phase 5: the approvals list names the task or reminder an action would touch."""
import uuid

import reminders
import tasks


def _pending(fake_db, user_id, action_type, payload):
    fake_db.approvals.append({
        "id": str(uuid.uuid4()), "user_id": user_id, "action_type": action_type,
        "payload": payload, "payload_hash": "x", "risk": "moderate", "summary": "s",
        "status": "pending", "correlation_id": str(uuid.uuid4()),
        "created_at": "2026-12-23T00:00:00+00:00", "expires_at": "2099-01-01T00:00:00+00:00",
    })


def _list(client, token):
    return client.get("/approvals", headers={"Authorization": f"Bearer {token}"}).json()["approvals"]


def test_complete_and_cancel_show_what_they_touch(client, fake_db, owner_token):
    token, user_id, _ = owner_token
    task_id, reminder_id = str(uuid.uuid4()), str(uuid.uuid4())
    fake_db.insert("tasks", {"id": task_id, "user_id": user_id, "title": "Call the bank",
                             "due_at": None, "status": "open"})
    fake_db.insert("reminders", {"id": reminder_id, "user_id": user_id, "text": "Pay rent",
                                 "remind_at": "2026-12-31T05:00:00+00:00", "status": "pending"})
    _pending(fake_db, user_id, "task.complete", {"task_id": task_id})
    _pending(fake_db, user_id, "reminder.cancel", {"reminder_id": reminder_id})
    shown = {a["action_type"]: a["target"] for a in _list(client, token)}
    assert shown["task.complete"]["title"] == "Call the bank"
    assert shown["reminder.cancel"]["text"] == "Pay rent"


def test_someone_elses_task_is_never_named(client, fake_db, owner_token):
    token, user_id, _ = owner_token
    task_id = str(uuid.uuid4())
    fake_db.insert("tasks", {"id": task_id, "user_id": str(uuid.uuid4()), "title": "Not yours",
                             "due_at": None, "status": "open"})
    _pending(fake_db, user_id, "task.complete", {"task_id": task_id})
    assert _list(client, token)[0]["target"] is None
