# Ibrahim: Project State and Phased Plan

> Read this file first in every new session. Update the "Current status" and "Session log" sections at the end of each session, then commit.

**Product:** Ibrahim, a private, single-user personal AI assistant (native Android app + backend).
**Owner:** Salman
**Last updated:** 19 Dec 2026

---

## 1. Core rules (never break these)

1. Islamic principles lead: halal/haram boundaries, amanah, honesty, family rights.
2. Evidence before assertion: state uncertainty, separate fact from assumption.
3. Human authority: Ibrahim never makes consequential decisions alone. Approval is required for important actions.
4. Privacy by design: personal, family, health, finance and work data stay in separate domains.
5. Least privilege: access only what a task needs.
6. The AI model never grants itself permissions. Permissions are enforced by ordinary backend code.
7. Secrets (API keys, tokens) never go in code, chat or screenshots. Use Codespaces secrets or server-side secret storage.
8. Use fake data only until paid-tier privacy is confirmed. No real health, finance or workplace documents in development.
9. Build small, test each step, commit working states.
10. Keep costs near zero. Ask before adding any paid service.

---

## 2. Current environment (facts)

| Item | Value |
|---|---|
| Code host | GitHub repo `Ibrahim` (check visibility; if public, keep it free of secrets and personal data) |
| Dev machine | GitHub Codespaces (browser). Stop it after each session |
| Backend | Python + FastAPI, file `backend/main.py`, endpoint `POST /chat` |
| Run command | `cd backend && uvicorn main:app --reload` (port 8000, test at `/docs`) |
| Packages | `fastapi`, `uvicorn`, `google-genai`, `PyJWT[crypto]`, `httpx` (listed in `backend/requirements.txt`; tests add `pytest` via `requirements-dev.txt`) |
| Tests | `cd backend && pip install -r requirements-dev.txt && pytest` (no network, no real database, no real AI calls) |
| AI provider | Google Gemini API via AI Studio |
| Model | Set by env var `IBRAHIM_MODEL`, default `gemini-3.5-flash-lite` |
| Secret | `GEMINI_API_KEY` stored as a Codespaces secret (repo access: this repo only) |
| Database | Supabase project `Ibrahim-AI` (free tier, fake data only). Tables: users, devices, conversations, messages, audit_events. RLS on, no policies: only the backend secret key can read or write |
| More secrets | Codespaces secrets: `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `IBRAHIM_TOKEN_SECRET` (all repo access: this repo only) |
| Auth | Supabase Auth proves who (one owner, signups off). Backend issues 15-minute access tokens and 30-day rotating refresh tokens per device (`backend/auth.py`, `backend/db.py`) |
| Google Cloud project | `Ibrahim-AI` (kept separate from the pharmacy project) |
| Billing | Prepay, $25 credit added 18 Dec 2026, expires about Dec 2027. Auto-reload OFF. Do not close the billing account (credit would be forfeited) |
| Phone | Samsung Galaxy A71, Android 13 |

**Known gotchas**
- Model names change often. If a 404 "model no longer available" error appears, list models and update `IBRAHIM_MODEL`.
- Secrets load only when a Codespace starts. Restart it after adding or changing one.
- Billing tier in AI Studio may show "Free" for a while after setup. Verify it reads a paid tier before sending anything sensitive.
- On a phone, type JSON with straight quotes, or `/docs` returns 422.
- The pharmacy project (DuaPharmaPlus) in Google Cloud is in use. Do not delete or reuse it.
- A Supabase project named DuaPharmaPlus is in the same Supabase organization. Never read or change it.
- Supabase free projects pause after about 7 days of low activity. Resume from the dashboard; data is kept.
- Supabase secret keys (`sb_secret_...`) go on the `apikey` header only, never `Authorization`.
- Supabase recovery emails redirect to localhost:3000 and fail on a phone. Reset passwords with an admin script using the secret key from the environment.
- Phone keyboards capitalise the first letter of emails. Type the owner email in lowercase.
- The GitHub connector in Claude was read-only (403). Grant Contents read/write on this repo only, or create files with heredocs. Never paste a PAT into chat.
- The owner user row is linked to one Supabase login. Never delete and recreate that Supabase user.

---

## 3. Current status

- [x] Phase 0: foundation working.
- [x] Phase 1: identity, /health, conversation history, provider adapter, usage limit and logging. All tested 19 Dec 2026.
- [x] Phase 2, steps 2.1 to 2.3 done 19 Dec 2026: Supabase project, five tables with RLS, append-only audit_events, owner-only auth (Supabase login plus backend device tokens). 14 end-to-end checks passed.
- [ ] Verify the AI Studio billing tier shows paid (Tier 1 / Prepay) for Ibrahim-AI. Fake data only until confirmed.
- [ ] Revoke the GitHub PAT that was pasted into chat on 19 Dec 2026, if not already done.
- [x] Phase 2.4a done on branch `feature/ibrahim-v2` (19 Dec 2026): `/chat` now requires `require_owner`; 9 automated tests pass. Not yet merged to `main`.
- [x] Phase 2.4b done on branch `feature/ibrahim-v2` (19 Dec 2026): conversations and messages are saved in Supabase (`backend/conversations.py`); 21 automated tests pass. Needs one live end-to-end check from Codespaces before merging (see session log).
- [x] Phase 2.5 done on branch `feature/ibrahim-v2` (20 Dec 2026): chat actions are audited; 28 automated tests pass.
- [x] Live end-to-end check passed 20 Dec 2026 (`backend/scripts/live_check.py` in Codespaces): `/chat` refuses no token, history reaches the model, unknown conversation is 404, revoked device is 401; rows and audit events confirmed in Supabase.
- [x] Phase 2.6 done: 48 automated tests pass.
- [ ] Next up: open the pull request `feature/ibrahim-v2` into `main` and merge after review (owner decision). Then fix the Supabase Auth setting "leaked password protection" (dashboard, Auth, Passwords) and do the two open checks above (paid billing tier, revoke the pasted PAT). Then Phase 3 (tasks, reminders, approvals).
- [ ] DuaPharmaPlus integration (Phase 11) is planned only. Do not start it until the Phase 2 security work and Phase 3 approval engine are complete, and the DuaPharmaPlus source/API has been inspected.

---

## 4. Phased plan

Each phase has a goal, steps and a "done when" test. Do not start a phase until the previous one passes its test.

### Phase 0: Foundation (DONE)
Goal: prove the loop works: message in, AI reply out.
- [x] GitHub repo and Codespace
- [x] Google Cloud project, billing and API key
- [x] FastAPI `/chat` endpoint
Done when: `/docs` returns HTTP 200 with a reply.

### Phase 1: Identity and conversation memory (backend) (DONE)
Goal: Ibrahim behaves like Ibrahim and remembers the current conversation.
- [x] 1.1 Add a system instruction (name, role, Islamic principles, honesty, privacy, "ask before consequential actions", reply in the user's language: English or Urdu).
- [x] 1.2 Add `GET /health` so we can check the server is up.
- [x] 1.3 Add conversation history: send recent messages with each request, keyed by a `conversation_id`.
- [x] 1.4 Create a provider adapter (`ai/provider.py`) so the model can be swapped without rewriting the app.
- [x] 1.5 Add a monthly usage limit and request logging (no message content in logs).
Done when: Ibrahim introduces himself correctly, remembers earlier turns in one conversation, and the model is changed by editing one setting.

### Phase 2: Security and database
Goal: only the owner can use the backend, and data is stored safely.
- [x] 2.1 Create a Supabase project (free tier, development only, fake data).
- [x] 2.2 Tables: `users`, `devices`, `conversations`, `messages`, `audit_events`.
- [x] 2.3 Owner-only authentication (login, short-lived tokens, device registration).
- [x] 2.4 Protect every endpoint. Requests without a valid token are rejected. (2.4a: `/chat` protected, `/health` stays public by design. 2.4b: conversations saved in the database. API change: `conversation_id` is now optional and must be a UUID; omit it to start a new conversation, then send back the id returned.)
- [x] 2.5 Audit log: record logins and actions, append-only. Auth events and chat events (`chat_ok`, `chat_denied`, `chat_error`) are recorded with ids and reasons only, never message text. An audit failure never breaks a chat.
- [x] 2.6 Add basic automated tests for auth and access rules. `backend/tests/` covers `/chat` access, conversations, chat audit, login (bad, expired, wrong-audience and non-owner tokens, device limit), refresh rotation and reuse detection, device list and revoke. 48 tests, all with a mocked database. Checked by deliberately breaking five security rules: every break was caught.
Done when: an unauthenticated request is refused, a revoked device stops working, and conversations are saved in the database.

### Phase 3: Tasks, reminders and approvals
Goal: the first useful assistant features, with controlled actions.
- [ ] 3.1 Tables: `tasks`, `reminders`, `approvals`.
- [ ] 3.2 Create, edit and complete tasks through chat and API.
- [ ] 3.3 Policy engine in plain code: low-risk actions run automatically, consequential ones create a pending approval.
- [ ] 3.4 Approve or reject endpoints. Execute only the exact approved action.
- [ ] 3.5 Tests: an action cannot bypass approval, and a prompt-injection attempt cannot call a forbidden tool.
Done when: Ibrahim proposes a task, waits for approval, then creates it, and the audit log shows each step.

### Phase 4: Android app (first installable version)
Goal: a native app Salman can use daily.
- [ ] 4.1 Android project (Kotlin + Jetpack Compose) in `android/`.
- [ ] 4.2 GitHub Actions workflow that builds an APK in the cloud.
- [ ] 4.3 Login screen, PIN lock and 5-minute inactivity lock.
- [ ] 4.4 Chat screen and task list.
- [ ] 4.5 Deploy the backend to a hosting service (decide on cost first).
- [ ] 4.6 Install the APK on the Galaxy A71 and test.
Done when: chat and tasks work from the phone against the deployed backend.

### Phase 5: Reminders and offline
- [ ] Local reminders (AlarmManager), sync (WorkManager), local database (Room).
- [ ] Reminders survive a phone restart and work with no internet.
- [ ] Prayer-time reminders (location and calculation method to be chosen).
Done when: reminders fire on time offline and after reboot.

### Phase 6: Memory and knowledge
- [ ] Proposed-memory queue: Ibrahim suggests, Salman approves.
- [ ] Profile, episodic and knowledge memory layers with source, date and sensitivity.
- [ ] Search over notes and documents (PostgreSQL full-text first).
- [ ] Data export and deletion with explicit approval.

### Phase 7: Google integrations (progressive permissions)
- [ ] Calendar first, then Contacts and Sheets, then Drive (file-level access).
- [ ] Gmail read-only only after checking OAuth verification rules.
- [ ] Google Keep is not supported for personal accounts. Use Ibrahim's own notes.

### Phase 8: Life domains
- [ ] Islamic life (Salah, Quran target, Adhkar, Ramadan, Zakat calculation).
- [ ] Health tracking (decision support only, never diagnosis).
- [ ] Personal finance (manual entry only, no bank access).
- [ ] Family dates and commitments.

### Phase 9: Professional and multimodal
- [ ] Work task and follow-up tracking, kept isolated from personal and future-business data.
- [ ] Voice notes, images and PDFs. Confidential documents only with an approved data-handling arrangement.

### Phase 10: WhatsApp and hardening
- [ ] Check WhatsApp eligibility and Meta's AI-provider rules before building anything.
- [ ] Backup and restore test, cost review, security review, release notes.

### Phase 11: DuaPharmaPlus integration (PLANNED — NOT IMPLEMENTED)
**Goal:** Let Ibrahim provide pharmacy insights and prepare approved business actions while DuaPharmaPlus remains the sole source of truth for pharmacy records.

**Non-negotiable architecture and safety rules**
- Ibrahim must not connect directly to the DuaPharmaPlus Supabase project, database, tables, or SQL interface.
- Do not copy the pharmacy database into Ibrahim's Supabase. Keep the two Supabase projects, Google Cloud projects, credentials, and deployment environments separate.
- DuaPharmaPlus exposes a narrow, documented HTTPS integration API through its own existing backend or an appropriately secured server-side function. That API alone reads or changes pharmacy data using DuaPharmaPlus's existing business rules.
- Use a dedicated integration identity with least-privilege scopes. Authenticate server-to-server; keep credentials only in Ibrahim's backend secret store. Never put them in the Android app, prompts, repository, logs, or chat.
- The DuaPharmaPlus API must derive the authorised owner/tenant from verified credentials, not trust an owner ID supplied in a request.
- The model may propose an operation, but ordinary backend policy code enforces permissions and approval. Never allow AI-generated SQL or arbitrary URLs/tool calls.

**11.1 — Discovery and contract**
- [ ] Obtain and inspect the DuaPharmaPlus source repository and current backend/API architecture.
- [ ] Map the existing authentication, roles, business rules, relevant data models and audit facilities without changing production data or schema.
- [ ] Agree a versioned API contract, data classification, allowed fields, rate limits and error behaviour.
Done when: every proposed operation has a documented owner, permission, request/response schema and test plan.

**11.2 — Secure integration foundation**
- [ ] Add a dedicated pharmacy API client in Ibrahim's backend (proposed location: `backend/integrations/pharmacy_client.py`).
- [ ] Add typed request/response schemas and a central permission map; deny by default.
- [ ] Configure server-side credentials through environment/secret storage, with rotation and short-lived tokens where supported.
- [ ] Add timeouts, bounded retries, rate limits, request IDs and safe error handling; never log secrets or sensitive payloads.
Done when: Ibrahim can authenticate to a test/staging API and all unauthorised or out-of-scope calls are rejected.

**11.3 — Read-only pharmacy data**
- [ ] Start with a small allowlist: dashboard summaries, product catalogue, stock levels, expiry reports, suppliers, purchase history and aggregated sales/expense summaries, subject to DuaPharmaPlus permissions.
- [ ] Exclude patient, prescription and other sensitive personal/health records from the initial integration.
- [ ] Minimise returned fields and cache only what is necessary, with explicit short retention.
- [ ] Compare Ibrahim's totals with DuaPharmaPlus's existing reports using test data.
Done when: read-only queries match the source app's reports and cannot mutate pharmacy records.

**11.4 — Approval and audit bridge**
- [ ] Extend Ibrahim's Phase 3 approval engine to hold a pharmacy action proposal, its exact payload hash, requester, expiry and status.
- [ ] Show the exact affected records, quantities, prices and financial impact before approval.
- [ ] Require a fresh approval if the proposal or relevant source state changes; approvals are single-use and expire.
- [ ] Record proposal, approval/rejection, API execution and result in Ibrahim's audit log, with a correlation ID.
Done when: replayed, expired, altered, duplicate or unauthorised proposals cannot execute.

**11.5 — Controlled write operations**
- [ ] Begin with low-risk draft creation (for example, a purchase-order draft) if the DuaPharmaPlus API already supports it.
- [ ] Add further operations only after separate review: stock-adjustment requests, price-change proposals, expense entries or supplier-payment requests.
- [ ] DuaPharmaPlus revalidates current records, business rules, permissions and approval immediately before execution.
- [ ] Use idempotency keys and source-side audit records where supported; never treat a timeout as proof that an action failed.
- [ ] Do not enable direct posting, payment, stock mutation or other consequential execution until each operation has its own explicit approval and tested safeguards.
Done when: only the exact approved, still-valid operation executes once through DuaPharmaPlus's own backend and the result is independently verifiable there.

**11.6 — Security and operational verification**
- [ ] Test wrong identity, missing/expired token, scope escalation, cross-tenant access, prompt injection, replay, duplicate delivery, stale data, rate limiting and upstream outage.
- [ ] Verify that no pharmacy secrets or sensitive pharmacy data appear in Android builds, prompts, logs, analytics or Ibrahim's database.
- [ ] Add integration health checks, alerting for repeated failures and a kill switch to disable the integration.
- [ ] Review backups, retention, access revocation and incident response before production enablement.
Done when: security tests pass, access can be revoked quickly, and the integration can be disabled without affecting either app.

**11.7 — Progressive rollout**
- [ ] Use fake/test data and a staging environment first.
- [ ] Run read-only mode and reconcile results with DuaPharmaPlus.
- [ ] Enable one approved action at a time after owner review.
- [ ] Document supported commands, permissions, limitations and recovery procedures.
Done when: each enabled capability has passed its own acceptance tests and can be independently disabled.

**Dependency:** Do not begin Phase 11 implementation until Phase 2 (especially endpoint protection and audit tests) and Phase 3 (approval engine) pass. Phase 11.1 discovery may be done read-only before then. Do not modify DuaPharmaPlus until its repository and existing architecture have been inspected and a separate change is explicitly authorised.

---

## 5. Rules for working in each session

1. Open this file and the latest commit before starting.
2. Pick the next unchecked step. Do one step at a time.
3. Test it, then commit with a clear message.
4. Update "Current status" and the "Session log" below.
5. Stop the Codespace when finished.

**Starting a new chat with Claude:** paste this message first:

> I am building Ibrahim, a private personal AI assistant. Read the ROADMAP.md below (paste its contents). Continue from the next unchecked step. I work from a phone, so give short, copy-paste commands. Never ask me to paste secrets or keys.

---

## 6. Session log

| Date | What was done | Next step |
|---|---|---|
| 19 Dec 2026 | Google Cloud cleanup, prepaid billing, API key, Codespace, working `/chat` endpoint, committed to GitHub | Verify paid tier; Phase 1 step 1.1 |
| 19 Dec 2026 | Phase 1 complete: system instruction, /health, conversation history (in memory), provider adapter (ai/provider.py), monthly request limit (usage.py, default 500) and request logging without message content. Learned: use two terminals (one for uvicorn, one for git) | Verify paid tier; Phase 2 step 2.1 |
| 19 Dec 2026 | Phase 2.1 to 2.3 complete: Supabase Ibrahim-AI project, tables with RLS (backend key only), append-only audit_events, single-owner index, backend/db.py and backend/auth.py (/auth/login, /auth/refresh, /auth/me, /auth/devices, revoke). Verified with a scripted end-to-end test and audit rows. Learned: secret key goes on apikey header only; recovery email redirects to localhost:3000 so the password was reset with an admin script; GitHub connector was read-only so files were made with heredocs | Verify paid tier; Phase 2 step 2.4 |
| 19 Dec 2026 | Added Phase 11 planning for a secure DuaPharmaPlus API integration. No pharmacy credentials, database access, schema changes or runtime integration were added. Kept Phase 11 implementation blocked on Phase 2 security and Phase 3 approvals. | Continue Phase 2.4; later inspect DuaPharmaPlus source/API read-only for Phase 11.1 |
| 19 Dec 2026 | Started Ibrahim V2 integration. Assessed Jarvis (MIT) and nanoMuse (GPL-3.0-or-later); decision: take concepts only, no source copied from either. Created branch `feature/ibrahim-v2`. Phase 2.4a: added `backend/requirements.txt`, pytest setup with a fake database, 9 tests (7 failed before the fix, as intended), and protected `/chat` with `require_owner`. | Phase 2.4b: conversations in the database; then 2.5 audit for chat |
| 19 Dec 2026 | Phase 2.4b: inspected the live Ibrahim-AI schema (read-only; RLS on, no policies, as designed). Rolled-back SQL check confirmed ordered bulk insert, the role check (`user`/`assistant` only) and client-supplied conversation ids. Added `backend/conversations.py`; `/chat` now loads the last 10 messages from the database, saves each question and answer in one request, filters every lookup by the owner's user id, and returns 404 for missing or foreign conversations. Nothing is saved if the AI call fails; usage is still counted if saving fails. 12 new tests (21 total). Not yet run against the real database through the backend. | Live check in Codespaces: login, two `/chat` calls with the returned id, confirm rows; then 2.5 |
| 20 Dec 2026 | Phase 2.5: `/chat` now writes `chat_ok` (conversation id, new or not, token count), `chat_denied` (conversation_not_found, monthly_limit) and `chat_error` (provider_error) to `audit_events` with the owner's user and device ids. Tests check no message or reply text is ever audited and that an audit failure cannot break a chat. 28 tests pass locally and 21 passed in Codespaces before this step. | Live end-to-end check, then 2.6, then pull request to `main` |
| 20 Dec 2026 | Live check passed in Codespaces and confirmed in the database (one conversation, 4 messages, audit events chat_ok x2, chat_denied, login_ok, device_revoked; temporary device revoked). Phase 2.6: 20 new tests for login, refresh, reuse detection, device list and revoke; fake database now honours `select` columns. Mutation check: five deliberate security breaks, all caught. 48 tests. Supabase advisor: only note is leaked-password protection is off (owner dashboard setting). | Pull request to `main`, then Phase 3 |
