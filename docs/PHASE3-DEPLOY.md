# Phase 3: put the backend online (Render, free)

Everything here can be done from an Android phone in Chrome, plus your GitHub Codespace for the checks.
**Status: DONE 22 Dec 2026. Live at https://ibrahim-backend.onrender.com.**

The service is the free plan and costs nothing to run. **Correction:** Render did ask for a card for verification (the owner reports a refundable payment of about $1). An earlier version of this guide said no card was needed; that was wrong for this account. If any screen ever shows a price other than $0, stop and tell Claude.

## What was checked first (22 Dec 2026)

Render's own pages were read on 22 Dec 2026: [Free instances](https://render.com/docs/free), [environment variables](https://render.com/docs/environment-variables) and Render's [free-tier article](https://render.com/articles/platforms-with-a-real-free-tier-for-developers-in-2026), which says "No credit card is required." **That sentence turned out to be wrong for this account** (see the correction at the top). The other facts below were read from Render's pages on that date; they have not been contradicted so far:

| Question | What Render's pages say |
|---|---|
| Card needed? | The article says "No credit card is required." **Wrong for this account:** Render asked for a card for verification (refundable payment of about $1, as reported by the owner). The docs page adds that without a payment method on file Render **suspends** your free services for the rest of the month instead of billing you, if the included amounts run out. |
| Sleep | After **15 minutes** with no inbound request. |
| Waking up | "About one minute" after the next request. |
| Hours | **750 free instance hours per workspace per calendar month**, shared by all free services in the workspace. When used up, Render suspends all free web services until the next month. One service awake all month uses about 744 hours, so one fits and a second would not. |
| Bandwidth | A monthly included amount of outbound bandwidth. The free page gives **no number**; chat text is tiny. |
| Disk | Temporary: lost on redeploy, restart or sleep. No persistent disk on the free plan. |
| Restarts | "Render might restart a Free web service at any time." |
| Defaults to know | For Python services Render sets `FORWARDED_ALLOW_IPS=*` by default (see the trust decision) and `WEB_CONCURRENCY` (1 on a small plan). The start command overrides both explicitly. |

## What was built

| File | What it does |
|---|---|
| `render.yaml` | The host's blueprint: one free Python web service in Singapore (nearest to your Tokyo database), health check `/health`, installs only the pinned packages, one worker, private-network-only proxy trust (below). |
| `backend/ratelimit.py` | The login limit now counts an IPv6 visitor's whole /64 network, and treats `::ffff:1.2.3.4` as the plain IPv4 address. |
| `.python-version` (twice: repo root and `backend/`) | Python 3.13, a version the automatic checks run on. |
| `backend/scripts/live_check.py` | Now takes the hosted address, waits patiently for a sleeping host, and has two no-password modes (`--health-only`, `--limit-check`). It refuses plain `http://` for anything except your own Codespace so a password can never travel unprotected. |
| `backend/tests/test_deploy_config.py`, `test_live_check_helpers.py` | 57 new tests. They read `render.yaml`, run its real start command through uvicorn's own option parser, and prove the login limit behaviour described next. |

## The trust decision, in plain words

The login limit counts attempts **per visitor address**. Online, every visit arrives through Render's front door, so without help Ibrahim would see the front door's address for everyone: all visitors would share one budget, and a stranger could lock you out of your own login by failing 10 times.

To see the real visitor, the front door writes the visitor's address at the **end** of a header (`X-Forwarded-For`). But a visitor can write fake addresses at the **start** of that header before it even arrives, because Render adds to the list instead of replacing it. The shortcut setting `*` ("believe everyone") would make Ibrahim read the first address, so an attacker could change the fake address on every try and never reach the limit. Render sets `*` by default for Python services, which is why the start command overrides it explicitly.

What Ibrahim does instead:

1. It only reads the header when the caller is a machine on Render's **private network** (10.x, 172.16-31.x, 192.168.x and the machine itself). A visitor can never connect from a private address.
2. It reads the list **from the right** and stops at the first address that is **not** private. That is the visitor. Anything written to its left is never read.
3. A caller that is not on the private network has its header ignored completely.

**Why no public ranges, not even Cloudflare's:** anyone can send traffic from a Cloudflare address (a free Cloudflare Worker does). Trusted addresses are skipped, so such a visitor's own forged entry would be believed. An independent review found this in the first version of this work; it was fixed and a test now reproduces the attack.

**IPv6:** a home or phone connection owns a whole /64 network (billions of addresses). Ibrahim counts the network, not the address, so changing the last half of the address does not give a new budget.

**One worker:** the counters live in memory, so the start command says `--workers 1` explicitly (Render could otherwise raise the number).

**Result after deploying (22 Dec 2026):** Render's front door ends the list with a Cloudflare address, so Ibrahim sees **Cloudflare edge addresses (for example 172.69.86.146 and 172.69.86.150), not the visitor's own address.** Render's free plan has no request log, so this was read from Ibrahim's own log through the connected Render account. Consequences, in plain words:
- A forged header still does nothing. The design failed safe, as the tests promised.
- The login limit counts per Cloudflare edge address, not per visitor. In your own check, one run of 15 wrong logins was split 10 and 5 over two edge addresses and was never blocked; the next run stayed on one address and was blocked at the 11th. So someone whose attempts land on several edge addresses gets more than 10 tries a minute, and different visitors can share a budget.
- It is weaker than designed but not wide open: the login still needs the real password. The fix is the first job of Phase 4 (step 0 in the roadmap). Trusting Cloudflare's public addresses is **not** the fix, because that lets a visitor forge their own address.

The `--limit-check` below proves only that a forged header is not believed; it cannot prove that the real visitor is seen.

## The settings (environment variables)

You type three values in Render. Render makes the fourth. Nothing is stored in the repo.

| Name | Secret? | Who provides it | Value |
|---|---|---|---|
| `SUPABASE_URL` | No (but typed by you) | You type it | `https://khofqvrfwllrhimydlqt.supabase.co` |
| `SUPABASE_SECRET_KEY` | **Yes** | You copy it from Supabase | Supabase dashboard, project Ibrahim-AI, Project Settings, API Keys, the **secret** key (`sb_secret_...`). **Never the publishable one, never the other project "DuaPharmaPlus".** |
| `GEMINI_API_KEY` | **Yes** | You copy it from Google AI Studio | aistudio.google.com/apikey, the key of project Ibrahim-AI |
| `IBRAHIM_TOKEN_SECRET` | **Yes** | **Render generates it** | Nothing to do. Render makes a long random value when the service is first created. It never appears in any chat or file. |
| `IBRAHIM_ALLOWED_ORIGINS` | No | Not set | Stays empty. No browser app yet; Phase 4 sets it. |
| Everything else in the README table | No | Not set | The built-in defaults are right for now. |

How to copy a secret on Android without it touching any chat: touch and hold the key in the other tab, tap **Copy**, switch to the Render tab, touch and hold the empty field, tap **Paste**. Do not paste it anywhere else.

## Tap-by-tap

I cannot see your screen, so a button may be named a little differently. If a screen does not match, tell Claude what it says.

### A. Merge the pull request
1. github.com in Chrome, open the pull request "Phase 3: put the backend online (Render free)".
2. Scroll to the checks. Wait until **tests (3.11)** and **tests (3.13)** both show a green tick.
3. Tap **Merge pull request**, then **Confirm merge**.

### B. Get your two secret values ready
4. Open a second Chrome tab: supabase.com/dashboard, open project **Ibrahim-AI**, **Project Settings**, **API Keys**. Find the **secret** key. Keep the tab open.
5. Open a third tab: aistudio.google.com/apikey. Keep it open.

### C. Create the service in Render
6. Chrome, dashboard.render.com. Make sure the workspace shown top-left is **Ibrahim-AI**.
7. Tap **New** (top right), then **Blueprint**.
8. Choose the repository **sysalmanyasin/Ibrahim**. If it is not listed, tap the link to configure GitHub access and allow that one repository.
9. Branch: **main**. Blueprint name: anything (for example `Ibrahim`). Render reads `render.yaml` and shows one service, **ibrahim-backend**, plan **Free**.
10. Render asks for three values. `SUPABASE_URL`: type the address from the table above. `SUPABASE_SECRET_KEY` and `GEMINI_API_KEY`: copy and paste as described above. Do not fill `IBRAHIM_TOKEN_SECRET` (Render does it).
11. Tap **Deploy Blueprint** (or **Apply**). If Render asks for a card or shows any price other than $0, stop.
12. Wait 3 to 6 minutes. Open the service **ibrahim-backend**. When the top shows **Live** (green), it is up. If it says **Failed**, open the **Logs** tab and tell Claude the last 10 lines. Read them first: if any line contains something that looks like a key, leave that line out.
    If you pasted a wrong key: service **ibrahim-backend**, **Environment**, edit the value, **Save**, then let Render redeploy. Render only asks for the three values once, at the beginning.

### D. Look at it from your phone
13. At the top of the service page is its address, like `https://ibrahim-backend.onrender.com` (Render adds letters if the name is taken). Touch and hold it and tap **Copy**.
14. In a new Chrome tab, paste it and add `/health` at the end. You should see exactly: `{"status":"ok"}`. (If you see a loading page, wait one minute and refresh.)
15. Also try `.../chat` in the browser: you should see `{"detail":"Method Not Allowed"}`. That is correct: chat only accepts a logged-in request, never a plain page visit.

### E. Run the checks from your Codespace
Open github.com/codespaces on your phone and open your Ibrahim codespace. In its terminal:
```
git checkout main && git pull
cd backend
python scripts/live_check.py https://YOUR-ADDRESS.onrender.com --health-only
python scripts/live_check.py https://YOUR-ADDRESS.onrender.com --limit-check
```
Expected: `PASS  /health answered ok` and `PASS  a made-up address in the header did not dodge the login limit (blocked at attempt 11)`.

**Wait one minute** (the limit check blocks your connection for up to a minute), then the full check, which asks for your owner e-mail and password (typed hidden, never shown):
```
python scripts/live_check.py https://YOUR-ADDRESS.onrender.com
```
Expected: every line `PASS`, ending in `All checks passed`. It uses 2 of your 500 monthly requests.

### F. The 20-minute idle wake-up test
16. After the full check, do not touch the address for **20 minutes** (Render sleeps it after 15).
17. In the Codespace terminal:
```
python scripts/live_check.py https://YOUR-ADDRESS.onrender.com --health-only
```
Expected: a line "The server is waking up", then `PASS`, with about 40 to 90 seconds, then "That was a wake-up from sleep". Then run it a second time: it should answer in about a second.

### G. Tell Claude
18. Tell Claude in the chat: **"deployed, address is https://YOUR-ADDRESS.onrender.com"** (the address is not a secret). Claude then reads Render's logs (through the connected Render account) and compares the address Render recorded with the address Ibrahim logged, to confirm the login limit sees the real visitor. The comparison was done on 22 Dec 2026 and its result is recorded above.

### H. The 3-day stability test (before Phase 4)
Every day for 3 days: open `.../health` on your phone (expect `ok`), and **once a day also run the full live check or send one chat**, because the free Supabase database is paused after 7 days of low activity (see limits). Render can e-mail you if a deploy fails (Render, Account Settings, Notifications). Do not create a second free service in this workspace (it would share the 750 hours).

## Honest limits

- **Slow first request.** After 15 idle minutes the host sleeps; the next request takes about a minute. The Phase 4 phone app must show a clear "waking up" screen. Do not set up a pinger to keep it awake: it works against Render's intent, uses up hours, and is not needed.
- **The disk is temporary.** Anything written to it vanishes on restart. That is fine: all data (conversations, approvals, tasks, reminders, devices, usage, the audit log) is in Supabase. The `backend/logs` file is lost on every restart; use Render's **Logs** tab (message text is never logged).
- **Restarts at any time.** The login-attempt counters are kept in memory, so a restart forgets them. Harmless: it only gives an attacker a fresh minute.
- **If Render is down, suspended or out of hours:** the phone cannot reach Ibrahim; nothing is lost. Pending approvals simply expire after their normal time; an approval stuck "executing" is marked failed after 10 minutes. Check status.render.com. If hours or bandwidth ran out, services return next calendar month. Claude would then propose another free host that needs no card (none has been verified yet); the backend is plain Python, so moving it is possible.
- **Supabase free pauses after 7 low-activity days** ([Supabase docs](https://supabase.com/docs/guides/platform/free-project-pausing)). `/health` does not touch the database, so health checks do **not** keep it awake; real use does ("a few requests a day" is enough). If it pauses: Supabase dashboard, project Ibrahim-AI, **Resume project**. Phase 7 adds a database check to the "doctor" page.
- **Gemini money.** Your Gemini key runs on about $25 of prepaid credit that expires on 1 Jan 2028, with auto-reload off. When the credit reaches $0, **the key simply stops**: chats then fail with "AI provider error" (502) and nothing else breaks. Hosting is $0 and does not draw on that credit. The monthly limit of 500 requests is a request counter, not a money cap, and the cost of one chat has not been measured yet; ask Claude after a week of use to read the token totals from `usage_monthly`. Phase 7 adds a cost cap and a low-credit warning. Until then, look at the credit balance in AI Studio now and then.
- **One person, one service.** The 750 hours are per workspace. Keep this the only free web service there.
- **Logs contain visitor addresses** (Render's Logs tab, visible only to you), never message text.

## Undo

Render, service **ibrahim-backend**, **Settings**, **Suspend Service** takes it offline at once and keeps everything. The change can also be reverted from GitHub with the **Revert** button on the merged pull request.
