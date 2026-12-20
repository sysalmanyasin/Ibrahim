"""Phase 3: the policy engine and the approval workflow."""
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import Field

import actions
import approvals
import db
import policy
from actions import ActionInput, ActionSpec


class Note(ActionInput):
    title: str = Field(min_length=1, max_length=100)


@pytest.fixture
def calls(monkeypatch):
    """A fresh registry with one action per risk level. Returns the handler call log."""
    monkeypatch.setattr(actions, "_REGISTRY", {})
    monkeypatch.delenv("IBRAHIM_DENY_ACTIONS", raising=False)
    monkeypatch.setattr(policy, "_state", {"loaded": False, "deny": frozenset(), "error": False})
    policy.configure(deny=[])
    log = []

    def handler(user_id, payload):
        log.append((user_id, payload.title))
        return {"noted": payload.title}

    def boom(user_id, payload):
        log.append((user_id, "boom"))
        raise RuntimeError("secret-internal-detail")

    summarize = lambda p: f"Note: {p.title}"
    for name, risk in [("test.read", "low"), ("test.write", "moderate"),
                       ("test.danger", "high"), ("test.never", "forbidden")]:
        actions.register(ActionSpec(name, risk, Note, handler, summarize))
    actions.register(ActionSpec("test.boom", "moderate", Note, boom, summarize))
    return log


@pytest.fixture
def me(owner_token):
    token, user_id, device_id = owner_token
    return {"user_id": user_id, "device_id": device_id}


def _headers(owner_token):
    return {"Authorization": f"Bearer {owner_token[0]}"}


def _only_approval(fake_db):
    assert len(fake_db.approvals) == 1
    return fake_db.approvals[0]


# ---- policy ------------------------------------------------------------------

def test_unknown_action_is_denied(calls):
    d = policy.decide("shell.run", {"cmd": "rm -rf /"})
    assert d.verdict == "deny" and d.reason == "unknown_action"


def test_forbidden_action_is_denied(calls):
    assert policy.decide("test.never", {"title": "x"}).reason == "forbidden"


@pytest.mark.parametrize("payload", [
    {}, {"title": ""}, {"title": 5}, {"title": "x" * 101},
    {"title": "ok", "extra": 1},
    {"title": "ok", "approved": True},
    {"title": "ok", "status": "approved"},
    "not a dict", None, ["title"],
])
def test_bad_payloads_are_denied(calls, payload):
    d = policy.decide("test.write", payload)
    assert d.verdict == "deny" and d.reason == "invalid_payload"


def test_risk_levels_map_to_decisions(calls):
    assert policy.decide("test.read", {"title": "a"}).verdict == "allow"
    assert policy.decide("test.write", {"title": "a"}).verdict == "ask"
    assert policy.decide("test.danger", {"title": "a"}).verdict == "ask"


def test_owner_deny_list_overrides_everything(calls):
    policy.configure(deny=["test.read", "test.write"])
    assert policy.decide("test.read", {"title": "a"}).reason == "disabled_by_owner"
    assert policy.decide("test.write", {"title": "a"}).verdict == "deny"
    assert policy.decide("test.danger", {"title": "a"}).verdict == "ask"


def test_settings_are_frozen_after_startup(calls, monkeypatch):
    # Changing the environment later (as a tool might) changes nothing.
    monkeypatch.setenv("IBRAHIM_DENY_ACTIONS", "test.read,test.write,test.danger")
    assert policy.decide("test.read", {"title": "a"}).verdict == "allow"
    policy.configure()  # only a restart (a new configure) picks it up
    assert policy.decide("test.read", {"title": "a"}).reason == "disabled_by_owner"


def test_unreadable_settings_close_the_gate(calls, monkeypatch):
    monkeypatch.setenv("IBRAHIM_DENY_ACTIONS", "test.write, Bad Name!")
    policy.configure()
    for name in ("test.read", "test.write", "test.danger", "nope"):
        d = policy.decide(name, {"title": "a"})
        assert d.verdict == "deny" and d.reason == "policy_unreadable"


def test_settings_never_loaded_means_deny_everything(calls, monkeypatch):
    monkeypatch.setattr(policy, "_state", {"loaded": False, "deny": frozenset(), "error": False})
    d = policy.decide("test.read", {"title": "a"})
    assert d.verdict == "deny" and d.reason == "policy_not_loaded"


