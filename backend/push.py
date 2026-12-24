"""Web push (Phase 6.1): notifications to the owner's own phone.

The message is encrypted for that phone (RFC 8291), so the push service that
carries it cannot read it. The server signs each send with a VAPID key derived
from IBRAHIM_TOKEN_SECRET, so there is no new secret to create or store.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import time
from urllib.parse import urlsplit

import http_ece
import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

import auth
import db

log = logging.getLogger("ibrahim")
router = APIRouter(prefix="/push", tags=["push"])

# The server posts to whatever address is saved, so only real push services are accepted.
PUSH_HOSTS = re.compile(r"(fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com"
                        r"|web\.push\.apple\.com|[a-z0-9-]+\.notify\.windows\.com)")
P256_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
CONTACT = "https://ibrahim-backend.onrender.com"


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _public_bytes(key):
    return key.public_key().public_bytes(serialization.Encoding.X962,
                                         serialization.PublicFormat.UncompressedPoint)


def vapid_key():
    secret = os.environ["IBRAHIM_TOKEN_SECRET"].encode()
    number = int.from_bytes(hmac.new(secret, b"ibrahim-vapid-v1", hashlib.sha256).digest(), "big")
    return ec.derive_private_key(number % (P256_ORDER - 1) + 1, ec.SECP256R1())


class Subscription(BaseModel):
    endpoint: str = Field(max_length=600)
    p256dh: str = Field(max_length=100)
    auth: str = Field(max_length=40)

    @field_validator("endpoint")
    @classmethod
    def _known_push_service(cls, v):
        url = urlsplit(v)
        if url.scheme != "https" or not PUSH_HOSTS.fullmatch(url.netloc):
            raise ValueError("not a known push service")
        return v

    @field_validator("p256dh")
    @classmethod
    def _public_key(cls, v):
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _unb64(v))
        return v

    @field_validator("auth")
    @classmethod
    def _auth_secret(cls, v):
        if len(_unb64(v)) != 16:
            raise ValueError("auth must be 16 bytes")
        return v


def _post(url, content, headers):
    """The push service's status code, or None if it could not be reached."""
    try:
        return httpx.post(url, content=content, headers=headers, timeout=10.0).status_code
    except httpx.HTTPError:
        return None


def send(subscription, title, body):
    url = urlsplit(subscription["endpoint"])
    key = vapid_key()
    token = jwt.encode({"aud": f"https://{url.netloc}", "exp": int(time.time()) + 12 * 3600,
                        "sub": CONTACT}, key, algorithm="ES256")
    content = http_ece.encrypt(
        json.dumps({"title": title, "body": body}).encode(),
        private_key=ec.generate_private_key(ec.SECP256R1()),
        dh=_unb64(subscription["p256dh"]), auth_secret=_unb64(subscription["auth"]),
        version="aes128gcm")
    return _post(subscription["endpoint"], content, {
        "Authorization": f"vapid t={token}, k={_b64(_public_bytes(key))}",
        "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream",
        "TTL": "86400", "Urgency": "high",
    })


def deliver(device_filters, subscription, title, body):
    """Send to one device; True if the push service took it."""
    status = send(subscription, title, body)
    if status in (404, 410):  # the phone dropped this subscription: forget it
        db.update("devices", device_filters, {"push_subscription": None})
    if status is None or not 200 <= status < 300:
        log.warning("push failed status=%s", status)
        return False
    return True


def _own(owner):
    return {"id": f"eq.{owner['device_id']}", "user_id": f"eq.{owner['user_id']}",
            "revoked_at": "is.null"}


@router.get("/key")
def public_key(owner=Depends(auth.require_owner)):
    return {"key": _b64(_public_bytes(vapid_key()))}


@router.post("/subscribe")
def subscribe(sub: Subscription, owner=Depends(auth.require_owner)):
    db.update("devices", _own(owner), {"push_subscription": sub.model_dump()})
    db.audit("push_subscribed", user_id=owner["user_id"], device_id=owner["device_id"])
    return {"ok": True}


@router.post("/test")
def test_notification(owner=Depends(auth.require_owner)):
    rows = db.select("devices", {**_own(owner), "select": "push_subscription"})
    subscription = rows[0].get("push_subscription") if rows else None
    if not subscription:
        raise HTTPException(status_code=409, detail="Notifications are not on for this phone")
    if not deliver(_own(owner), subscription, "Ibrahim", "Notifications are working."):
        raise HTTPException(status_code=502, detail="The notification could not be sent")
    return {"sent": True}
