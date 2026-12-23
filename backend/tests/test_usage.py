"""Phase 2.1: the monthly usage counter lives in the database, not in a local file."""
import uuid

import pytest
from fastapi import HTTPException

import db
import usage


@pytest.fixture(autouse=True)
def _fixed_month(monkeypatch):
    monkeypatch.setattr(usage, "_month", lambda: "2026-12")


@pytest.fixture
def user():
    return str(uuid.uuid4())


def test_no_usage_yet_is_allowed(fake_db, user):
    assert usage.allowed(user) is True


def test_the_first_record_creates_the_months_row(fake_db, user):
    assert usage.record(user, 7) == {"requests": 1, "tokens": 7}
    (row,) = fake_db.usage_monthly
    assert (row["user_id"], row["month"], row["requests"], row["tokens"]) == (user, "2026-12", 1, 7)


def test_later_records_add_up(fake_db, user):
    usage.record(user, 7)
    assert usage.record(user, 14) == {"requests": 2, "tokens": 21}
    assert len(fake_db.usage_monthly) == 1


def test_missing_token_count_still_counts_the_request(fake_db, user):
    assert usage.record(user, None) == {"requests": 1, "tokens": 0}


def test_the_limit_blocks(fake_db, user, monkeypatch):
    monkeypatch.setattr(usage, "LIMIT", 2)
    usage.record(user, 1)
    assert usage.allowed(user) is True
    usage.record(user, 1)
    assert usage.allowed(user) is False


def test_a_new_month_starts_from_zero(fake_db, user, monkeypatch):
    monkeypatch.setattr(usage, "LIMIT", 1)
    usage.record(user, 1)
    assert usage.allowed(user) is False
    monkeypatch.setattr(usage, "_month", lambda: "2027-01")
    assert usage.allowed(user) is True
    usage.record(user, 1)
    assert sorted(r["month"] for r in fake_db.usage_monthly) == ["2026-12", "2027-01"]


def test_owners_are_counted_separately(fake_db, user):
    other = str(uuid.uuid4())
    usage.record(user, 1)
    usage.record(other, 1)
    assert usage.record(user, 1)["requests"] == 2
    assert usage.record(other, 1)["requests"] == 2


def test_a_lost_race_on_update_is_retried_not_lost(fake_db, user, monkeypatch):
    usage.record(user, 5)
    real_update, calls = fake_db.update, []

    def flaky(table, filters, values):
        calls.append(1)
        return [] if len(calls) == 1 else real_update(table, filters, values)   # first try loses

    monkeypatch.setattr(db, "update", flaky)
    assert usage.record(user, 5) == {"requests": 2, "tokens": 10}
    assert len(calls) == 2


def test_a_lost_race_on_the_first_insert_is_retried_not_lost(fake_db, user, monkeypatch):
    real_insert, state = fake_db.insert, {"raced": False}

    def racing(table, row):
        if not state["raced"]:
            state["raced"] = True
            real_insert(table, {"user_id": user, "month": "2026-12", "requests": 1, "tokens": 5})
        return real_insert(table, row)          # now clashes, like the real database would

    monkeypatch.setattr(db, "insert", racing)
    assert usage.record(user, 7) == {"requests": 2, "tokens": 12}


def test_it_gives_up_loudly_instead_of_looping_forever(fake_db, user, monkeypatch):
    usage.record(user, 1)
    monkeypatch.setattr(db, "update", lambda *a, **k: [])
    with pytest.raises(RuntimeError, match="usage_record_conflict"):
        usage.record(user, 1)


# --- how the chat uses it -----------------------------------------------------

def _chat(client, token):
    return client.post("/chat", json={"message": "hi"}, headers={"Authorization": f"Bearer {token}"})


def test_a_chat_is_counted_for_its_owner(client, owner_token, fake_db):
    token, user_id, _ = owner_token
    assert _chat(client, token).status_code == 200
    (row,) = fake_db.usage_monthly
    # A new chat makes two model requests: the reply and its title and category.
    assert (row["user_id"], row["requests"], row["tokens"]) == (user_id, 2, 7)


def test_if_the_usage_check_cannot_be_read_chat_is_refused_and_the_model_is_not_called(
        client, owner_token, fake_db, monkeypatch):
    def select(table, params):
        if table == "usage_monthly":
            raise HTTPException(status_code=503, detail="Database unavailable")
        return fake_db.select(table, params)

    monkeypatch.setattr(db, "select", select)
    token, _, _ = owner_token
    assert _chat(client, token).status_code == 503
    assert client.provider_calls == []


def test_if_counting_fails_after_the_answer_the_owner_still_gets_it(
        client, owner_token, fake_db, monkeypatch):
    import main

    def broken(user_id, tokens):
        raise RuntimeError("usage_record_conflict")

    monkeypatch.setattr(main.usage, "record", broken)
    token, _, _ = owner_token
    r = _chat(client, token)
    assert r.status_code == 200 and r.json()["reply"] == "hello owner"
    assert [e["detail"] for e in fake_db.audits_of("usage_record_failed")] == [{}]
