"""Live end-to-end check against a RUNNING backend and the real database.

Against your own Codespace (run the server first: uvicorn main:app --reload):

    cd backend && python scripts/live_check.py

Against the hosted backend (Phase 3), give its https address:

    cd backend && python scripts/live_check.py https://YOUR-ADDRESS.onrender.com

Two shorter checks need no password:

    python scripts/live_check.py ADDRESS --health-only   waits for the host to wake up, shows how long it took
    python scripts/live_check.py ADDRESS --limit-check   proves a made-up address header cannot dodge the login limit

The full check asks for the owner e-mail and password (typed hidden, never stored or
printed), logs in as a temporary device, sends two chat messages in one
conversation, then revokes the temporary device. It uses the real Gemini
key, so it costs 2 requests of the monthly limit.

Needs SUPABASE_URL in the environment (the Codespaces secret already set).
The publishable key below is public by design (it ships inside any app).
"""
import argparse
import getpass
import os
import sys
import time
import uuid
from urllib.parse import urlsplit

import httpx

PUBLISHABLE_KEY = os.environ.get(
    "SUPABASE_PUBLISHABLE_KEY", "sb_publishable_2BUqltmg-UkjqlFB5VwiKw_R_jfMD2U"
)
DEFAULT_BACKEND = os.environ.get("IBRAHIM_BACKEND_URL", "http://127.0.0.1:8000")


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def normalise_backend_url(raw):
    """Clean up the address, or raise ValueError. Passwords and tokens are only ever
    sent over https (plain http is allowed for the owner's own local server)."""
    raw = (raw or "").strip()
    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("The address must start with https:// (example: https://name.onrender.com)")
    if "@" in parts.netloc:
        raise ValueError("Do not put a user name or password in the address")
    if parts.scheme == "http" and parts.hostname not in LOCAL_HOSTS:
        raise ValueError("Use https:// : passwords and tokens must never travel over plain http")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("Give only the address (https://name.onrender.com), not a page of it")
    return f"{parts.scheme}://{parts.netloc}"


def normalise_supabase_url(raw):
    """The database address must be https: the owner's password is sent to it."""
    raw = (raw or "").strip()
    if urlsplit(raw).scheme != "https":
        raise ValueError("SUPABASE_URL must start with https:// (the password is sent to it)")
    return normalise_backend_url(raw)


def run_friendly(function, *args):
    """Run a check; a host that stays down or cannot be reached ends with a sentence, not a traceback."""
    try:
        return function(*args)
    except TimeoutError as problem:
        sys.exit(f"FAIL  {problem}. The host may be down or still starting: look at the service's "
                 "Logs tab in Render, wait a few minutes and run this again.")
    except httpx.TransportError as problem:
        sys.exit(f"FAIL  Could not reach the server ({type(problem).__name__}). Check the address and "
                 "that the service shows Live in Render.")


def is_local(address):
    return urlsplit(address).hostname in LOCAL_HOSTS


def wait_for_health(get, sleep=time.sleep, clock=time.monotonic, say=print,
                    patience=240, interval=5):
    """Wait until the server answers /health with exactly {"status": "ok"}.

    `get()` returns (status code, parsed JSON or None) and may raise a network error.
    A free host sleeps when idle and takes about a minute to wake, so errors and
    "loading" pages are retried. Returns the seconds waited; raises TimeoutError.
    """
    began = clock()
    told = False
    while True:
        try:
            status, body = get()
            if status == 200 and body == {"status": "ok"}:
                return clock() - began
        except httpx.TransportError:
            pass
        if clock() - began + interval > patience:
            raise TimeoutError(f"No healthy answer after {patience} seconds")
        if not told:
            say("      The server is waking up (a free host sleeps when idle). Waiting...")
            told = True
        sleep(interval)


def first_blocked_attempt(post, attempts=15):
    """Send `attempts` failing logins, each claiming a different made-up client address
    in X-Forwarded-For. Returns the attempt number that was answered 429, or None.

    If the server believed the header, every attempt would look like a new person and
    none would be blocked. `post(headers)` returns the status code.
    """
    for number in range(1, attempts + 1):
        fake = f"198.51.100.{number}, 203.0.113.{uuid.uuid4().int % 250 + 1}"
        if post({"X-Forwarded-For": fake}) == 429:
            return number
    return None


def step(ok, label, extra=""):
    print(("PASS  " if ok else "FAIL  ") + label + (f"  {extra}" if extra else ""))
    if not ok:
        sys.exit(1)


