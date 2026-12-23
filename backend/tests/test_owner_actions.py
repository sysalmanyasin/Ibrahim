"""The app can propose the owner's own changes. Nothing is written until approved."""
import datetime as dt

import pytest

import policy


@pytest.fixture
def headers(owner_token):
    policy.configure(deny=[])
    return {"Authorization": f"Bearer {owner_token[0]}"}


def _propose(client, headers, action, payload):
    return client.post("/approvals/propose", json={"action_type": action, "payload": payload},
                       headers=headers)


def test_proposing_writes_nothing_until_it_is_approved(client, fake_db, headers):
    r = _propose(client, headers, "task.create", {"title": "Order gloves"})
    assert r.status_code == 200
    item = r.json()
    assert item["status"] == "pending" and item["payload"]["title"] == "Order gloves"
    assert not fake_db.tasks
    assert client.post(f"/approvals/{item['id']}/approve", headers=headers).status_code == 200
    assert [t["title"] for t in fake_db.tasks] == ["Order gloves"]


def test_only_the_list_actions_can_be_proposed_from_the_app(client, fake_db, headers):
    assert _propose(client, headers, "something.else", {}).status_code == 422
    assert not fake_db.approvals


def test_bad_input_and_the_deny_list_are_respected(client, fake_db, headers):
    past = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).isoformat()
    assert _propose(client, headers, "reminder.create",
                    {"text": "late", "remind_at": past}).status_code == 422
    policy.configure(deny=["task.create"])
    assert _propose(client, headers, "task.create", {"title": "no"}).status_code == 403
    assert not fake_db.approvals


def test_proposing_needs_a_signed_in_owner(client, fake_db):
    assert client.post("/approvals/propose",
                       json={"action_type": "task.create", "payload": {"title": "x"}}).status_code == 401
