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
| Hosting on Render (free): blueprint, start command with safe proxy settings, live checks for a hosted address | Online (Phase 3, 22 Dec 2026). Known limit: the login limit counts per Cloudflare edge address, not per visitor; fixed first in Phase 4. See [docs/PHASE3-DEPLOY.md](docs/PHASE3-DEPLOY.md) |

## What does not work yet

- The chat cannot propose actions yet, so the approval engine is not connected to it (Phase 5).
- There is no phone app yet (Phase 4). The backend is online (Phase 3) and can be tested from a browser or `live_check.py`; see [docs/PHASE3-DEPLOY.md](docs/PHASE3-DEPLOY.md).
- Reminders are not delivered to the phone (Phase 6).
- No memory, web research, voice, or integrations yet.

## How it is built

- **Backend:** Python and FastAPI, in `backend/`.
- **Database and owner sign-in:** Supabase (Postgres). Row-level security is on and has no policies on purpose: only the backend, with its secret key, can read or write.
- **AI model:** Gemini through one small adapter (`backend/ai/`), so the vendor can be swapped.
- **Tests:** `backend/tests/`, run against a fake database. They need no internet and no secrets.

## Official branding

Ibrahim-AI has two approved, canonical visual assets. Use these exact files; do not redraw, regenerate, crop, stretch, or substitute them.

- **Official logo:** [`assets/branding/ibrahim-logo.png`](assets/branding/ibrahim-logo.png) — use for project identity, documentation, and (when a frontend exists) application headers and welcome/login surfaces.
- **Official assistant avatar:** [`assets/branding/ibrahim-avatar.png`](assets/branding/ibrahim-avatar.png) — use for assistant identity/profile and (when a chat frontend exists) assistant messages.

See [`assets/branding/README.md`](assets/branding/README.md) for asset details and usage rules. There is currently no frontend application in this repository, so this change installs the approved source assets and documents their intended use without inventing a frontend or changing backend behaviour.

## Run the tests

Tested on Python 3.11, 3.12 and 3.13 (the code needs 3.10 or newer).

```
cd backend
pip install -r requirements-dev.txt
python -m pytest -q
```

Expected: all tests pass (261 at the time of writing).

## Automatic checks

Every pull request, and every change to `main`, runs the same tests on GitHub (`.github/workflows/tests.yml`) on Python 3.11 and 3.13. A green tick means all passed; a red cross means do not merge. The checks use no secrets.

## Database files

`backend/migrations/` holds the SQL for every table, in date order. The first five files, run on an empty Postgres database, give the same structure as the live Ibrahim-AI database (compared on 21 Dec 2026: tables, columns, indexes, constraints, security switches and the append-only audit triggers). `20261221_phase2_usage_monthly.sql` adds the monthly usage table; it is applied to Supabase as a separate step that needs the owner's approval, and must be applied before a backend that reads it is run. One data step, linking the owner's login, is shown as a comment in `20261219_phase2_owner_auth_link.sql` so that no account id is published. A full restore procedure comes in Phase 7.

## Updating dependencies

All package versions are pinned in `backend/requirements.txt` so every install is the same. To update them, ask Claude: it re-resolves the versions, runs the tests on Python 3.11, 3.12 and 3.13, and opens a pull request. Do not edit those files by hand.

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
| `IBRAHIM_ALLOWED_ORIGINS` | no | Websites allowed to call the API from a browser, comma-separated, e.g. `https://app.example`. Empty means none. `*` is refused |
| `IBRAHIM_MAX_BODY_BYTES` | no | Largest request body accepted (default 65536) |
| `IBRAHIM_AUTH_RATE_PER_MINUTE` | no | Login and token-refresh attempts per client per minute (default 10) |

Then:

```
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

Check `http://127.0.0.1:8000/health`. An end-to-end check against the real database is in `backend/scripts/live_check.py`.

## Run it online (Phase 3)

`render.yaml` describes one free Render web service. The step-by-step phone guide, the settings to enter, the checks to run and the honest limits (sleeps after 15 idle minutes, temporary disk, free-tier hours) are in [docs/PHASE3-DEPLOY.md](docs/PHASE3-DEPLOY.md).

The server is started with `--proxy-headers` and `--forwarded-allow-ips` limited to Render's private network (never `*`, never a public range), and one worker, so a header sent from outside cannot fake a visitor's address. `backend/tests/test_deploy_config.py` proves that. **Measured after deploying:** Render's front door ends the list with a Cloudflare address, so the limit counts per Cloudflare edge address, not per real visitor. That fails safe but is weaker than designed; the fix is the first task of Phase 4.

Checks against the hosted address (the address must be `https://`):

```
cd backend
python scripts/live_check.py https://YOUR-ADDRESS.onrender.com --health-only   # waits for a sleeping host, no password
python scripts/live_check.py https://YOUR-ADDRESS.onrender.com --limit-check   # login limit cannot be dodged, no password
python scripts/live_check.py https://YOUR-ADDRESS.onrender.com                 # the full check (asks for the owner login)
```

## Safety rules in short

1. Every consequential action goes through the approval engine.
2. The server holds the truth. A phone only holds a copy.
3. Text from outside (web pages, emails, files) is data, never instructions.
4. No secrets in code, chats or logs. Message text is never logged.
5. No patient data goes to the AI model until a written privacy decision exists.

## Licence

[MIT](LICENSE). Copyright (c) 2026 Salman Yasin. Anyone may use, copy and change this code, as long as the licence notice is kept.
