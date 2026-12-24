"""Phase 6.2: the scheduled job that sends due reminders."""
from datetime import datetime, timedelta, timezone

import pytest

import push

SECRET = "s" * 64
PHONE = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "p256dh": "k", "auth": "a"}


@pytest.fixture(autouse=True)
def job_tables(fake_db, monkeypatch):
    """Teach the fake database the job_secrets table and the "lte." time filter."""
    table, matches = fake_db._table, fake_db._matches
    fake_db.job_secrets = []

    def with_lte(row, filters):
        rest = dict(filters)
        for key, cond in filters.items():
            if cond.startswith("lte."):
                if datetime.fromisoformat(row[key]) > datetime.fromisoformat(rest.pop(key)[4:]):
                    return False
        return matches(row, rest)

    monkeypatch.setattr(fake_db, "_table",
                        lambda n: fake_db.job_secrets if n == "job_secrets" else table(n))
    monkeypatch.setattr(fake_db, "_matches", with_lte)


@pytest.fixture
def phone(fake_db, owner_token):
    fake_db.job_secrets.append({"name": "due_reminders", "secret": SECRET})
    fake_db.device(owner_token[2])["push_subscription"] = dict(PHONE)
    return fake_db.device(owner_token[2])


@pytest.fixture
def sent(monkeypatch):
    calls, status = [], [201]

    def send(subscription, title, body):
        calls.append((subscription["endpoint"], title, body))
        return status[0]

    monkeypatch.setattr(push, "send", send)
    return calls, status


def add(fake_db, user_id, text="Call Ammi", minutes_ago=1, status="pending"):
    when = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    fake_db.insert("reminders", {"id": text, "user_id": user_id, "text": text, "status": status,
                                 "remind_at": when.isoformat(), "notified_at": None})
    return fake_db.reminders[-1]


def run(client, secret=SECRET):
    return client.post("/jobs/due-reminders", headers={"X-Job-Secret": secret} if secret else {})


@pytest.mark.parametrize("secret", [None, "wrong", ""])
def test_refused_without_the_secret(client, fake_db, owner_token, phone, sent, secret):
    add(fake_db, phone["user_id"])
    assert run(client, secret).status_code == 401
    assert not sent[0]


def test_refused_while_no_secret_is_stored(client, fake_db, sent):
    assert run(client).status_code == 401


def test_a_due_reminder_is_sent_once(client, fake_db, phone, sent):
    reminder = add(fake_db, phone["user_id"])
    assert run(client).json() == {"sent": 1}
    assert run(client).json() == {"sent": 0}
    assert sent[0] == [(PHONE["endpoint"], "Reminder", "Call Ammi")]
    assert reminder["notified_at"]


@pytest.mark.parametrize("kwargs", [
    {"minutes_ago": -10}, {"minutes_ago": 25 * 60}, {"status": "cancelled"}])
def test_future_stale_and_cancelled_are_not_sent(client, fake_db, phone, sent, kwargs):
    add(fake_db, phone["user_id"], **kwargs)
    assert run(client).json() == {"sent": 0}
    assert not sent[0]


def test_a_failed_send_is_tried_again(client, fake_db, phone, sent):
    reminder = add(fake_db, phone["user_id"])
    sent[1][0] = 500
    assert run(client).json() == {"sent": 0}
    assert reminder["notified_at"] is None
    sent[1][0] = 201
    assert run(client).json() == {"sent": 1}


def test_a_revoked_phone_gets_nothing(client, fake_db, phone, sent):
    reminder = add(fake_db, phone["user_id"])
    phone["revoked_at"] = "2026-12-24T00:00:00Z"
    assert run(client).json() == {"sent": 0}
    assert not sent[0] and reminder["notified_at"] is None


def test_one_phone_signed_in_twice_buzzes_once(client, fake_db, phone, sent):
    fake_db.devices.append({**phone, "id": "second"})
    add(fake_db, phone["user_id"])
    run(client)
    assert len(sent[0]) == 1
