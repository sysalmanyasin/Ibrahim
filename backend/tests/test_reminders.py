"""Phase 3.1: reminders, created and cancelled only through the approval engine."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

import actions
import approvals
import policy
import reminders


@pytest.fixture(autouse=True)
def engine(monkeypatch):
    monkeypatch.setattr(actions, "_REGISTRY", {})
    monkeypatch.delenv("IBRAHIM_DENY_ACTIONS", raising=False)
    monkeypatch.setattr(policy, "_state", {"loaded": False, "deny": frozenset(), "error": False})
    policy.configure(deny=[])
    reminders.register_actions()


@pytest.fixture
def me(owner_token):
    _, user_id, device_id = owner_token
    return {"user_id": user_id, "device_id": device_id}


def _h(owner_token):
    return {"Authorization": f"Bearer {owner_token[0]}"}


def _in(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def _propose_and_approve(client, owner_token, me, action, payload):
    out = approvals.submit(me, action, payload)
    assert out["decision"] == "ask", out
    r = client.post(f"/approvals/{out['approval_id']}/approve", headers=_h(owner_token))
    return out["approval_id"], r


def _make(fake_db, user_id, text="Call the supplier", when=None, status="pending"):
    rid = str(uuid.uuid4())
    fake_db.insert("reminders", {"id": rid, "user_id": user_id, "text": text,
                                 "remind_at": when or _in(5), "status": status})
    return rid


# ---- registration ------------------------------------------------------------

def test_reminder_actions_need_approval_and_have_the_right_ceilings():
    create, cancel = actions.get("reminder.create"), actions.get("reminder.cancel")
    assert create.risk == "moderate" and create.max_level == 3   # may be promoted later (ROADMAP 4A)
    assert cancel.risk == "moderate" and cancel.max_level == 2


def test_register_actions_can_be_called_twice():
    reminders.register_actions()
    assert actions.get("reminder.create") is not None


# ---- create ------------------------------------------------------------------

def test_proposing_creates_nothing_until_approved(fake_db, me):
    out = approvals.submit(me, "reminder.create", {"text": "Call the supplier", "remind_at": _in(5)})
    assert out["decision"] == "ask" and fake_db.reminders == []
    assert "Call the supplier" in fake_db.approvals[0]["summary"]


def test_approving_creates_the_reminder_for_the_owner(client, fake_db, owner_token, me):
    when = _in(5)
    _, r = _propose_and_approve(client, owner_token, me, "reminder.create",
                                {"text": "Call the supplier", "remind_at": when})
    assert r.status_code == 200
    row = fake_db.reminders[0]
    assert row["user_id"] == me["user_id"] and row["status"] == "pending"
    assert row["text"] == "Call the supplier" and row["remind_at"] == when


def test_rejecting_creates_nothing(client, fake_db, owner_token, me):
    out = approvals.submit(me, "reminder.create", {"text": "x", "remind_at": _in(2)})
    r = client.post(f"/approvals/{out['approval_id']}/reject", headers=_h(owner_token))
    assert r.status_code == 200 and fake_db.reminders == []


def test_audit_shows_each_step_without_reminder_text(client, fake_db, owner_token, me):
    _propose_and_approve(client, owner_token, me, "reminder.create",
                         {"text": "Private appointment", "remind_at": _in(3)})
    assert [a["event_type"] for a in fake_db.audit_rows] == ["approval_proposed", "approval_executed"]
    assert "Private appointment" not in str(fake_db.audit_rows)


@pytest.mark.parametrize("payload", [
    {},
    {"text": "x"},                                                   # no time
    {"remind_at": "2099-01-01T00:00:00+00:00"},                       # no text
    {"text": "", "remind_at": "2099-01-01T00:00:00+00:00"},
    {"text": "x" * 301, "remind_at": "2099-01-01T00:00:00+00:00"},
    {"text": "ok", "remind_at": "tomorrow morning"},
    {"text": "ok", "remind_at": "2099-01-01T09:00:00"},               # no time zone
    {"text": "ok", "remind_at": "2020-01-01T09:00:00+00:00"},         # in the past
    {"text": "ok", "remind_at": "2999-01-01T09:00:00+00:00"},         # too far ahead
    {"text": "ok", "remind_at": "2099-01-01T00:00:00+00:00", "user_id": "someone-else"},
    {"text": "ok", "remind_at": "2099-01-01T00:00:00+00:00", "status": "cancelled"},
])
def test_bad_reminder_input_is_denied_and_stores_nothing(fake_db, me, payload):
    out = approvals.submit(me, "reminder.create", payload)
    assert out == {"decision": "deny", "reason": "invalid_payload"}
    assert fake_db.reminders == [] and fake_db.approvals == []


def test_a_time_that_passes_before_approval_fails_cleanly(client, fake_db, owner_token, me):
    soon = (datetime.now(timezone.utc) + timedelta(seconds=1)).isoformat()
    out = approvals.submit(me, "reminder.create", {"text": "x", "remind_at": soon})
    assert out["decision"] == "ask"
    import time
    time.sleep(1.2)
    r = client.post(f"/approvals/{out['approval_id']}/approve", headers=_h(owner_token))
    # The engine re-checks the input at execution time: a stale time is refused.
    assert r.status_code == 403 and fake_db.reminders == []
    assert fake_db.approvals[0]["status"] == "failed"


def test_a_cap_on_pending_reminders_stops_spam(client, fake_db, owner_token, me, monkeypatch):
    monkeypatch.setattr(reminders, "MAX_PENDING", 2)
    _make(fake_db, me["user_id"])
    _make(fake_db, me["user_id"])
    _make(fake_db, str(uuid.uuid4()))          # someone else's do not count
    _, r = _propose_and_approve(client, owner_token, me, "reminder.create",
                                {"text": "third", "remind_at": _in(9)})
    assert r.status_code == 500
    assert len([x for x in fake_db.reminders if x["user_id"] == me["user_id"]]) == 2


def test_cancelled_reminders_do_not_count_toward_the_cap(client, fake_db, owner_token, me, monkeypatch):
    monkeypatch.setattr(reminders, "MAX_PENDING", 1)
    _make(fake_db, me["user_id"], status="cancelled")
    _, r = _propose_and_approve(client, owner_token, me, "reminder.create",
                                {"text": "ok", "remind_at": _in(9)})
    assert r.status_code == 200


# ---- cancel ------------------------------------------------------------------

def test_cancel_marks_my_pending_reminder_cancelled(client, fake_db, owner_token, me):
    rid = _make(fake_db, me["user_id"])
    _, r = _propose_and_approve(client, owner_token, me, "reminder.cancel", {"reminder_id": rid})
    assert r.status_code == 200 and fake_db.reminders[0]["status"] == "cancelled"


def test_cannot_cancel_someone_elses_reminder(client, fake_db, owner_token, me):
    rid = _make(fake_db, str(uuid.uuid4()))
    _, r = _propose_and_approve(client, owner_token, me, "reminder.cancel", {"reminder_id": rid})
    assert r.status_code == 500 and fake_db.reminders[0]["status"] == "pending"
    assert fake_db.approvals[0]["status"] == "failed"


def test_cancelling_a_missing_or_already_cancelled_reminder_fails_cleanly(client, fake_db, owner_token, me):
    _, r = _propose_and_approve(client, owner_token, me, "reminder.cancel",
                                {"reminder_id": str(uuid.uuid4())})
    assert r.status_code == 500
    rid = _make(fake_db, me["user_id"], status="cancelled")
    _, r = _propose_and_approve(client, owner_token, me, "reminder.cancel", {"reminder_id": rid})
    assert r.status_code == 500


def test_reminder_id_must_be_a_uuid(fake_db, me):
    assert approvals.submit(me, "reminder.cancel", {"reminder_id": "1 or 1=1"}) == \
        {"decision": "deny", "reason": "invalid_payload"}


# ---- listing -----------------------------------------------------------------

def test_list_shows_only_my_pending_reminders_soonest_first(client, fake_db, owner_token, me):
    later = _make(fake_db, me["user_id"], "later", "2099-02-01T00:00:00+00:00")
    sooner = _make(fake_db, me["user_id"], "sooner", "2099-01-01T00:00:00+00:00")
    _make(fake_db, me["user_id"], "gone", "2099-01-15T00:00:00+00:00", status="cancelled")
    _make(fake_db, str(uuid.uuid4()), "theirs", "2099-01-02T00:00:00+00:00")
    body = client.get("/reminders", headers=_h(owner_token)).json()
    assert [x["id"] for x in body["reminders"]] == [sooner, later]
    assert all("user_id" not in x for x in body["reminders"])
    cancelled = client.get("/reminders?status=cancelled", headers=_h(owner_token)).json()
    assert [x["text"] for x in cancelled["reminders"]] == ["gone"]


def test_list_rejects_unknown_status(client, owner_token):
    assert client.get("/reminders?status=all", headers=_h(owner_token)).status_code == 422


def test_listing_needs_login(client):
    assert client.get("/reminders").status_code == 401


def test_there_is_no_direct_create_endpoint(client, owner_token):
    r = client.post("/reminders", json={"text": "sneaky", "remind_at": _in(2)}, headers=_h(owner_token))
    assert r.status_code in (404, 405)


def test_end_to_end_create_then_list(client, fake_db, owner_token, me):
    _propose_and_approve(client, owner_token, me, "reminder.create",
                         {"text": "Pay the electricity bill", "remind_at": _in(30)})
    body = client.get("/reminders", headers=_h(owner_token)).json()
    assert [x["text"] for x in body["reminders"]] == ["Pay the electricity bill"]
