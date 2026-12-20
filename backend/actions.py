"""Everything Ibrahim is allowed to do, each with a declared risk (Phase 3).

An action is a name, a strict input schema, a risk level, a category, a
ceiling on autonomy, a handler and a one-line human summary. Nothing outside
this registry can run. The AI model only ever proposes an action by name and
input; ordinary code in policy.py and approvals.py decides what happens.

Autonomy levels (ROADMAP section 4A): 1 assistant, 2 drafter (every run needs
the owner's approval), 3 delegate, 4 trusted delegate. `max_level` is the
highest level an action type may ever reach. Only level 2 exists in code so
far; the ceiling is recorded now so later phases cannot raise it by accident.
"""
import hashlib
import json
from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel, ConfigDict

LOW = "low"              # runs at once, audited
MODERATE = "moderate"    # needs the owner's approval
HIGH = "high"            # needs the owner's approval, flagged as serious
FORBIDDEN = "forbidden"  # never runs, whatever anyone says
RISKS = (LOW, MODERATE, HIGH, FORBIDDEN)

# Categories that can never run without approval and never rise above level 2.
SENSITIVE = ("money", "payment", "patient_data", "stock", "delete")
CATEGORIES = ("general",) + SENSITIVE


class ActionInput(BaseModel):
    """Base class for every action's input. Unknown fields are refused."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


@dataclass(frozen=True)
class ActionSpec:
    name: str
    risk: str
    schema: type
    handler: Callable[[str, ActionInput], dict]   # (user_id, validated input) -> JSON-safe dict
    summarize: Callable[[ActionInput], str]       # shown to the owner before approval
    category: str = "general"
    max_level: int = 2


_REGISTRY = {}


def register(spec):
    if spec.risk not in RISKS:
        raise ValueError(f"unknown risk level {spec.risk!r}")
    if spec.category not in CATEGORIES:
        raise ValueError(f"unknown category {spec.category!r}")
    if spec.max_level not in (1, 2, 3, 4):
        raise ValueError("max_level must be 1 to 4")
    if spec.category in SENSITIVE:
        if spec.max_level > 2:
            raise ValueError(f"{spec.category} actions can never go above level 2")
        if spec.risk == LOW:
            raise ValueError(f"{spec.category} actions can never be low risk")
    if spec.name in _REGISTRY:
        raise ValueError(f"action {spec.name!r} is already registered")
    _REGISTRY[spec.name] = spec


def get(name):
    return _REGISTRY.get(name)


def canonical_hash(action_type, payload):
    """Fingerprint of exactly what was proposed. Key order does not matter."""
    text = json.dumps({"action": action_type, "payload": payload},
                      sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()
