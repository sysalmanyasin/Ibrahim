import history


def _chat(fake_db, user_id, text, **extra):
    import conversations
    cid = conversations.create(user_id)
    row = [c for c in fake_db._table("conversations") if c["id"] == cid][0]
    row.update({"title": None, "category": None, "category_by_owner": False,
                "updated_at": text, **extra})
    fake_db.insert("messages", [{"conversation_id": cid, "role": "user", "content": text}])
    return cid, row


def test_search_and_filter_only_my_conversations(fake_db):
    me, _ = fake_db.add_user()
    other, _ = fake_db.add_user()
    mine, _ = _chat(fake_db, me, "Supplier delivery", category="Work")
    _chat(fake_db, me, "Family dinner", category="Family")
    _chat(fake_db, other, "Supplier secret", category="Work")
    assert [c["id"] for c in history.find(me, q="supplier")] == [mine]
    assert [c["id"] for c in history.find(me, category="Work")] == [mine]
    assert history.messages(other, mine) is None
    assert history.messages(me, mine)[0]["content"] == "Supplier delivery"


def test_auto_label_never_overwrites_the_owner(fake_db):
    me, _ = fake_db.add_user()
    cid, row = _chat(fake_db, me, "hello")
    assert history.set_category(me, cid, "Family")
    history.save_label(me, cid, '{"title": "Greeting", "category": "Work"}')
    assert row["category"] == "Family"


def test_a_bad_label_from_the_model_is_made_safe(fake_db):
    me, _ = fake_db.add_user()
    cid, row = _chat(fake_db, me, "hello")
    history.save_label(me, cid, 'sure! {"title": "' + "x" * 200 + '", "category": "Hax"}')
    assert row["category"] == "Other" and len(row["title"]) == 60


def test_history_needs_sign_in(client):
    assert client.get("/conversations").status_code == 401
