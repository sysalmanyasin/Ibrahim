"""Live end-to-end check against a RUNNING backend and the real database.

Run the server first (uvicorn main:app --reload), then in a second terminal:

    cd backend && python scripts/live_check.py

It asks for the owner e-mail and password (typed hidden, never stored or
printed), logs in as a temporary device, sends two chat messages in one
conversation, then revokes the temporary device. It uses the real Gemini
key, so it costs 2 requests of the monthly limit.

Needs SUPABASE_URL in the environment (the Codespaces secret already set).
The publishable key below is public by design (it ships inside any app).
"""
import getpass
import os
import sys

import httpx

PUBLISHABLE_KEY = os.environ.get(
    "SUPABASE_PUBLISHABLE_KEY", "sb_publishable_2BUqltmg-UkjqlFB5VwiKw_R_jfMD2U"
)
BACKEND = os.environ.get("IBRAHIM_BACKEND_URL", "http://127.0.0.1:8000")


def step(ok, label, extra=""):
    print(("PASS  " if ok else "FAIL  ") + label + (f"  {extra}" if extra else ""))
    if not ok:
        sys.exit(1)


def main():
    supabase = os.environ.get("SUPABASE_URL", "").rstrip("/")
    if not supabase:
        sys.exit("SUPABASE_URL is not set. Restart the Codespace so secrets load.")
    email = input("Owner e-mail (lowercase): ").strip().lower()
    password = getpass.getpass("Owner password (hidden): ")

    with httpx.Client(timeout=60) as c:
        r = c.get(f"{BACKEND}/health")
        step(r.status_code == 200, "server is up", f"({BACKEND})")

        r = c.post(f"{BACKEND}/chat", json={"message": "hi"})
        step(r.status_code == 401, "/chat refuses a request with no token", f"got {r.status_code}")

        r = c.post(
            f"{supabase}/auth/v1/token?grant_type=password",
            headers={"apikey": PUBLISHABLE_KEY},
            json={"email": email, "password": password},
        )
        step(r.status_code == 200, "Supabase login", f"got {r.status_code}")
        supabase_token = r.json()["access_token"]

        r = c.post(
            f"{BACKEND}/auth/login",
            headers={"Authorization": f"Bearer {supabase_token}"},
            json={"device_name": "live-check (temporary)"},
        )
        step(r.status_code == 200, "backend device login", f"got {r.status_code}")
        tokens = r.json()
        auth = {"Authorization": f"Bearer {tokens['access_token']}"}
        device_id = tokens["device_id"]

        try:
            r = c.post(f"{BACKEND}/chat", headers=auth,
                       json={"message": "Salam. Please remember the word: lantern."})
            step(r.status_code == 200, "chat 1 (new conversation)", f"got {r.status_code}")
            conv = r.json()["conversation_id"]
            print("      conversation_id:", conv)
            print("      reply:", r.json()["reply"][:200].replace("\n", " "))

            r = c.post(f"{BACKEND}/chat", headers=auth,
                       json={"message": "What word did I ask you to remember?",
                             "conversation_id": conv})
            step(r.status_code == 200, "chat 2 (same conversation)", f"got {r.status_code}")
            reply = r.json()["reply"]
            print("      reply:", reply[:200].replace("\n", " "))
            step("lantern" in reply.lower(), "history reached the model (reply mentions the word)")

            r = c.post(f"{BACKEND}/chat", headers=auth,
                       json={"message": "hi",
                             "conversation_id": "00000000-0000-4000-8000-000000000000"})
            step(r.status_code == 404, "unknown conversation is refused", f"got {r.status_code}")
        finally:
            r = c.post(f"{BACKEND}/auth/devices/{device_id}/revoke", headers=auth)
            print(("PASS  " if r.status_code == 200 else "WARN  ")
                  + f"temporary device revoked (got {r.status_code})")

        r = c.post(f"{BACKEND}/chat", headers=auth, json={"message": "hi"})
        step(r.status_code == 401, "revoked device is refused", f"got {r.status_code}")

    print("\nAll checks passed. Tell Claude: live check passed, conversation", conv)


if __name__ == "__main__":
    main()