def test_oversized_and_overnested_input_is_refused_not_guessed(calls):
    assert policy.decide("test.write", {"title": "x" * 25_000}).verdict == "deny"
    nested = {"title": "ok"}
    for _ in range(12):
        nested = {"a": nested}
    d = policy.decide("test.write", nested)
    assert d.verdict == "deny" and d.reason == "input_too_large"
    huge = {"title": "ok", "pad": ["y" * 1000 for _ in range(30)]}
    assert policy.decide("test.write", huge).reason == "input_too_large"


def test_non_json_payload_is_refused(calls):
    assert policy.decide("test.write", {"title": object()}).verdict == "deny"


def test_decision_carries_normalised_payload(calls):
    d = policy.decide("test.write", {"title": "  padded  "})
    assert d.payload == {"title": "padded"}


def test_hash_ignores_key_order_and_detects_change():
    a = actions.canonical_hash("x", {"a": 1, "b": [1, 2]})
    assert a == actions.canonical_hash("x", {"b": [1, 2], "a": 1})
    assert a != actions.canonical_hash("x", {"a": 2, "b": [1, 2]})
    assert a != actions.canonical_hash("y", {"a": 1, "b": [1, 2]})


def test_sensitive_categories_cannot_be_low_risk_or_above_level_2(calls):
    ok = lambda **kw: ActionSpec("t.ok", kw.pop("risk", "high"), Note,
                                 lambda u, p: {}, str, **kw)
    for category in actions.SENSITIVE:
        with pytest.raises(ValueError):
            actions.register(ok(category=category, risk="low"))
        with pytest.raises(ValueError):
            actions.register(ok(category=category, max_level=3))
        with pytest.raises(ValueError):
            actions.register(ok(category=category, max_level=4))
    with pytest.raises(ValueError):
        actions.register(ok(category="made_up"))
    with pytest.raises(ValueError):
        actions.register(ok(max_level=5))
    actions.register(ok(category="money", risk="high", max_level=2))   # fine
    assert actions.get("t.ok").max_level == 2


def test_general_actions_may_declare_a_higher_ceiling(calls):
    actions.register(ActionSpec("t.digest", "low", Note, lambda u, p: {}, str, max_level=3))
    assert actions.get("t.digest").max_level == 3


def test_registry_rejects_bad_risk_and_duplicates(calls):
    with pytest.raises(ValueError):
        actions.register(ActionSpec("test.odd", "medium", Note, lambda u, p: {}, str))
    with pytest.raises(ValueError):
        actions.register(ActionSpec("test.read", "low", Note, lambda u, p: {}, str))


# ---- submit -------------------------------------------------------------------

def test_ask_creates_pending_approval_and_runs_nothing(calls, me, fake_db):
    out = approvals.submit(me, "test.write", {"title": "buy milk"})
    assert out["decision"] == "ask"
    row = _only_approval(fake_db)
    assert out["approval_id"] == row["id"]
    assert calls == []
    assert row["status"] == "pending" and row["user_id"] == me["user_id"]
    assert row["risk"] == "moderate" and row["summary"] == "Note: buy milk"
    assert row["payload"] == {"title": "buy milk"}
    assert row["payload_hash"] == actions.canonical_hash("test.write", row["payload"])
    expires = datetime.fromisoformat(row["expires_at"])
    assert timedelta(hours=23) < expires - datetime.now(timezone.utc) <= timedelta(hours=24)
    assert fake_db.audits_of("approval_proposed")[0]["detail"]["approval_id"] == row["id"]


def test_allow_runs_immediately_without_an_approval(calls, me, fake_db):
    out = approvals.submit(me, "test.read", {"title": "peek"})
    assert out == {"decision": "allow", "status": "executed", "result": {"noted": "peek"}}
    assert calls == [(me["user_id"], "peek")]
    assert fake_db.approvals == []
    assert fake_db.audits_of("action_auto")


def test_deny_stores_nothing_runs_nothing_and_is_audited(calls, me, fake_db):
    out = approvals.submit(me, "test.never", {"title": "x"})
    assert out == {"decision": "deny", "reason": "forbidden"}
    assert calls == [] and fake_db.approvals == []
    assert fake_db.audits_of("action_denied")[0]["detail"]["reason"] == "forbidden"


