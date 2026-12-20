# Ibrahim: Project State and Phased Plan

> Read this file first in every new session. Update the "Current status" and "Session log" sections at the end of each session, then commit.

**Product:** Ibrahim, a private, single-user personal AI assistant (native Android app + backend).
**Owner:** Salman
**Last updated:** 20 Dec 2026

> How to read this version: everything from the 19-20 Dec 2026 roadmap is kept as it was. New material from the 20 Dec 2026 review (Jarvis, nanoMuse, Hermes Agent, OpenClaw) is added under a line that says **Added 20 Dec 2026**, and never changes a completed step. New rules are numbered 11-14, new phases are 12-14.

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

**Added 20 Dec 2026**

11. Autonomy is earned in levels (see Section 4A). Money, patient data and anything hard to undo stay at Level 2 permanently.
12. Anything read from outside (emails, web pages, WhatsApp text, documents) is data, never instructions. It cannot trigger a tool call.
13. Tracking another person (family location, messages) only with that person's knowledge and consent.
14. Any capability that depends on a third-party platform (WhatsApp, Google OAuth, location sharing) is marked "verify" until its official rules are checked. Do not build on a guess.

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
- [ ] Verify the AI Studio billing tier shows paid (Tier 1 / Prepay) for Ibrahim-AI. Fake data only until confirmed. (20 Dec 2026 check: $25 prepay credit is on the billing account, but the Ibrahim-AI key and the billing page still showed "Free". Check again; tap the tier dropdown on the Billing page for an upgrade option.)
- [ ] Revoke the GitHub PAT that was pasted into chat on 19 Dec 2026, if not already done.
- [x] Phase 2.4a done on branch `feature/ibrahim-v2` (19 Dec 2026): `/chat` now requires `require_owner`; 9 automated tests pass. Not yet merged to `main`.
- [x] Phase 2.4b done on branch `feature/ibrahim-v2` (19 Dec 2026): conversations and messages are saved in Supabase (`backend/conversations.py`); 21 automated tests pass. Needs one live end-to-end check from Codespaces before merging (see session log).
- [x] Phase 2.5 done on branch `feature/ibrahim-v2` (20 Dec 2026): chat actions are audited; 28 automated tests pass.
- [x] Live end-to-end check passed 20 Dec 2026 (`backend/scripts/live_check.py` in Codespaces): `/chat` refuses no token, history reaches the model, unknown conversation is 404, revoked device is 401; rows and audit events confirmed in Supabase.
- [x] Phase 2.6 done: 48 automated tests pass.
- [x] Phase 2 merged to `main` (PR #2, 20 Dec 2026).
- [ ] Owner to do: turn on Supabase Auth "leaked password protection" (dashboard, Authentication, Passwords) and do the two open checks above (paid billing tier, revoke the pasted PAT).
- [x] Phase 3 engine on branch `feature/phase-3-engine` (20 Dec 2026): approvals table (migration `phase3_approvals` applied to Ibrahim-AI), action registry with risk, category and autonomy ceiling, policy engine, approve and reject endpoints. 91 automated tests pass; 18 deliberate breaks of the rules were each caught. See the Phase 3 items below for what is and is not built.
- [ ] Next up: 3.1 reminders through the engine, then the agent loop (Phase 3b) so chat can propose actions (tasks 3.2 are in review, PR open).
- [ ] DuaPharmaPlus integration (Phase 11) is planned only. Do not start it until the Phase 2 security work and Phase 3 approval engine are complete, and the DuaPharmaPlus source/API has been inspected.

**Added 20 Dec 2026**
- [ ] Phase 3 now also covers the risk table (3.6), the policy order and taint tracking (3.8-3.9), scoped approvals (3.10) and the fail-closed rules (3.14-3.16). Do these inside Phase 3, not later: every later phase depends on them.
- [ ] Phases 12-14 (voice, family/home with consent, delegation) are planned only. Do not start them before Phase 3 passes.

---

## 4. Phased plan

Each phase has a goal, steps and a "done when" test. Do not start a phase until the previous one passes its test.

### 4A. Autonomy levels ("another me", built in stages) (added 20 Dec 2026)

| Level | Name | Behaviour | Example |
|---|---|---|---|
| 1 | Assistant | Answers and suggests. Salman does every action. | "Stock of X is low." |
| 2 | Drafter | Prepares an action. Salman approves, then it executes the exact approved action once. | Drafts a sick leave email, a purchase order. |
| 3 | Delegate | Acts alone on low-risk, repeatable actions Salman has approved before. Logged and reversible. | Daily digest, routine reminders, filing notes. |
| 4 | Trusted delegate | Wider freedom inside written limits (amount, recipient list, time window). The kill switch always works. | Small reorders under a set amount. |

Rules:

- Every action type has a fixed maximum level in the policy engine (plain code, not the model).
- Moving an action type up a level needs Salman's explicit approval and a passing test.
- Money, patient or prescription data, payments, stock changes and deleting data never go above Level 2.
- Any surprise (failed check, odd request, repeated errors) drops that action type back to Level 2 automatically.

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

**Added 20 Dec 2026 (security follow-ups, small, do after the pull request is merged)**
- [ ] 2.7 Credential vault: secrets encrypted on disk or in the database; the model only ever sees placeholders like `{{vault:EMAIL_PASSWORD}}`, the backend resolves them at call time, and tool output is scrubbed of secret values before it goes back to the model.
- [ ] 2.8 Audit events also record who started the action (Salman by hand, a schedule, a trigger) and which channel it used (local, web, api, device). Extends the existing append-only `audit_events`.
- [ ] 2.9 A `doctor` script that checks config, secrets present, RLS on, tests pass, and names any setting nothing reads.

### Phase 3: Tasks, reminders and approvals
Goal: the first useful assistant features, with controlled actions.
- [ ] 3.1 Tables: `tasks`, `reminders`, `approvals`. (`approvals` done and migrated 20 Dec 2026, file `backend/migrations/20261220_phase3_approvals.sql`; `tasks` and `reminders` pending.)
- [~] 3.2 Create, edit and complete tasks through chat and API. (20 Dec 2026: `task.create` and `task.complete` are registered actions, moderate risk, level 2, so each waits for approval; `GET /tasks` lists the owner's open or done tasks. Migration `phase32_tasks` applied. Editing a task and creating through chat are not built yet; chat needs the agent loop.)
- [x] 3.3 Policy engine in plain code: low-risk actions run automatically, consequential ones create a pending approval. (`backend/actions.py`, `policy.py`, `approvals.py`. Own design; no source copied from any reference project.)
- [x] 3.4 Approve or reject endpoints. Execute only the exact approved action. (`GET /approvals`, `POST /approvals/{id}/approve`, `POST /approvals/{id}/reject`. The stored input is hashed when proposed and re-checked, and the policy is re-checked, before it runs. Single use: one conditional update decides the winner. An action stuck in `executing` after a crash is never retried automatically.)
- [ ] 3.5 Tests: an action cannot bypass approval, and a prompt-injection attempt cannot call a forbidden tool. (Engine-level tests done: unknown, forbidden and malformed actions are denied; extra fields such as `approved: true` are refused; altered, expired, replayed and foreign approvals do not run. The end-to-end injection test comes with the agent loop.)
Done when: Ibrahim proposes a task, waits for approval, then creates it, and the audit log shows each step.

**Added 20 Dec 2026 (design for the policy engine, built inside this phase)**
- [ ] 3.6 Action risk table: each action type gets a risk class and a maximum autonomy level (Section 4A). (Mechanism done: every registered action has `risk`, `category` and `max_level`; money, payment, patient data, stock and delete can never be low risk or above level 2, enforced at registration. The table itself grows as actions are added.)
- [ ] 3.7 Morning briefing: schedule, tasks, reminders, prayer times, weather in one message (fake data first).
- [ ] 3.8 (Built: unreadable settings, hard floors, input guard, risk level. Not built yet: explicit argument rules, per-tool overrides, taint, dangerous-call check.) Fixed evaluation order in the policy engine, first hit wins: (1) hard deny list, (2) explicit rules (tool + argument patterns), (3) per-tool overrides, (4) risk level x mode. Then two escalation-only checks that can only turn a decision into "ask", never into "allow": (5) taint, (6) dangerous-looking call.
- [ ] 3.9 Taint tracking per conversation: once private data (email, pharmacy, health) has been read in a conversation, any tool that can send data out (email, HTTP, message) to a destination not on an allowlist must ask, whatever the mode. This is the concrete defence for rule 12 (prompt injection).
- [ ] 3.10 Approvals are capabilities, not a conversational "yes": bound to a tool and a target (`send_email:boss@company.com`, not just `send_email`) with a lifetime. Scopes: once, this conversation, this session, 24 hours, always. Default once. "Always" is never offered for money or patient-data actions.
- [x] 3.11 No answer means deny. An approval that times out is a refusal. (24 hours by default, `IBRAHIM_APPROVAL_TTL_HOURS`; stale items are marked `expired` when listed or approved, and audited.)
- [ ] 3.12 Passwords, codes and CAPTCHAs are typed by Salman, never by Ibrahim. A login hand-off resumes on "Done".
- [ ] 3.13 The model proposes, the code decides: any model-written change (memory tidy-up, merged notes) passes code-side checks first (see Phase 6).
- [x] 3.14 Hard floors run before any bypass. The deny list and "never do this" rules are checked first and cannot be switched off by a mode, a flag or "auto".
- [x] 3.15 Fail closed. (Done: settings never loaded or malformed deny everything; input over 20,000 characters or nested deeper than 8 levels is refused.) If the policy or deny rules cannot be read or parsed, block every action until fixed. If an input is too large or too nested to check fully, refuse it rather than guess.
- [x] 3.16 (Done: `policy.configure()` runs once at startup; a deny-list change needs a restart; no bypass switch exists.) Bypass switches are frozen at startup, read once, never from a per-request flag or an environment value a tool could change. For Ibrahim there is no such switch at all for money, email send or patient data.
- [ ] 3.17 Explain silent approvals. When an action runs without a prompt because of an earlier grant, the result says which grant covered it, so it never looks like a bypass.
- [ ] 3.18 Optional second reviewer ("guardian") for medium-risk actions: a separate small model call that answers only APPROVE, DENY or ESCALATE. The action text is treated as untrusted (comments stripped, wrapped in delimiters, instructions inside it ignored). Uncertain or suspicious means escalate to Salman. It can only make a decision stricter, never approve a Level 2 action by itself.
- [ ] 3.19 Denial circuit breaker: after N consecutive denials of the same kind of action in a session, stop retrying and ask Salman, so Ibrahim cannot loop through rephrased versions.

### Phase 4: Android app (first installable version)
Goal: a native app Salman can use daily.
- [ ] 4.1 Android project (Kotlin + Jetpack Compose) in `android/`.
- [ ] 4.2 GitHub Actions workflow that builds an APK in the cloud.
- [ ] 4.3 Login screen, PIN lock and 5-minute inactivity lock.
- [ ] 4.4 Chat screen and task list.
- [ ] 4.5 Deploy the backend to a hosting service (decide on cost first).
- [ ] 4.6 Install the APK on the Galaxy A71 and test.
Done when: chat and tasks work from the phone against the deployed backend.

**Added 20 Dec 2026**
- [ ] 4.7 "Call [contact]": the app opens the dialer for a named contact. Runs on the phone, needs the contacts permission, Salman presses call.
- [ ] 4.8 Share target: share text, a PDF or a photo to Ibrahim from any app.

### Phase 5: Reminders and offline
- [ ] Local reminders (AlarmManager), sync (WorkManager), local database (Room).
- [ ] Reminders survive a phone restart and work with no internet.
- [ ] Prayer-time reminders (location and calculation method to be chosen).
Done when: reminders fire on time offline and after reboot.

**Added 20 Dec 2026**
- [ ] Location-based reminders ("when I reach the pharmacy"). Verify battery and permission impact first.
- [ ] 5.1 Triggers, one at a time: a mail arrived from a given sender, a calendar entry is coming up, a webhook (for example a DuaPharmaPlus alert), a device came online. Each runs a fixed routine and reports to the morning feed.
- [ ] 5.2 Scheduled work interrupted by a restart is finished after the restart.
- [ ] 5.3 Between schedules, a cheap "is anything worth a word?" check; the model runs only when something is due (the hourly heartbeat idea).
- [ ] 5.4 Setting up a routine, trigger or goal always asks Salman first.

### Phase 6: Memory and knowledge
- [ ] Proposed-memory queue: Ibrahim suggests, Salman approves.
- [ ] Profile, episodic and knowledge memory layers with source, date and sensitivity.
- [ ] Search over notes and documents (PostgreSQL full-text first).
- [ ] Data export and deletion with explicit approval.

**Added 20 Dec 2026**
- [ ] 6.1 Memory as plain files Salman can read and edit: `SOUL.md` (who Ibrahim is, values), `USER.md` (what it knows about Salman), `MEMORY.md` (durable facts), `HEARTBEAT.md` (when it wakes and what it checks). The database stays the index.
- [ ] 6.2 Opening-turn recall: at the start of a conversation, a relevant fact from earlier chats is brought up unprompted.
- [ ] 6.3 Forgetting you can see and undo: every change to memory (add, merge, rewrite, drop, forget) is logged with the text it replaced.
- [ ] 6.4 Tidy-up safety rules: the model proposes, code decides. A merged line may only use words already present, lines Salman wrote are never dropped, at most about a fifth of the store changes in one pass, and the pass refuses what it cannot judge.
- [ ] 6.5 Provenance on every fact: which model wrote it, when, how sure, and from which source.
- [ ] 6.6 Non-Latin check: memory matching must work in Urdu and Arabic script (nanoMuse had a bug where non-Latin text compared as empty, so its tidy-up approved anything).
- [ ] 6.7 Memory write approval ON by default: a proposed memory or skill write is staged as a pending item with a diff and approved out of band.
- [ ] 6.8 Test that no tool can write memory except the gated one (Hermes admits its generic file tools bypass its memory gate).
- [ ] 6.9 Origin and forgetting records: each memory entry stores which conversation it came from. Forgetting a conversation writes a tombstone (conversation id, reason, time) so a later re-index cannot bring the facts back.
- [ ] 6.10 "What did I decide about X last month?" search over decisions and notes.
- [ ] 6.11 Style profile: how Salman writes (English and Urdu) for drafts, built only from samples he approves.
- [ ] 6.12 Same memory on every device (later).

### Phase 7: Google integrations (progressive permissions)
- [ ] Calendar first, then Contacts and Sheets, then Drive (file-level access).
- [ ] Gmail read-only only after checking OAuth verification rules.
- [ ] Google Keep is not supported for personal accounts. Use Ibrahim's own notes.

**Added 20 Dec 2026**
- [ ] 7.1 Gmail: read, search and summarize (read-only first, after the OAuth rules check).
- [ ] 7.2 Gmail send is Level 2 only: Ibrahim drafts, Salman approves the exact text and recipient, then it sends. First use case: sick leave email.
- [ ] 7.3 Verify: whether Google's rules for a personal single-user app allow the Gmail send scope without full verification.
- [ ] 7.4 Email that can trigger actions must be authenticated, not just from the right address. Check an allowed-senders list, then authentication evidence (DMARC/SPF/DKIM pass, preferably from Gmail's own Authentication-Results header), require exactly one From header that matches the sender, and treat results older than about 48 hours as stale. If authentication is missing or a temporary error, do not act.
- [ ] 7.5 Optional second factor: a secret token inside the recipient address (for example `you+TOKEN@gmail.com`), compared in constant time.
- [ ] 7.6 Mail is read by a restricted reader session whose tools are limited to read, summarize and draft. It cannot send, pay or change records. Anything it proposes goes to Salman for approval as normal.
- [ ] 7.7 Normalise sender domains and addresses before comparing (quoted local parts, odd characters), so look-alike tricks do not match an allowlist entry.

### Phase 8: Life domains
- [ ] Islamic life (Salah, Quran target, Adhkar, Ramadan, Zakat calculation).
- [ ] Health tracking (decision support only, never diagnosis).
- [ ] Personal finance (manual entry only, no bank access).
- [ ] Family dates and commitments.

**Added 20 Dec 2026**
- [ ] Expense logging by chat or voice note, with a monthly summary (manual entry, no bank access).
- [ ] Photo reading: receipts, medicine boxes, handwritten notes (fake or non-sensitive samples first).
- [ ] English/Urdu translation and document summaries (bills, contracts), non-confidential samples first.
- [ ] Learning: Quran and Arabic revision quizzes, study plans.

### Phase 9: Professional and multimodal
- [ ] Work task and follow-up tracking, kept isolated from personal and future-business data.
- [ ] Voice notes, images and PDFs. Confidential documents only with an approved data-handling arrangement.

**Added 20 Dec 2026 (quality)**
- [ ] 9.1 Evaluation set: record each failed run, write down the step that went wrong, and turn ten of them into a fixed set of tasks to rerun every release (fake pharmacy questions first). A number per release, not an impression.
- [ ] 9.2 No silent model fallback: if the chosen model fails, Ibrahim says so and asks before using another provider.
- [ ] 9.3 Export: everything Ibrahim knows about Salman as readable files, movable to another runtime.
- [ ] 9.4 Shareable skills as a folder with declared risk (later, only if needed).

### Phase 10: WhatsApp and hardening
- [ ] Check WhatsApp eligibility and Meta's AI-provider rules before building anything.
- [ ] Backup and restore test, cost review, security review, release notes.

**Added 20 Dec 2026**
- [ ] Verify: Meta's rules. There is no official way to read personal chats.
- [ ] Option A (preferred): summarize WhatsApp notifications captured on the phone (Android notification access, with permission). Covers only messages that arrive as notifications.
- [ ] Option B: Salman exports a chat and shares it to Ibrahim for a summary.
- [ ] Never send WhatsApp messages automatically.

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

*Added 20 Dec 2026 (read-only, after the checks above pass):*
- [ ] 11.3b Proactive daily digest: expiring in 60 days, low stock, unusual sales drop, supplier price rise. Aggregates only.
- [ ] 11.3c Natural-language questions over the read-only allowlist ("spend on antibiotics last quarter", "best margin items"), with answers checked against the app's own reports.
- [ ] 11.3d Accountant summary: a one-page monthly report from aggregated sales and expenses.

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

*Added 20 Dec 2026:*
- [ ] 11.5b Proposals at Level 2 only: purchase-order draft, supplier return or discount message for near-expiry stock, price-change suggestion with the margin impact shown.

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

### Phase 12: Voice (NEW, planned only)
Goal: talk to Ibrahim naturally, in English or Urdu.
- [ ] 12.1 Voice notes to tasks and reminders (speech to text, then the normal approval flow).
- [ ] 12.2 Spoken replies on demand (text to speech), off by default.
- [ ] 12.3 Realtime voice conversation. Verify cost and Urdu quality first; ask before adding any paid service.
- [ ] 12.4 Voice never skips approval: a spoken "yes" is not enough for Level 2 actions, use a tap or PIN.
Done when: a voice note creates a proposed task, waits for approval, and the audit log shows each step.

### Phase 13: Home, family and location, with consent (NEW, planned only)
Goal: awareness of home and family, only with consent.
- [ ] 13.1 Verify: Google Maps shared location has no official API, so it cannot be read.
- [ ] 13.2 Family location alternative: an open-source tracker (OwnTracks or Traccar) on a family member's phone, reporting to Salman's own server, installed with that person's knowledge and consent. Ibrahim reads from there ("where is he now?", arrival alerts).
- [ ] 13.3 Smart home through Home Assistant or similar (read status first, then Level 2 controls). Depends on the devices Salman owns. Verify before relying on it.
- [ ] 13.4 Family dates and commitments feed the morning briefing.
Done when: a consented device's last known location can be asked for, and the access can be revoked in one step.

### Phase 14: Delegation, "another me" (NEW, planned only)
Goal: move proven actions up the autonomy levels safely (Section 4A).
- [ ] 14.1 Reporting: a weekly list of what Ibrahim did, what it proposed, and the approval and rejection rates per action type.
- [ ] 14.2 Promote one action type from Level 2 to 3 only after Salman approves it and N consecutive approved runs. First candidates: the daily digest and filing notes.
- [ ] 14.3 Written limits for Level 4 (amount, recipients, time window), enforced in code.
- [ ] 14.4 Tests: prompt injection from email or WhatsApp text cannot raise a level or call a forbidden tool; a kill switch disables all Level 3 and 4 actions at once.
- [ ] 14.5 Auto-demotion: repeated errors or rejected proposals drop an action type back to Level 2.
Done when: at least one low-risk action runs at Level 3, is fully logged, and can be reversed or switched off immediately.

---

## 4B. Out of scope (added 20 Dec 2026, so it is not reopened)

- Reading personal WhatsApp history through unofficial tools.
- Reading Google Maps shared location.
- Placing phone calls automatically from the server.
- Any automatic payment, stock change or patient-data access without Level 2 approval.
- Reading pharmacy databases directly (already covered in Phase 11 rules).
- Screen "hands" that operate apps through screenshots (high risk and brittle). Revisit after Phase 14.
- Chat-app channels for China (Feishu, DingTalk, WeCom), avatar and face generation.
- Shell or general file access for the AI, and auto-created skills that write themselves. If ever added, they go through the same approval and write gates.

## 4C. Reference projects (added 20 Dec 2026)

Rule of thumb: prefer MIT or Apache projects for any reuse, treat GPL projects as reading material, and never run an agent platform with shell access to pharmacy data.

| Project | Licence | What to learn | Caution |
|---|---|---|---|
| nanoMuse (nano-muse/nanoMuse) | GPL-3.0-or-later | Read in source: policy order, taint tracking, scoped approval grants, vault placeholders, readable memory files, memory tidy-up rules, triggers, audit trail | GPL: ideas only, no code copied. Its Android app is built on OpenMinis (GPL). Nanodot is a derivative, also GPL. |
| Hermes Agent (Nous Research) | MIT | Read in source: hard floors before any bypass, fail-closed policy, frozen bypass flag, guardian reviewer, denial breaker, memory write staging | Memory write approval is off by default and its own notes say generic file tools bypass the gate. Do not copy those defaults. |
| OpenClaw | MIT | Read in source: IMAP sender gate with DMARC/SPF authentication and token addresses, memory origins and forget tombstones | Most popular, but one source lists a March 2026 CVE history and says real hardening work is needed. Copy the design, not the deployment. |
| ReMe | not checked | Memory as readable Markdown folders, tag indexes, hybrid search | Check licence and maturity before reuse. |
| Letta | Apache-2.0 | Memory-focused agents, a reference for memory layers | Small project per one listing; not verified. |
| Home Assistant | not checked | The usual answer for smart home (Phase 13.3) | Not researched; verify before relying on it. |
| Jarvis (roiguri) | MIT | Hub/agent split, long-poll gateway, quiet-by-default scheduler | Personal project; rough edges likely. MIT makes reuse safest. |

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
| 20 Dec 2026 | Roadmap review (no code changed, no code copied from GPL projects). Reviewed Jarvis (roiguri) and nanoMuse (read its Sentinel, grants, vault, memory and audit source), and Hermes Agent and OpenClaw (read approval, memory and email sender code). Added rules 11-14, autonomy levels (4A), out-of-scope list (4B), reference projects (4C), new items in Phases 2-11 (vault, audit actor, doctor, policy order, taint, scoped grants, fail-closed, memory provenance and write approval, Gmail read and send-with-approval, authenticated email triggers, evaluation set, WhatsApp notification summaries, pharmacy digests and proposals) and new Phases 12-14 (voice, family/home with consent, delegation). | Pull request `feature/ibrahim-v2` to `main`, then Phase 3 (risk table 3.6, policy order 3.8, taint 3.9, scoped grants 3.10) |
| 20 Dec 2026 | Phase 3 engine, test first. Own design in `backend/actions.py` (registry with risk, category, autonomy ceiling), `policy.py` (allow, ask or deny; settings frozen at startup; fail closed; size and depth limits) and `approvals.py` (pending approvals, exact-payload hash, expiry, single-use execution, approve and reject API, audit with ids only). Migration `phase3_approvals` applied to Ibrahim-AI (RLS on, no policies; constraints checked in a rolled-back SQL test). After your ROADMAP update (PR #3) I aligned the engine with 3.11 and 3.14 to 3.16 and moved to a new branch cut from the updated `main`. 91 tests; 18 deliberate rule breaks all caught. Not built: explicit rules, per-tool overrides, taint (3.9), scoped grants (3.10), guardian (3.18), denial breaker (3.19). | 3.2 tasks and `task.create`, then reminders, then the agent loop |
| 20 Dec 2026 | Phase 3.2 tasks, test first. `backend/tasks.py` with `task.create` and `task.complete` (both need approval; strict input, own tasks only, one conditional update to complete) and `GET /tasks`; there is no direct create endpoint. Migration `phase32_tasks` applied to Ibrahim-AI (RLS on, no policies; advisor unchanged apart from the new table's INFO). 114 tests; 7 deliberate rule breaks caught (one gap, a missing time zone check, found and fixed). Not verified live against the real database. | 3.1 reminders, then the agent loop |
