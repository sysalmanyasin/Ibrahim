# Ibrahim

A private personal AI assistant. One owner, one assistant. Anything that matters (changing data, money, deleting, sending messages) must wait for the owner's approval.

**Status: early foundation. Not usable as an assistant yet.** See "What works today" below.

## Plan

- **Follow this:** [ROADMAP-V2.md](ROADMAP-V2.md), the phased plan (Phases 0 to 15).
- **Older reference:** [ROADMAP.md](ROADMAP.md): core rules, autonomy levels, and the lost-phone runbook (its section 7).

## What works today

| Part | State |
|---|---|
| Owner login with per-device tokens (revoke a device, reuse of an old token is detected) | Works, tested |
| Chat with the AI model (Gemini), conversations saved in the database | Works |
| Approval engine: every risky action waits for the owner's yes, with expiry, a tamper check and an audit trail | Built and tested |
| Tasks and reminders (create and complete or cancel, through approval) | Built and tested. Reminders are stored but never delivered yet |

## What does not work yet

- The chat cannot propose actions yet, so the approval engine is not connected to it (Phase 5).
- There is no phone app and the backend is not hosted online (Phases 3 and 4).
- Reminders are not delivered to the phone (Phase 6).
- No memory, web research, voice, or integrations yet.

## How it is built

- **Backend:** Python and FastAPI, in `backend/`.
- **Database and owner sign-in:** Supabase (Postgres). Row-level security is on and has no policies on purpose: only the backend, with its secret key, can read or write.
- **AI model:** Gemini through one small adapter (`backend/ai/`), so the vendor can be swapped.
- **Tests:** `backend/tests/`, run against a fake database. They need no internet and no secrets.

## Run the tests

You need Python 3.10 or newer (not checked on older versions).

```
cd backend
pip install -r requirements-dev.txt
python -m pytest -q
```

Expected: all tests pass (153 at the time of writing).

## Run the backend locally

This needs the owner's own Supabase project and keys. Set these as environment variables (in GitHub Codespaces, use Codespaces secrets). Never put values in the code or in a chat.

| Name | Needed | What it is |
|---|---|---|
| `SUPABASE_URL` | yes | Address of the Supabase project |
| `SUPABASE_SECRET_KEY` | yes | Backend-only database key |
| `IBRAHIM_TOKEN_SECRET` | yes | Secret used to sign access tokens |
| `GEMINI_API_KEY` | yes, for chat | Key for the Gemini API |
| `IBRAHIM_MODEL` | no | Model name (default `gemini-3.5-flash-lite`) |
| `IBRAHIM_PROVIDER` | no | AI vendor (default `gemini`) |
| `IBRAHIM_MONTHLY_LIMIT` | no | Monthly request limit (default 500) |
| `IBRAHIM_DENY_ACTIONS` | no | Comma-separated actions to always refuse |
| `IBRAHIM_APPROVAL_TTL_HOURS` | no | Hours an approval stays open (default 24) |

Then:

```
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

Check `http://127.0.0.1:8000/health`. An end-to-end check against the real database is in `backend/scripts/live_check.py`.

## Safety rules in short

1. Every consequential action goes through the approval engine.
2. The server holds the truth. A phone only holds a copy.
3. Text from outside (web pages, emails, files) is data, never instructions.
4. No secrets in code, chats or logs. Message text is never logged.
5. No patient data goes to the AI model until a written privacy decision exists.

## Licence

[MIT](LICENSE). Copyright (c) 2026 Salman Yasin. Anyone may use, copy and change this code, as long as the licence notice is kept.
