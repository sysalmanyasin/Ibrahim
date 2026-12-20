"""Conversation storage (Phase 2.4b).

Conversations and messages live in Supabase (tables `conversations` and
`messages`), reached through db.py with the backend-only key. Row level
security has no policies on purpose, so ownership is enforced here in code:
every lookup is filtered by the owner's user id.

Never log message text. Log ids and sizes only.
"""
import uuid
from datetime import datetime, timezone

import db

MAX_HISTORY = 10  # how many saved messages are sent to the model

# The database stores "user" and "assistant"; the AI provider calls the latter "model".
_TO_PROVIDER = {"user": "user", "assistant": "model"}


def parse_id(value):
    """Return the canonical UUID string, or raise ValueError."""
    return str(uuid.UUID(str(value)))


def owns(user_id, conversation_id):
    rows = db.select("conversations", {
        "id": f"eq.{conversation_id}",
        "user_id": f"eq.{user_id}",
        "select": "id",
    })
    return bool(rows)


def create(user_id):
    """Create an empty conversation for the owner and return its id."""
    conversation_id = str(uuid.uuid4())
    db.insert("conversations", {"id": conversation_id, "user_id": str(user_id)})
    return conversation_id


def recent_history(conversation_id):
    """Last MAX_HISTORY messages, oldest first, in the provider's format."""
    rows = db.select("messages", {
        "conversation_id": f"eq.{conversation_id}",
        "select": "role,content",
        "order": "id.desc",
        "limit": str(MAX_HISTORY),
    })
    rows.reverse()
    return [{"role": _TO_PROVIDER[r["role"]], "text": r["content"]} for r in rows]


def save_exchange(user_id, conversation_id, user_text, reply_text):
    """Save one question and its answer together, then touch updated_at.

    Both messages go in one request, so either both are saved or neither.
    """
    db.insert("messages", [
        {"conversation_id": conversation_id, "role": "user", "content": user_text},
        {"conversation_id": conversation_id, "role": "assistant", "content": reply_text},
    ])
    db.update(
        "conversations",
        {"id": f"eq.{conversation_id}", "user_id": f"eq.{user_id}"},
        {"updated_at": datetime.now(timezone.utc).isoformat()},
    )
