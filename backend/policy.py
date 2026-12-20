"""Allow / ask / deny, decided by ordinary code (Phase 3).

The model cannot influence this beyond naming an action and its input.
It has no way to say "approved", to pick its own risk, or to add fields:
inputs are checked against a strict schema and unknown fields are refused.

Settings are read ONCE, by configure(), when the server starts. Nothing in a
request, a tool or the environment can change them afterwards. If they cannot
be read, or were never loaded, every action is denied (fail closed).

Order of checks, first hit wins (ROADMAP 3.8):
  0. settings not loaded or unreadable        -> deny   (fail closed, 3.15)
  1. hard floors                              -> deny   (3.14)
       unknown action / owner's deny list / forbidden risk
  -  input too large, too deep, not an object -> deny   (fail closed, 3.15)
  -  input fails its strict schema            -> deny
  4. risk level: low -> allow, moderate or high -> ask
Not built yet, so not claimed: explicit argument rules (2), per-tool
overrides (3), taint tracking (5), dangerous-call check (6). Those can only
make a decision stricter, never turn a deny or an ask into an allow.
"""
import json
import os
import re
from dataclasses import dataclass

from pydantic import ValidationError

import actions

ALLOW, ASK, DENY = "allow", "ask", "deny"

MAX_INPUT_CHARS = 20_000
MAX_INPUT_DEPTH = 8
_NAME = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")

_state = {"loaded": False, "deny": frozenset(), "error": False}


@dataclass(frozen=True)
class Decision:
    verdict: str
    reason: str
    spec: object = None      # the ActionSpec, when the action exists
    payload: dict = None     # validated, normalised input (JSON-safe)


def configure(deny=None):
    """Load the owner's settings. Call once at startup; never per request.

    The deny list comes from `deny` (tests) or the environment variable
    IBRAHIM_DENY_ACTIONS (comma separated action names). A malformed entry
    closes the gate for everything instead of being skipped.
    """
    if deny is None:
        raw = os.environ.get("IBRAHIM_DENY_ACTIONS", "")
        deny = [part.strip() for part in raw.split(",") if part.strip()]
    deny = list(deny)
    if not all(isinstance(n, str) and _NAME.match(n) for n in deny):
        _state.update(loaded=True, deny=frozenset(), error=True)
        return
    _state.update(loaded=True, deny=frozenset(deny), error=False)


def _too_deep(value, depth=0):
    if depth > MAX_INPUT_DEPTH:
        return True
    if isinstance(value, dict):
        return any(_too_deep(v, depth + 1) for v in value.values())
    if isinstance(value, list):
        return any(_too_deep(v, depth + 1) for v in value)
    return False


def decide(action_type, raw_payload):
    if not _state["loaded"]:
        return Decision(DENY, "policy_not_loaded")
    if _state["error"]:
        return Decision(DENY, "policy_unreadable")

    spec = actions.get(action_type) if isinstance(action_type, str) else None
    if spec is None:
        return Decision(DENY, "unknown_action")
    if spec.name in _state["deny"]:
        return Decision(DENY, "disabled_by_owner", spec)
    if spec.risk == actions.FORBIDDEN:
        return Decision(DENY, "forbidden", spec)

    if not isinstance(raw_payload, dict):
        return Decision(DENY, "invalid_payload", spec)
    if _too_deep(raw_payload):
        return Decision(DENY, "input_too_large", spec)
    try:
        size = len(json.dumps(raw_payload, ensure_ascii=False))
    except (TypeError, ValueError):
        return Decision(DENY, "invalid_payload", spec)
    if size > MAX_INPUT_CHARS:
        return Decision(DENY, "input_too_large", spec)
    try:
        payload = spec.schema.model_validate(raw_payload)
    except ValidationError:
        return Decision(DENY, "invalid_payload", spec)

    clean = payload.model_dump(mode="json")
    if spec.risk == actions.LOW:
        return Decision(ALLOW, "low_risk", spec, clean)
    return Decision(ASK, f"{spec.risk}_risk", spec, clean)
