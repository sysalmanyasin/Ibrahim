# Phase 4 build plan (one pull request)

Each step: failing test first, then code, then all tests on 3.11 and 3.13.

0. Login limit per real visitor. DONE.
1. App shell and strict security headers. Waking and offline states.
2. Sign-in. The password goes from the browser to Supabase, never to Ibrahim.
   Ibrahim's long-lived token sits in an HttpOnly, Secure, SameSite=Strict cookie
   that page scripts cannot read. The short-lived token stays in memory only.
   Only one tab may refresh at a time, or reuse detection would revoke the phone.
   Before this: confirm row level security is on for every table.
3. Chat.
4. History: word search, auto title and category (Work, Family, Personal,
   Learning, Other), owner can correct. Needs one additive column; ask the owner
   before applying it to the live project, and apply it before merging.
5. Approvals, then read-only tasks and reminders.
6. Account, devices with revoke, usage, theme, privacy, About.
7. Manifest, icons, service worker (app files only, never API replies or tokens),
   self-hosted font.
8. Independent review, roadmap "Before next" update, pull request.

Look: mockup approved by the owner (chat, history, approvals; light and dark).
Not in Phase 4: voice (Phase 12), image and video creation, file or photo upload.
