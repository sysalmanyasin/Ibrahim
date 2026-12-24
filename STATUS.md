# Ibrahim: phase status

Where this file and `ROADMAP-V2.md` disagree about what is done, this file is newer. All safety rules in `ROADMAP-V2.md` still apply.

## Phase 4: Phone web app. DONE 24 Dec 2026 (owner's decision)

- Tested by the owner on the Galaxy A71.
- Marked done before the 3 days of home screen use had passed.
- Owner's notes: it works; no way to delete chats; no web search (Phase 10); replies feel boring (not yet looked into).

## Phase 5: Agent loop v1. DONE 24 Dec 2026 (owner's decision)

- Merged in PR #27 and live. Tested by the owner on the phone with real Gemini.
- Audit log at marking: 3 reminders proposed from chat, approved and executed; 1 cancellation approved from the app; 2 proposals rejected. The roadmap asked for 5 approved; the owner accepted fewer.
- No task has yet been approved from chat on the live app.
- Proposal replies are written by code and are English only. Other model text cannot be checked by code, so the card or the Approvals screen is the only proof that something will be saved.

## Open items

- Approval cards are not redrawn when a chat is opened again. They stay under Approvals.
- Deleting chats (not in the roadmap yet; must ask for confirmation).
- Tasks with a due time do not notify (owner to decide whether they should). On the form, “Add task” is highlighted, so a reminder is easy to save as a task by mistake.
- The first test notification was silent. Sound confirmed by the owner on 24 Dec at 21:35.

## Phase 6: Reminders that reach you. IN PROGRESS

- 6.1 (PR #31): notifications on; test notification received on the phone (it was silent).
- 6.2 (PR #32): due reminders sent by push, live. Scheduler is Supabase `pg_cron` every 5 minutes, not GitHub Actions (owner's decision, 24 Dec).
- 1 of 5 test reminders arrived on time (13:35, 24 Dec).
- Still needed to finish: five real reminders within 10 minutes, one of them in battery saver.

## Stay signed in (PR #34 merged; phone test still needed)

- 24 Dec, 18:36: the phone was signed out (`refresh_token_reuse`). The new sign-in had notifications off, so three reminders were not sent. Those three do not count towards Phase 6.
- Likely cause (not proven): the reply carrying the new sign-in cookie never reached the phone.
- Fix: the web app may send the previous token again until the newer one has been used. A token two steps old still revokes the phone. No database change.
- Trade-off: a copied previous token would also be accepted until the newer one is used. `/auth/refresh` (not used by the web app) stays strict.
- Not fixed yet: after any new sign-in, notifications must be turned on again by hand.

## DuaPharmaPlus link: owner's decision, 24 Dec 2026

This replaces the Phase 14 and safety-rule limits in `ROADMAP-V2.md` where they differ. Nothing is built yet.

- Ibrahim gets full **read-only** access to DuaPharmaPlus business data, directly from its database. The database itself must refuse every change.
- The AI model may see that data, including money and customer credit details. This covers the privacy decision the roadmap asked for. The owner says there is no patient data.
- Never readable: passwords, PINs, sign-in records and keys.
- Secret folder notes: shown on screen only, behind a PIN, never sent to the AI model.
- Before any change to the DuaPharmaPlus database: show the owner exactly what will be opened and ask.
- Starts after the sign-out fix is checked and the Phase 6 reminder tests are done.

## Next

1. Four more reminders, at least one with battery saver on; note the delay.
2. Then the Version 1 checkpoint: use Ibrahim daily for 2 to 4 weeks and note what annoys or breaks.
3. Then Phase 7: safety net.
