"""Phase 3.2: tasks, created and completed only through the approval engine."""
import uuid

import pytest

import actions
import approvals
import policy
import tasks


@pytest.fixture(autouse=True)
def engine(monkeypatch):
    monkeypatch.setattr(actions, "_REGISTRY", {})
    monkeypatch.delenv("IBRAHIM_DENY_ACTIONS", raising=False)
    monkeypatch.setattr(policy, "_state", {"loaded": False, "deny": frozenset(), "error": False})
    policy.configure(deny=[])
    tasks.register_actions()


@pytest.fixture
def me(owner_token):
    _, user_id, device_id = owner_token
    return {"user_id": user_id, "device_id": device_id}


def _h(owner_token):
    return {"Authorization": f"Bearer {owner_token[0]}"}


def _propose_and_approve(client, owner_token, me, action, payload):
    out = approvals.submit(me, action, payload)
    assert out["decision"] == "ask"
    r = client.post(f"/approvals/{out['approval_id']}/approve", headers=_h(owner_token))
    return out["approval_id"], r


# ---- registration ------------------------------------------------------------

def test_task_actions_need_approval_and_stay_at_level_two():
    for name in ("task.create", "task.complete"):
        spec = actions.get(name)
        assert spec.risk == "moderate" and spec.max_level == 2


def test_register_actions_can_be_called_twice():
    tasks.register_actions()
    assert actions.get("task.create") is not None


# ---- create ------------------------------------------------------------------

def test_proposing_a_task_creates_nothing_until_approved(fake_db, me):
    out = approvals.submit(me, "task.create", {"title": "Call the electrician"})
    assert out["decision"] == "ask"
    assert fake_db.tasks == []
    assert "Call the electrician" in fake_db.approvals[0]["summary"]


def test_approving_creates_the_task_for_the_owner(client, fake_db, owner_token, me):
    _, r = _propose_and_approve(client, owner_token, me, "task.create",
                                {"title": "Call the electrician", "notes": "Before Friday",
                                 "due_at": "2026-12-24T09:00:00+05:00"})
    assert r.status_code == 200
    assert len(fake_db.tasks) == 1
    t = fake_db.tasks[0]
    assert t["user_id"] == me["user_id"] and t["status"] == "open"
    assert t["title"] == "Call the electrician" and t["notes"] == "Before Friday"
    assert t["due_at"] == "2026-12-24T09:00:00+05:00"


def test_rejecting_creates_no_task(client, fake_db, owner_token, me):
    out = approvals.submit(me, "task.create", {"title": "Nope"})
    r = client.post(f"/approvals/{out['approval_id']}/reject", headers=_h(owner_token))
    assert r.status_code == 200 and fake_db.tasks == []


def test_audit_trail_shows_each_step_without_task_text(client, fake_db, owner_token, me):
    _propose_and_approve(client, owner_token, me, "task.create", {"title": "Private errand"})
    kinds = [a["event_type"] for a in fake_db.audit_rows]
    assert kinds == ["approval_proposed", "approval_executed"]
    assert "Private errand" not in str(fake_db.audit_rows)


@pytest.mark.parametrize("payload", [
    {},
    {"title": ""},
    {"title": "x" * 201},
    {"title": "ok", "notes": "n" * 2001},
    {"title": "ok", "user_id": str(uuid.uuid4())},   # cannot create for someone else
    {"title": "ok", "status": "done"},
    {"title": "ok", "due_at": "next tuesday"},
    {"title": "ok", "due_at": "2026-12-24T09:00:00"},   # no time zone
])
def test_bad_task_input_is_denied_and_stores_nothing(fake_db, me, payload):
    out = approvals.submit(me, "task.create", payload)
    assert out == {"decision": "deny", "reason": "invalid_payload"}
    assert fake_db.tasks == [] and fake_db.approvals == []


# ---- complete ----------------------------------------------------------------

def _make_task(fake_db, user_id, title="A task"):
    tid = str(uuid.uuid4())
    fake_db.insert("tasks", {"id": tid, "user_id": user_id, "title": title})
    return tid


def test_complete_marks_my_task_done(client, fake_db, owner_token, me):
    tid = _make_task(fake_db, me["user_id"])
    _, r = _propose_and_approve(client, owner_token, me, "task.complete", {"task_id": tid})
    assert r.status_code == 200
    t = fake_db.tasks[0]
    assert t["status"] == "done" and t["completed_at"]


def test_cannot_complete_someone_elses_task(client, fake_db, owner_token, me):
    other = str(uuid.uuid4())
    tid = _make_task(fake_db, other, "Not mine")
    _, r = _propose_and_approve(client, owner_token, me, "task.complete", {"task_id": tid})
    assert r.status_code == 500
    assert fake_db.tasks[0]["status"] == "open"
    assert fake_db.approvals[0]["status"] == "failed"


def test_completing_a_missing_or_done_task_fails_cleanly(client, fake_db, owner_token, me):
    _, r = _propose_and_approve(client, owner_token, me, "task.complete",
                                {"task_id": str(uuid.uuid4())})
    assert r.status_code == 500
    tid = _make_task(fake_db, me["user_id"])
    fake_db.tasks[0]["status"] = "done"
    _, r = _propose_and_approve(client, owner_token, me, "task.complete", {"task_id": tid})
    assert r.status_code == 500


def test_task_id_must_be_a_uuid(fake_db, me):
    out = approvals.submit(me, "task.complete", {"task_id": "1 or 1=1"})
    assert out == {"decision": "deny", "reason": "invalid_payload"}


# ---- listing -----------------------------------------------------------------

def test_list_shows_only_my_open_tasks_by_default(client, fake_db, owner_token, me):
    mine = _make_task(fake_db, me["user_id"], "Mine")
    done = _make_task(fake_db, me["user_id"], "Done one")
    _make_task(fake_db, str(uuid.uuid4()), "Theirs")
    fake_db.tasks[1]["status"] = "done"
    body = client.get("/tasks", headers=_h(owner_token)).json()
    assert [t["id"] for t in body["tasks"]] == [mine]
    assert all("user_id" not in t for t in body["tasks"])
    done_body = client.get("/tasks?status=done", headers=_h(owner_token)).json()
    assert [t["id"] for t in done_body["tasks"]] == [done]


def test_list_rejects_unknown_status(client, owner_token):
    assert client.get("/tasks?status=everything", headers=_h(owner_token)).status_code == 422


def test_listing_needs_login(client):
    assert client.get("/tasks").status_code == 401


def test_there_is_no_direct_create_endpoint(client, owner_token):
    r = client.post("/tasks", json={"title": "sneaky"}, headers=_h(owner_token))
    assert r.status_code in (404, 405)


def test_end_to_end_create_then_list(client, fake_db, owner_token, me):
    _propose_and_approve(client, owner_token, me, "task.create", {"title": "Buy dates"})
    body = client.get("/tasks", headers=_h(owner_token)).json()
    assert [t["title"] for t in body["tasks"]] == ["Buy dates"]
