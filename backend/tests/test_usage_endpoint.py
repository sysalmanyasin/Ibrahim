import auth
import usage


def test_usage_shows_only_the_owners_month(client, fake_db):
    user_id, _ = fake_db.add_user()
    device_id = fake_db.add_device(user_id)
    usage.record(user_id, 40)
    client.app.dependency_overrides[auth.require_owner] = lambda: {
        "user_id": user_id, "device_id": device_id}
    try:
        data = client.get("/usage").json()
    finally:
        client.app.dependency_overrides.clear()
    assert (data["requests"], data["tokens"], data["limit"]) == (1, 40, usage.LIMIT)


def test_usage_needs_sign_in(client):
    assert client.get("/usage").status_code == 401
