import json
import os
import threading
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "data", "usage.json")
LIMIT = int(os.environ.get("IBRAHIM_MONTHLY_LIMIT", "500"))
_lock = threading.Lock()


def _month():
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _load():
    try:
        with open(PATH) as f:
            d = json.load(f)
    except (FileNotFoundError, ValueError):
        d = {}
    if d.get("month") != _month():
        d = {"month": _month(), "requests": 0, "tokens": 0}
    return d


def _save(d):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w") as f:
        json.dump(d, f)


def allowed():
    with _lock:
        return _load()["requests"] < LIMIT


def record(tokens):
    with _lock:
        d = _load()
        d["requests"] += 1
        d["tokens"] += tokens or 0
        _save(d)
        return d