def test_a_failing_auto_action_reports_failure_without_leaking(calls, me, fake_db, monkeypatch):
    actions.register(ActionSpec("test.readboom", "low", Note,
                                lambda u, p: 1 / 0, lambda p: "x"))
    out = approvals.submit(me, "test.readboom", {"title": "x"})
    assert out == {"decision": "allow", "status": "failed", "error": "ZeroDivisionError"}


def test_audit_never_contains_the_payload(calls, me, fake_db):
    approvals.submit(me, "test.write", {"title": "very-private-title-42"})
    assert "very-private-title-42" not in json.dumps(fake_db.audit_rows)


# ---- approve -------------------------------------------------------------------

def test_approve_executes_the_exact_stored_payload_once(client, calls, owner_token, me, fake_db):
    approvals.submit(me, "test.write", {"title": "buy milk"})
    aid = _only_approval(fake_db)["id"]
    r = client.post(f"/approvals/{aid}/approve", headers=_headers(owner_token))
    assert r.status_code == 200
    assert r.json() == {"id": aid, "status": "executed", "result": {"noted": "buy milk"}}
    assert calls == [(me["user_id"], "buy milk")]
    row = _only_approval(fake_db)
    assert row["status"] == "executed" and row["result"] == {"noted": "buy milk"}
    assert row["decided_device_id"] == me["device_id"]
    assert row["decided_at"] and row["executed_at"]
    assert fake_db.audits_of("approval_executed")


def test_approval_is_single_use(client, calls, owner_token, me, fake_db):
    approvals.submit(me, "test.write", {"title": "once"})
    aid = _only_approval(fake_db)["id"]
    assert client.post(f"/approvals/{aid}/approve", headers=_headers(owner_token)).status_code == 200
    assert client.post(f"/approvals/{aid}/approve", headers=_headers(owner_token)).status_code == 409
    assert len(calls) == 1


def test_losing_the_claim_race_runs_nothing(client, calls, owner_token, me, fake_db, monkeypatch):
    approvals.submit(me, "test.write", {"title": "race"})
    row = _only_approval(fake_db)
    real_update = fake_db.update

    def update_after_rival_wins(table, filters, values):
        if values.get("status") == "executing":
            row["status"] = "rejected"  # someone else decided first
        return real_update(table, filters, values)

    monkeypatch.setattr(db, "update", update_after_rival_wins)
    r = client.post(f"/approvals/{row['id']}/approve", headers=_headers(owner_token))
    assert r.status_code == 409 and calls == []


def test_rejected_approval_never_runs(client, calls, owner_token, me, fake_db):
    approvals.submit(me, "test.write", {"title": "no"})
    aid = _only_approval(fake_db)["id"]
    r = client.post(f"/approvals/{aid}/reject", headers=_headers(owner_token))
    assert r.status_code == 200 and r.json() == {"id": aid, "status": "rejected"}
    assert client.post(f"/approvals/{aid}/approve", headers=_headers(owner_token)).status_code == 409
    assert client.post(f"/approvals/{aid}/reject", headers=_headers(owner_token)).status_code == 409
    assert calls == [] and fake_db.audits_of("approval_rejected")


