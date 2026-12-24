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
- Saved reminders do not notify the phone until Phase 6.

## Next

Phase 6: reminders that reach you.
