# Giveaway feature — what's in this build

New files on top of the original BoostlyAdsBot_v16_1_MandatoryJoin_Fix zip:

- `giveaways_db.py` — giveaway/entry/winner/payment-request tables (same
  SQLite file as db.py, separate tables).
- `webapp.py` — aiohttp server: serves `public/index.html` (the Mini App)
  and a JSON API under `/api/`, authenticated via Telegram WebApp initData
  (HMAC-verified server-side, per Telegram's docs).
- `public/index.html` — the Mini App build (the HTML file from our chat).
- `stars_watch.py` / `gram_watch.py` — background pollers that match
  incoming Stars gifts / GRAM transfers to the bank account against
  giveaways waiting on a "bot pays the prize" payment, then auto-activate
  the giveaway.
- `bot.py` — three small edits: fixed a missing `import re` (the mandatory-
  join channel check used `re.fullmatch` without importing `re`, so numeric
  channel IDs always failed membership and NameError'd silently), starts
  the web server on `$PORT` alongside the existing long-polling bot, and
  sends a PV on every successful boot.

**None of this has been run against a live bot token, a live database, or a
live Telegram client — only checked with `python -m py_compile` for syntax
errors.** Test it in a throwaway environment before pointing it at
production data.

## New environment variables (Railway → Variables)

| Variable | Required? | What it's for |
|---|---|---|
| `PORT` | set by Railway automatically | the Mini App / API web server |
| `OWNER_NOTIFY_USERNAME` | optional, defaults to `@zigge` | who gets the "deploy is up" PV |
| `OWNER_NOTIFY_CHAT_ID` | **recommended** | numeric chat id fallback — see note below |
| `BANK_API_ID`, `BANK_API_HASH` | only if using Stars auto-detection | from https://my.telegram.org, for the bank account |
| `BANK_STRING_SESSION` | only if using Stars auto-detection | a Telethon `StringSession`, generated **once, offline**, for the bank account — never commit this |
| `GRAM_WALLET_ADDRESS` | only if using GRAM auto-detection | the bank's TON wallet address |
| `TONCENTER_API_KEY` | optional | raises the toncenter.com rate limit |

### About the `@zigge` PV on deploy

The Bot API can only message a user by `@username` if that user has
*already started a chat with this bot at least once* — there's no way for a
bot to cold-DM an arbitrary username. So:

1. Make sure `@zigge` has sent `/start` to this bot at least once.
2. If the PV still doesn't arrive, set `OWNER_NOTIFY_CHAT_ID` to the numeric
   chat id instead (the bot falls back to `OWNER_ID` in the code,
   `8292338949`, if the username send fails) — ask the bot to log your own
   `message.chat.id` once, or pull it from the `users` table.

### About `BANK_STRING_SESSION`

Generate this **once**, on your own machine, interactively (Telethon will
ask for the phone number + login code + 2FA password right there in your
terminal — never inside the bot):

```python
from telethon.sync import TelegramClient
from telethon.sessions import StringSession
with TelegramClient(StringSession(), API_ID, API_HASH) as client:
    print(client.session.save())
```

Paste the printed string into `BANK_STRING_SESSION`. Treat it like a
password — anyone with it can act as that account.

## Known gaps / things to verify before relying on this

- **Stars matching** is by exact amount only (oldest request first). If two
  giveaways are waiting on the exact same Stars amount at the same time,
  confirm manually which one got paid before trusting the auto-match.
- **GRAM matching** assumes an incoming transfer carries a text comment
  equal to the memo shown in the Mini App. This assumes the sender's wallet
  lets them attach a comment — confirm this works with Telegram's built-in
  "Money" wallet specifically (it may differ from Tonkeeper/TON Space).
- **Premium / boost requirements**: premium comes straight from Telegram's
  verified WebApp init data (`user.is_premium`); boost uses
  `getUserChatBoosts`, which needs the bot to be an admin in that channel.
## What's new in this version

- **`boostly-backup.sqlite3` replaced** with the backup you uploaded
  (`boostly-backup_nes.sqlite3` — 401 users / 144 wallet-ledger rows /
  369 game plays, newer than the one bundled in the original zip). `db.py`
  seeds a fresh `DB_PATH` from this file on first boot, so your real data
  comes up instead of the stale sample data — this only matters the very
  first time the bot runs against an empty volume; if Railway's volume
  already has `/data/adservice.sqlite3` from a previous deploy, that
  existing file is used as-is and this backup is ignored.
- **Banner via bot**, end to end: the Mini App's "Send via the bot" button
  opens `t.me/<bot>?start=bt_<id>` (text) or `bi_<id>` (photo); `bot.py` now
  catches both, asks for the text/photo, saves it to `giveaway_drafts`, and
  the Mini App's "Refresh" button reads it back via
  `GET /api/drafts/{id}`. Creating a giveaway with that `draft_id` now pulls
  the saved banner into it.
- **Full chat-based giveaway flow for `giveaway_<id>` / `drawref_<id>_<uid>`
  deep links** — opening a giveaway's bot link posts the Persian card we
  designed (prize, winners, capacity, premium/boost requirements, required
  channels, participant count, time left, status), with inline buttons for
  Join / My status / Cancel, the mandatory-join screen, the optional math
  captcha, the join-success message with ticket count and referral link,
  the 5-minutes-left reminder, and the win/loss messages — all sent
  straight from `bot.py`, independent of the Mini App.
- **Chat-based admin panel** (`مدیریت گیووی` button, staff-only): filter by
  status, open a giveaway to approve/reject/pause/resume/draw/ban (with a
  reason sent to the owner)/add 0–100 extra chances to a specific
  participant/view & dismiss reports — the same actions the Mini App's
  admin panel exposes via the API, done here as chat buttons instead.

## Latest round of changes

- **Fixed: the catch-all fallback was swallowing every giveaway button.**
  `bot.py` had an existing `@dp.message()` fallback ("لطفاً از دکمه‌های منو
  استفاده کنید یا /start را بزنید") registered *before* our giveaway
  handlers in the file. aiogram checks handlers in registration order and
  stops at the first match, so with no filter at all that fallback
  intercepted "گیووی‌ها" and everything else first. Moved the whole
  giveaway block to just before that fallback — this was the bug behind
  what you saw.
- **"گیووی‌ها" now opens the Mini App directly** (a real `web_app` button,
  not a chat submenu) once `MINIAPP_URL` is set in Railway → Variables, e.g.
  `https://ad-production-0c714bee.up.railway.app`. Without that variable
  it still falls back to the old chat menu, so nothing breaks if you leave
  it unset for a bit.
- **The giveaway admin panel is now locked to exactly two ids**
  (`8292338949` and `858897695`, i.e. `OWNER_ID`/`DEVELOPER_ID`) — both in
  the chat panel and in the Mini App's `/api/admin/...` routes. Other shop
  staff can't open it even if they're staff for the rest of the bot.
- **New owner-only entry** ("⚙️ تحویل جایزه (اکانت بانک)", visible only to
  `858897695`) inside "مدیریت گیووی" to view/edit the GRAM wallet address
  and the Stars-receiving account, and see whether `BANK_STRING_SESSION` is
  configured.
- **`BANK_API_ID`/`BANK_API_HASH` are now hardcoded as defaults** in
  `stars_watch.py` (`18661296` / the hash you sent), per your request — an
  env var still overrides them if set. **`BANK_STRING_SESSION` is
  deliberately NOT hardcoded anywhere** and only ever read from an
  environment variable: unlike the api_id/hash (which just identify the
  app), that string *is* full access to the bank account, so it belongs in
  Railway → Variables only, never in a file that might end up in a repo or
  a shared zip.
- **All seeded demo giveaways removed** from the Mini App
  (`public/index.html`) — it now starts from an empty list, and
  `isAdmin` defaults to `false` client-side (the real gate is server-side
  in `webapp.py`, as above).
- **Rank prizes for the "gift" category now come from the purchased gift
  pool**, not free text: in the rank step, each rank gets a stepper per
  gift type, capped so the total assigned across all ranks never exceeds
  what was bought in the earlier step (e.g. 10 Teddies bought → rank #1 can
  take 2, leaving 8 for the rest).
- **Gift list now has a "config" field** per gift (admin rates editor) —
  meant to hold whatever internal gift id/slug `delivery.py` needs to
  actually send that specific gift later.
- **`delivery.py`**: after a winner is confirmed, this can have the *bank
  account itself* send the gift/Premium and a personal congratulations
  message, with a short promo line from the bot right after. Trigger it
  with `/deliver <winner_id> <dest>` in chat (owner/co-admin only) or
  `POST /api/admin/winners/{id}/deliver`. **This is the single least-tested
  part of the whole project** — the congrats message is a plain
  `send_message` and will work, but the actual gift/Premium-sending calls
  use raw MTProto constructors I could not run against a live account from
  here. Test it once with the cheapest gift on a throwaway account before
  trusting it with a real prize; if it fails for any reason it leaves the
  claim as "requested" (not "paid") instead of guessing, so a human can
  finish the delivery.
- **Premium/boost requirements are now actually in the Mini App's creation
  wizard** (a new "access" step between channels and payment) — previously
  the backend and the giveaway card supported them but there was no way to
  set them when creating a giveaway.
- **Channels are now verified before a giveaway can require them**:
  `POST /api/giveaways` checks that the bot is an admin in every required
  channel (and the boost channel, if set) via `getChatMember` on the bot's
  own id, and rejects the request naming which channels failed, instead of
  silently creating a giveaway whose membership check could never work.
  There's also a standalone `POST /api/channels/check` the Mini App can
  call the moment a channel is added, once it's wired to the real API (see
  the gap below).
- **`boostly-backup.sqlite3` replaced again** with the hourly backup you
  just sent (`boostly-backup-hourly-20261130-0258.sqlite3`) — same caveat
  as before: only matters on a brand-new volume, ignored if Railway's
  volume already has data.

## Decision: no Mini App for now -- everything moved into chat

- **Giveaway creation is now a full chat wizard.** Tapping "ساخت گیووی"
  (inside the "گیووی‌ها" menu) walks through title → prize → winners →
  days → required channels (each checked live against the bot's admin
  status before it's accepted, same as the admin-panel check from before)
  → premium/boost requirements → captcha on/off → who pays → category (if
  the bot pays) → category detail → how winners are picked → optional
  per-rank prizes → optional banner text → a review screen → submit. It
  calls the same `giveaways_db.create_giveaway()` the Mini App would have,
  so everything downstream (payment tracking, the scheduler, the admin
  panel) works identically regardless of which path created the giveaway.
  One simplification versus the Mini App's richer picker: the "gifts"
  category is entered as free text like `Teddy x2, Rose x1` instead of a
  tap-to-pick stepper -- it's parsed and validated against the configured
  gift list (same 50-Star minimum enforced).
- **Set `MINIAPP_URL` to nothing (or remove it) in Railway's variables**
  so the "گیووی‌ها" button falls back to this chat menu instead of trying
  to open a Mini App that isn't being used right now. (The code already
  does this automatically whenever `MINIAPP_URL` is empty -- no code
  change needed, just don't set that variable.)
- **Automatic prize delivery is gone.** `delivery.py` (the Telethon
  gift/Premium-sending code — the least-tested part of the whole project)
  is deleted, and the `/deliver` command that triggered it no longer
  exists. In its place: a winner's announcement now has a "💰 درخواست
  دریافت جایزه" button. Tapping it asks for a destination (username,
  wallet address, whatever the prize needs) and posts the full request to
  the management group with a single "✅ پرداخت شد (دستی انجام دادم)"
  button. An admin sends the prize themselves, by hand, then taps that
  button just to update the record -- nothing in the bot ever sends a
  gift, Stars, or Premium to anyone automatically anymore.
- The owner-only "⚙️ تحویل جایزه (اکانت بانک)" menu (wallet, Stars
  account, GRAM rate, Premium prices, gift list) is unaffected by this —
  it was always just configuration, never the thing that sent anything.
- `webapp.py`/the Mini App's API code is left in place (unused, not
  started any differently) in case it's wanted again later; nothing about
  removing the Mini App required touching it beyond swapping its one
  delivery endpoint for the same manual mark-paid action described above.

## Running the Mini App on tgcloud while the bot stays on Railway (if you go back to it later)

If the Mini App's static files are hosted on a different origin than this
API (tgcloud instead of Railway), every `fetch()` call becomes
cross-origin, which needs two things that are now both in place:

- `public/index.html`'s `CFG.api` is set to the Railway URL
  (`https://ad-production-0c714bee.up.railway.app`) instead of a relative
  path, so it knows where to send API calls regardless of which origin
  it's actually served from. **Update this and re-push the Mini App if the
  Railway URL ever changes.**
- `webapp.py` now sends CORS headers (`Access-Control-Allow-Origin`, and
  answers the browser's `OPTIONS` preflight) on every `/api/...` route, so
  Railway accepts requests coming from the tgcloud origin instead of
  silently rejecting them. Defaults to `*` (any origin) — set
  `MINIAPP_CORS_ORIGIN` in Railway's variables to lock it down to the
  tgcloud URL specifically once that URL is final, if you'd rather not
  leave it wide open.

To actually push this synced copy to the existing tgcloud project (the one
set up earlier for the GiftifyHelperBot test bot — that project is just a
static file host, so reusing it for the real Mini App content is fine, you
don't need Serverless enabled on BoostlyAdsBot itself): replace that
project's `public/index.html` with the one in this zip and run
`npx tgcloud push public/` from there, then point BoostlyAdsBot's Menu
Button (BotFather) at that tgcloud URL instead of (or as well as) the
Railway one.

## Why the admin tab wasn't showing

When the demo giveaways were stripped out, `S.isAdmin` was also changed
from a hardcoded `true` to `false` (correct default, since the real check
has to come from the server — the whole admin lock-down from the previous
round only matters if the client can't just claim `isAdmin:true` itself).
But nothing was calling the server to ask yet, so the admin tab never had a
chance to turn on for anyone, including you.

Fixed now: on boot, if the page is actually opened inside Telegram (i.e.
`tg.initData` is non-empty), it calls `GET /api/me` with that initData and
sets `isAdmin` from the server's answer — which checks against the same
`GW_ADMIN_IDS` (`8292338949` / `858897695`) as the chat panel. Opening the
Railway URL directly in a plain browser (like your first test) still won't
show it, since there's no Telegram initData outside the Telegram app —
open it via the bot's menu button / Mini App launcher instead.

This is the *only* piece of real API wiring added this round — the rest of
the Mini App (joining, creating, rates, etc.) still runs on local demo
state, as called out below.

## Still not real-tested

Everything above is new code, checked only with `python -m py_compile` —
none of it has run against a live bot token yet. Specific things worth
poking at first:
- The giveaway card's premium-emoji placeholders (`ge(...)` calls) assume
  the bot account itself has Telegram Premium, same as the existing
  `custom_emoji()` helper elsewhere in this bot — if a given emoji id turns
  out wrong/retired, Telegram just falls back to the plain-emoji text, it
  won't error out.
- `get_user_chat_boosts` (the boost-requirement check) needs the bot to be
  an admin in that channel; if it isn't, the check currently fails closed
  (treats it as "not boosted").
- The Mini App's own JS still mutates its local demo array instead of
  calling this API — wiring every Mini App action to a real `fetch()`
  against these endpoints is the next piece, separate from what's in this
  zip.