def test_expired_approval_never_runs(client, calls, owner_token, me, fake_db):
    approvals.submit(me, "test.write", {"title": "late"})
    row = _only_approval(fake_db)
    row["expires_at"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    r = client.post(f"/approvals/{row['id']}/approve", headers=_headers(owner_token))
    assert r.status_code == 410
    assert row["status"] == "expired" and calls == []
    assert fake_db.audits_of("approval_expired")


def test_altered_payload_is_refused(client, calls, owner_token, me, fake_db):
    approvals.submit(me, "test.write", {"title": "innocent"})
    row = _only_approval(fake_db)
    row["payload"]["title"] = "malicious"  # someone edits the stored row
    r = client.post(f"/approvals/{row['id']}/approve", headers=_headers(owner_token))
    assert r.status_code == 409
    assert calls == [] and row["status"] == "failed"
    assert fake_db.audits_of("approval_tampered")


def test_policy_is_rechecked_at_execution(client, calls, owner_token, me, fake_db):
    approvals.submit(me, "test.write", {"title": "later"})
    aid = _only_approval(fake_db)["id"]
    policy.configure(deny=["test.write"])  # owner restarts the server with the action off
    r = client.post(f"/approvals/{aid}/approve", headers=_headers(owner_token))
    assert r.status_code == 403
    assert calls == [] and _only_approval(fake_db)["status"] == "failed"


def test_failing_handler_marks_failed_and_hides_details(client, calls, owner_token, me, fake_db):
    approvals.submit(me, "test.boom", {"title": "x"})
    row = _only_approval(fake_db)
    r = client.post(f"/approvals/{row['id']}/approve", headers=_headers(owner_token))
    assert r.status_code == 500
    assert "secret-internal-detail" not in r.text
    assert row["status"] == "failed" and row["result"] == {"error": "RuntimeError"}
    assert "secret-internal-detail" not in json.dumps(fake_db.audit_rows)
    assert fake_db.audits_of("approval_failed")
    assert client.post(f"/approvals/{row['id']}/approve", headers=_headers(owner_token)).status_code == 409


# ---- ownership and access ---------------------------------------------------------

def test_other_owners_approval_is_404_for_approve_and_reject(client, calls, owner_token, fake_db):
    stranger = {"user_id": str(uuid.uuid4()), "device_id": str(uuid.uuid4())}
    approvals.submit(stranger, "test.write", {"title": "theirs"})
    aid = _only_approval(fake_db)["id"]
    for verb in ("approve", "reject"):
        assert client.post(f"/approvals/{aid}/{verb}", headers=_headers(owner_token)).status_code == 404
    assert calls == [] and _only_approval(fake_db)["status"] == "pending"


def test_unknown_approval_is_404_and_bad_id_is_422(client, calls, owner_token):
    h = _headers(owner_token)
    assert client.post(f"/approvals/{uuid.uuid4()}/approve", headers=h).status_code == 404
    assert client.post("/approvals/not-a-uuid/approve", headers=h).status_code == 422


def test_endpoints_require_login(client, calls):
    aid = uuid.uuid4()
    assert client.get("/approvals").status_code == 401
    assert client.post(f"/approvals/{aid}/approve").status_code == 401
    assert client.post(f"/approvals/{aid}/reject").status_code == 401


def test_list_shows_only_my_pending_by_default(client, calls, owner_token, me, fake_db):
    stranger = {"user_id": str(uuid.uuid4()), "device_id": str(uuid.uuid4())}
    approvals.submit(stranger, "test.write", {"title": "theirs"})
    approvals.submit(me, "test.write", {"title": "first"})
    approvals.submit(me, "test.danger", {"title": "second"})
    first = next(a for a in fake_db.approvals if a["summary"] == "Note: first")
    client.post(f"/approvals/{first['id']}/reject", headers=_headers(owner_token))

    pending = client.get("/approvals", headers=_headers(owner_token)).json()["approvals"]
    assert [a["summary"] for a in pending] == ["Note: second"]
    assert pending[0]["payload"] == {"title": "second"} and pending[0]["risk"] == "high"
    assert not any(k in pending[0] for k in ("payload_hash", "user_id", "correlation_id"))

    rejected = client.get("/approvals?status=rejected", headers=_headers(owner_token)).json()
    assert [a["summary"] for a in rejected["approvals"]] == ["Note: first"]
    assert client.get("/approvals?status=bogus", headers=_headers(owner_token)).status_code == 422


def test_listing_expires_stale_items_so_no_answer_means_no(client, calls, owner_token, me, fake_db):
    approvals.submit(me, "test.write", {"title": "old"})
    approvals.submit(me, "test.write", {"title": "fresh"})
    old = next(a for a in fake_db.approvals if a["summary"] == "Note: old")
    old["expires_at"] = "2020-01-01T00:00:00+00:00"
    h = _headers(owner_token)
    pending = client.get("/approvals", headers=h).json()["approvals"]
    assert [a["summary"] for a in pending] == ["Note: fresh"]
    assert old["status"] == "expired"
    expired = client.get("/approvals?status=expired", headers=h).json()["approvals"]
    assert [a["summary"] for a in expired] == ["Note: old"]
    assert len(fake_db.audits_of("approval_expired")) == 1
    assert client.post(f"/approvals/{old['id']}/approve", headers=h).status_code == 409
    assert calls == []


def test_revoked_device_cannot_approve(client, calls, owner_token, me, fake_db):
    approvals.submit(me, "test.write", {"title": "x"})
    aid = _only_approval(fake_db)["id"]
    fake_db.device(me["device_id"])["revoked_at"] = "2026-12-20T00:00:00Z"
    assert client.post(f"/approvals/{aid}/approve", headers=_headers(owner_token)).status_code == 401
    assert calls == []
