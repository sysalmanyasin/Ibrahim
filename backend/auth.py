"""Owner-only auth: Supabase login proves who, backend tokens prove which device."""
import base64
import hashlib
import hmac
import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

import db
import ratelimit

log = logging.getLogger("ibrahim")
router = APIRouter(prefix="/auth", tags=["auth"])

ACCESS_TTL_SECONDS = 15 * 60
REFRESH_TTL_DAYS = 30
MAX_ACTIVE_DEVICES = 5
TOKEN_ISSUER = "ibrahim-backend"
TOKEN_AUDIENCE = "ibrahim-app"


def _unauthorized():
    return HTTPException(
        status_code=401, detail="Unauthorized",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _deny(event=None, **audit):
    """Refuse a failed login or refresh.

    Failures from everyone together are capped, so a flood from many addresses stops
    filling the audit table. Only failures come here: a valid login is never blocked.
    """
    if not ratelimit.failure_limiter.check("all"):
        raise HTTPException(
            status_code=429, detail="Too many attempts, wait a minute",
            headers={"Retry-After": str(ratelimit.failure_limiter.retry_after("all"))},
        )
    if event:
        db.audit(event, **audit)
    raise _unauthorized()


def _now():
    return datetime.now(timezone.utc)


def _parse_ts(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _bearer(authorization):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise _unauthorized()
    token = authorization[7:].strip()
    if not token:
        raise _unauthorized()
    return token


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _token_secret():
    secret = os.environ.get("IBRAHIM_TOKEN_SECRET", "")
    if len(secret) < 32:
        log.error("auth error=token_secret_missing_or_short")
        raise HTTPException(status_code=500, detail="Server auth not configured")
    return secret


def _supabase_issuer():
    return os.environ.get("SUPABASE_URL", "").rstrip("/") + "/auth/v1"


_jwks_client = None


def _jwks():
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = jwt.PyJWKClient(
            _supabase_issuer() + "/.well-known/jwks.json",
            cache_keys=True, lifespan=3600,
        )
    return _jwks_client


def _issue_access(user_id, device_id):
    now = _now()
    claims = {
        "iss": TOKEN_ISSUER, "aud": TOKEN_AUDIENCE, "typ": "access",
        "sub": str(user_id), "did": str(device_id),
        "iat": now, "exp": now + timedelta(seconds=ACCESS_TTL_SECONDS),
    }
    return jwt.encode(claims, _token_secret(), algorithm="HS256")


def _new_refresh(device_id, previous=None):
    """A refresh token. The one that follows `previous` is always the same, so it
    can be sent again if the reply carrying it was lost. Only the server can work it out.
    """
    if previous is None:
        secret_part = secrets.token_urlsafe(48)
    else:
        digest = hmac.new(_token_secret().encode(), b"next-refresh:" + previous.encode(),
                          hashlib.sha384).digest()
        secret_part = base64.urlsafe_b64encode(digest).decode()
    token = f"{device_id}.{secret_part}"
    expires = _now() + timedelta(days=REFRESH_TTL_DAYS)
    return token, _hash(token), expires.isoformat()


def _tokens(user_id, device_id, refresh):
    return {
        "access_token": _issue_access(user_id, device_id),
        "refresh_token": refresh,
        "token_type": "bearer",
        "expires_in": ACCESS_TTL_SECONDS,
        "device_id": str(device_id),
    }


def _revoke(device_id, user_id, reason):
    db.update(
        "devices", {"id": f"eq.{device_id}"},
        {"revoked_at": _now().isoformat(),
         "refresh_token_hash": None, "refresh_expires_at": None},
    )
    db.audit("device_revoked", user_id=user_id, device_id=device_id,
             detail={"reason": reason})


def require_owner(authorization: str | None = Header(default=None)):
    """Dependency: valid backend access token for a non-revoked device."""
    token = _bearer(authorization)
    try:
        claims = jwt.decode(
            token, _token_secret(), algorithms=["HS256"],
            audience=TOKEN_AUDIENCE, issuer=TOKEN_ISSUER,
            options={"require": ["exp", "sub", "did", "typ"]},
        )
    except jwt.PyJWTError:
        raise _unauthorized()
    if claims.get("typ") != "access":
        raise _unauthorized()
    rows = db.select("devices", {
        "id": f"eq.{claims['did']}",
        "user_id": f"eq.{claims['sub']}",
        "revoked_at": "is.null",
        "select": "id",
    })
    if not rows:
        raise _unauthorized()
    return {"user_id": claims["sub"], "device_id": claims["did"]}


class LoginRequest(BaseModel):
    device_name: str = Field(min_length=1, max_length=64)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=200)


@router.post("/login", dependencies=[Depends(ratelimit.auth_limit)])
def login(req: LoginRequest, authorization: str | None = Header(default=None)):
    try:
        token = _bearer(authorization)
    except HTTPException:
        _deny()
    try:
        key = _jwks().get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token, key, algorithms=["ES256", "RS256"],
            audience="authenticated", issuer=_supabase_issuer(),
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
    except jwt.PyJWKClientConnectionError:
        log.error("auth error=jwks_unreachable")
        raise HTTPException(status_code=503, detail="Auth provider unreachable")
    except jwt.PyJWTError:
        _deny("login_denied", detail={"reason": "bad_supabase_token"})

    owners = db.select("users", {"auth_user_id": f"eq.{claims['sub']}", "select": "id"})
    if not owners:
        _deny("login_denied", detail={"reason": "not_owner"})
    user_id = owners[0]["id"]

    rows = db.select("devices", {
        "user_id": f"eq.{user_id}", "revoked_at": "is.null",
        "select": "id,device_name,refresh_expires_at,last_seen_at",
    })
    # An expired sign-in can never be used again, so it does not count.
    active = [d for d in rows if not d.get("refresh_expires_at")
              or datetime.fromisoformat(d["refresh_expires_at"]) > _now()]
    web = [d for d in active if d.get("device_name") == req.device_name == "Phone web app"]
    if len(active) >= MAX_ACTIVE_DEVICES and web:
        # A browser that lost its cookie must not lock the owner out: drop its oldest sign-in.
        oldest = min(web, key=lambda d: d.get("last_seen_at") or "")
        _revoke(oldest["id"], user_id, "replaced_at_device_limit")
    elif len(active) >= MAX_ACTIVE_DEVICES:
        db.audit("login_denied", user_id=user_id, detail={"reason": "device_limit"})
        raise HTTPException(status_code=409, detail="Device limit reached; revoke a device first")

    device_id = str(uuid.uuid4())
    refresh, refresh_hash, refresh_exp = _new_refresh(device_id)
    body = _tokens(user_id, device_id, refresh)  # fails early if secret missing
    db.insert("devices", {
        "id": device_id, "user_id": user_id, "device_name": req.device_name,
        "refresh_token_hash": refresh_hash, "refresh_expires_at": refresh_exp,
        "last_seen_at": _now().isoformat(),
    })
    db.audit("login_ok", user_id=user_id, device_id=device_id)
    log.info("auth login ok device=%s", device_id[:8])
    return body


@router.post("/refresh", dependencies=[Depends(ratelimit.auth_limit)])
def refresh(req: RefreshRequest):
    return rotate(req.refresh_token)


def rotate(token, forgive_lost_reply=False):
    """Swap a refresh token for the next one.

    A token used twice revokes the device. With forgive_lost_reply (the web app),
    the token just replaced is still accepted until its successor has been used,
    and gets that same successor again.
    """
    device_id = token.split(".", 1)[0]
    try:
        uuid.UUID(device_id)
    except ValueError:
        _deny()
    rows = db.select("devices", {
        "id": f"eq.{device_id}",
        "select": "id,user_id,revoked_at,refresh_token_hash,refresh_expires_at",
    })
    if not rows:
        _deny()
    d = rows[0]
    if d["revoked_at"] is not None or not d["refresh_token_hash"]:
        _deny("refresh_denied", user_id=d["user_id"], device_id=device_id,
              detail={"reason": "revoked"})
    old_hash = _hash(token)
    new_refresh, new_hash, new_exp = _new_refresh(device_id, previous=token)
    current = hmac.compare_digest(d["refresh_token_hash"], old_hash)
    lost_reply = forgive_lost_reply and hmac.compare_digest(d["refresh_token_hash"], new_hash)
    if not current and not lost_reply:
        _revoke(device_id, d["user_id"], "refresh_token_reuse")  # never skipped
        _deny()
    exp = d["refresh_expires_at"]
    if not exp or _parse_ts(exp) <= _now():
        _deny("refresh_denied", user_id=d["user_id"], device_id=device_id,
              detail={"reason": "expired"})

    result = _tokens(d["user_id"], device_id, new_refresh)
    if current:
        rotated = db.update("devices", {
            "id": f"eq.{device_id}",
            "refresh_token_hash": f"eq.{old_hash}",
            "revoked_at": "is.null",
        }, {
            "refresh_token_hash": new_hash,
            "refresh_expires_at": new_exp,
            "last_seen_at": _now().isoformat(),
        })
        if not rotated:
            raise _unauthorized()
    db.audit("refresh_ok", user_id=d["user_id"], device_id=device_id,
             detail=None if current else {"reason": "lost_reply"})
    return result


@router.get("/me")
def me(owner=Depends(require_owner)):
    return owner


@router.get("/devices")
def list_devices(owner=Depends(require_owner)):
    rows = db.select("devices", {
        "user_id": f"eq.{owner['user_id']}",
        "select": "id,device_name,registered_at,last_seen_at,revoked_at",
        "order": "registered_at.desc",
    })
    return {"devices": rows}


@router.post("/devices/{device_id}/revoke")
def revoke_device(device_id: uuid.UUID, owner=Depends(require_owner)):
    rows = db.update("devices", {
        "id": f"eq.{device_id}",
        "user_id": f"eq.{owner['user_id']}",
        "revoked_at": "is.null",
    }, {
        "revoked_at": _now().isoformat(),
        "refresh_token_hash": None, "refresh_expires_at": None,
    })
    if not rows:
        raise HTTPException(status_code=404, detail="Device not found")
    db.audit("device_revoked", user_id=owner["user_id"], device_id=device_id,
             detail={"reason": "owner_request"})
    return {"revoked": True}
