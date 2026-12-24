"""Sign-in for the web app: the long-lived token stays in a cookie scripts cannot read."""
import os

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response

import auth
import ratelimit

router = APIRouter(prefix="/auth/web", tags=["web"])
COOKIE = "ibr_rt"


def _from_app(x_ibrahim: str | None = Header(default=None)):
    # Another site cannot send a custom header without a CORS preflight, which fails.
    if x_ibrahim != "web":
        raise HTTPException(status_code=403, detail="Forbidden")


def _keep(response, tokens):
    response.set_cookie(COOKIE, tokens.pop("refresh_token"),
                        max_age=auth.REFRESH_TTL_DAYS * 86400, path="/auth/web",
                        httponly=True, secure=True, samesite="strict")
    return tokens


def _rotate(token):
    req = auth.RefreshRequest(refresh_token=token or "-" * 20)
    return auth.rotate(req.refresh_token, forgive_lost_reply=True)


guards = [Depends(_from_app), Depends(ratelimit.auth_limit)]


@router.get("/config")
def config():
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
    # Refuse anything but a publishable key, so a secret key can never be handed out.
    if not url or not key.startswith("sb_publishable_"):
        raise HTTPException(status_code=503, detail="Sign-in is not set up")
    return {"supabase_url": url, "publishable_key": key}


@router.post("/login", dependencies=guards)
def login(req: auth.LoginRequest, response: Response,
          authorization: str | None = Header(default=None)):
    return _keep(response, auth.login(req, authorization))


@router.post("/refresh", dependencies=guards)
def refresh(response: Response, ibr_rt: str | None = Cookie(default=None)):
    if not ibr_rt:  # just not signed in: not a failed attempt
        raise HTTPException(status_code=401, detail="Not signed in")
    return _keep(response, _rotate(ibr_rt))


@router.post("/logout", dependencies=guards)
def logout(response: Response, ibr_rt: str | None = Cookie(default=None)):
    tokens = _rotate(ibr_rt)  # proves the cookie is good before revoking anything
    owner = auth.require_owner(f"Bearer {tokens['access_token']}")
    auth.revoke_device(owner["device_id"], owner)
    response.delete_cookie(COOKIE, path="/auth/web", secure=True, httponly=True, samesite="strict")
    return {"ok": True}