def main(backend):
    if not os.environ.get("SUPABASE_URL", "").strip():
        sys.exit("SUPABASE_URL is not set. Restart the Codespace so secrets load.")
    try:
        supabase = normalise_supabase_url(os.environ["SUPABASE_URL"])
    except ValueError as problem:
        sys.exit(f"Address problem: {problem}")
    email = input("Owner e-mail (lowercase): ").strip().lower()
    password = getpass.getpass("Owner password (hidden): ")

    with httpx.Client(timeout=90) as c:
        seconds = wait_for_health(lambda: _get_health(c, backend))
        step(True, "server is up", f"({backend}, answered after {seconds:.0f} s)")

        r = c.post(f"{backend}/chat", json={"message": "hi"})
        step(r.status_code == 401, "/chat refuses a request with no token", f"got {r.status_code}")

        r = c.post(
            f"{supabase}/auth/v1/token?grant_type=password",
            headers={"apikey": PUBLISHABLE_KEY},
            json={"email": email, "password": password},
        )
        step(r.status_code == 200, "Supabase login", f"got {r.status_code}")
        supabase_token = r.json()["access_token"]

        r = c.post(
            f"{backend}/auth/login",
            headers={"Authorization": f"Bearer {supabase_token}"},
            json={"device_name": "live-check (temporary)"},
        )
        step(r.status_code == 200, "backend device login", f"got {r.status_code}")
        tokens = r.json()
        auth = {"Authorization": f"Bearer {tokens['access_token']}"}
        device_id = tokens["device_id"]

        try:
            r = c.post(f"{backend}/chat", headers=auth,
                       json={"message": "Salam. Please remember the word: lantern."})
            step(r.status_code == 200, "chat 1 (new conversation)", f"got {r.status_code}")
            conv = r.json()["conversation_id"]
            print("      conversation_id:", conv)
            print("      reply:", r.json()["reply"][:200].replace("\n", " "))

            r = c.post(f"{backend}/chat", headers=auth,
                       json={"message": "What word did I ask you to remember?",
                             "conversation_id": conv})
            step(r.status_code == 200, "chat 2 (same conversation)", f"got {r.status_code}")
            reply = r.json()["reply"]
            print("      reply:", reply[:200].replace("\n", " "))
            step("lantern" in reply.lower(), "history reached the model (reply mentions the word)")

            r = c.post(f"{backend}/chat", headers=auth,
                       json={"message": "hi",
                             "conversation_id": "00000000-0000-4000-8000-000000000000"})
            step(r.status_code == 404, "unknown conversation is refused", f"got {r.status_code}")
        finally:
            r = c.post(f"{backend}/auth/devices/{device_id}/revoke", headers=auth)
            print(("PASS  " if r.status_code == 200 else "WARN  ")
                  + f"temporary device revoked (got {r.status_code})")

        r = c.post(f"{backend}/chat", headers=auth, json={"message": "hi"})
        step(r.status_code == 401, "revoked device is refused", f"got {r.status_code}")

    print("\nAll checks passed. Tell Claude: live check passed, conversation", conv)


def _get_health(client, backend):
    r = client.get(f"{backend}/health")
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, None


def health_only(backend):
    """No password: wait for the server to answer /health and say how long it took."""
    with httpx.Client(timeout=90) as c:
        seconds = wait_for_health(lambda: _get_health(c, backend))
    step(True, "/health answered ok", f"({backend}, after {seconds:.0f} seconds)")
    if seconds > 20:
        print("      That was a wake-up from sleep. A free host sleeps after 15 idle minutes.")
    else:
        print("      The server was already awake.")


def limit_check(backend):
    """No password: prove that made-up X-Forwarded-For headers cannot dodge the login limit."""
    if is_local(backend):
        sys.exit("--limit-check is for the hosted address. A caller on your own computer counts as "
                 "a trusted front door, so the result would be misleading here.")
    with httpx.Client(timeout=90) as c:
        wait_for_health(lambda: _get_health(c, backend))

        def post(headers):
            r = c.post(f"{backend}/auth/login", json={"device_name": "limit-check"},
                       headers={**headers, "Authorization": "Bearer not-a-real-token"})
            return r.status_code

        blocked_at = first_blocked_attempt(post, attempts=15)
    step(blocked_at is not None,
         "a made-up address in the header did not dodge the login limit",
         f"(blocked at attempt {blocked_at})" if blocked_at else
         "(never blocked in 15 tries: the server believes a header sent from outside)")
    print("      This proves only that a forged header is NOT believed. That the server sees the real")
    print("      visitor (not the host's front door) is confirmed from Render's logs: tell Claude.")
    print("      This connection is now blocked for up to a minute. Wait a minute before the full check.")


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Live check of a running Ibrahim backend.")
    parser.add_argument("url", nargs="?", default=DEFAULT_BACKEND,
                        help="backend address, e.g. https://ibrahim-backend.onrender.com "
                             "(default: IBRAHIM_BACKEND_URL or http://127.0.0.1:8000)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--health-only", action="store_true",
                      help="only wait for /health (no password needed)")
    mode.add_argument("--limit-check", action="store_true",
                      help="only prove the login limit cannot be dodged with a header (no password needed)")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = parse_args(sys.argv[1:])
    try:
        address = normalise_backend_url(args.url)
    except ValueError as problem:
        sys.exit(f"Address problem: {problem}")
    if args.health_only:
        run_friendly(health_only, address)
    elif args.limit_check:
        run_friendly(limit_check, address)
    else:
        run_friendly(main, address)
