"""Conversation history: list, search, read, and title plus category labels."""
import json
import logging
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

import auth
import conversations
import db
import usage
from ai.provider import generate_reply

log = logging.getLogger("ibrahim")
router = APIRouter(prefix="/conversations", tags=["history"])
Category = Literal["Work", "Family", "Personal", "Learning", "Other"]
CATEGORIES = Category.__args__
RECENT = 100  # history and search cover the newest 100 conversations


def find(user_id, q="", category=None):
    params = {"user_id": f"eq.{user_id}", "select": "id,title,category,updated_at",
              "order": "updated_at.desc", "limit": str(RECENT)}
    if category:
        params["category"] = f"eq.{category}"
    rows = db.select("conversations", params)
    if q and rows:
        word = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_").replace("*", "_")
        hits = {m["conversation_id"] for m in db.select("messages", {
            "conversation_id": "in.(" + ",".join(r["id"] for r in rows) + ")",
            "content": f"ilike.*{word}*", "select": "conversation_id", "limit": "1000"})}
        rows = [r for r in rows if r["id"] in hits]
    return rows


def messages(user_id, conversation_id):
    if not conversations.owns(user_id, conversation_id):
        return None
    rows = db.select("messages", {"conversation_id": f"eq.{conversation_id}",
                                  "select": "role,content", "order": "id.desc", "limit": "200"})
    return rows[::-1]


def set_category(user_id, conversation_id, category):
    return bool(db.update("conversations",
                          {"id": f"eq.{conversation_id}", "user_id": f"eq.{user_id}"},
                          {"category": category, "category_by_owner": True}))


def save_label(user_id, conversation_id, model_text):
    """The model's answer is untrusted: take a short title and a known category, nothing else."""
    try:
        data = json.loads(model_text[model_text.index("{"):model_text.rindex("}") + 1])
    except ValueError:
        data = {}
    title = str(data.get("title", "")).strip()[:60]
    category = data.get("category") if data.get("category") in CATEGORIES else "Other"
    mine = {"id": f"eq.{conversation_id}", "user_id": f"eq.{user_id}"}
    if title:
        db.update("conversations", mine, {"title": title})
    db.update("conversations", {**mine, "category_by_owner": "eq.false"}, {"category": category})


def label(user_id, conversation_id, first_message):
    """Runs after the reply is sent. A failure only leaves the chat unlabelled."""
    try:
        if not usage.allowed(user_id):
            return
        text, tokens = generate_reply(
            [{"role": "user", "text": first_message[:1000]}],
            "Label this chat, do not answer it. Reply with JSON only: "
            '{"title": "up to 6 words", "category": "' + "|".join(CATEGORIES) + '"}')
        usage.record(user_id, tokens)
        save_label(user_id, conversation_id, text)
    except Exception as e:
        log.warning("label failed err=%s", type(e).__name__)


class CategoryRequest(BaseModel):
    category: Category


@router.get("")
def list_all(q: str = Query("", max_length=100), category: Category | None = None,
             owner=Depends(auth.require_owner)):
    return find(owner["user_id"], q.strip(), category)


@router.get("/{conversation_id}")
def read(conversation_id: uuid.UUID, owner=Depends(auth.require_owner)):
    rows = messages(owner["user_id"], str(conversation_id))
    if rows is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return rows


@router.post("/{conversation_id}/category")
def recategorise(conversation_id: uuid.UUID, req: CategoryRequest,
                 owner=Depends(auth.require_owner)):
    if not set_category(owner["user_id"], str(conversation_id), req.category):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"ok": True}
