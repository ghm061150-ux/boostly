"""Background poller that watches the bank account's incoming Stars gifts and
matches them against giveaways waiting on a Stars payment (pay_mode='bot',
category in gifts/stars).

Requires a logged-in Telethon *user* session for the bank account (not the
bot token) — Stars-transaction history is only exposed to the account that
owns it, via MTProto's payments.getStarsTransactions. Needs:

  BANK_API_ID, BANK_API_HASH   — from https://my.telegram.org
  BANK_STRING_SESSION          — a Telethon StringSession for the bank
                                  account, generated once, offline, with
                                  Telethon's StringSession().save()

This file has not been run against live credentials — only checked for
syntax. Treat it as a first draft: Stars-gift amounts may be constrained to
specific denominations in practice, and the `gift`/`refund` flags on
starsTransaction should be re-checked against a real account before relying
on this for real prize money.
"""
import asyncio
import logging
import os

import giveaways_db as gdb

log = logging.getLogger("boostly.stars_watch")

POLL_SECONDS = int(os.getenv("STARS_WATCH_POLL_SECONDS", "30"))


# Hardcoded per the project owner's explicit request (my.telegram.org app
# credentials for the bank account) -- these identify the *application*,
# not the account itself, so they alone don't grant access to anything.
# BANK_STRING_SESSION is what actually authorizes the session and is
# deliberately NOT hardcoded anywhere: treat it like a password and only
# ever set it as an environment variable.
DEFAULT_BANK_API_ID = "18661296"
DEFAULT_BANK_API_HASH = "e7e7cd66a52d3221a8bb68e5490edfcc"


def enabled():
    return bool(os.getenv("BANK_STRING_SESSION"))


async def _make_client():
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    api_id = int(os.getenv("BANK_API_ID", DEFAULT_BANK_API_ID))
    api_hash = os.getenv("BANK_API_HASH", DEFAULT_BANK_API_HASH)
    session = os.getenv("BANK_STRING_SESSION")
    client = TelegramClient(StringSession(session), api_id, api_hash)
    await client.connect()
    if not await client.is_user_authorized():
        raise RuntimeError("BANK_STRING_SESSION is not authorized; generate it interactively "
                            "with Telethon first, then store the string in env, never in code")
    return client


async def _poll_once(client):
    from telethon.tl.functions.payments import GetStarsTransactionsRequest
    from telethon.tl.types import InputPeerSelf

    waiting = gdb.waiting_payment_requests("stars")
    if not waiting:
        return

    result = await client(GetStarsTransactionsRequest(peer=InputPeerSelf(), offset="", limit=100))
    incoming = [t for t in result.history if getattr(t, "gift", False)
                and not getattr(t, "refund", False) and t.stars.amount > 0]

    # Oldest requests first, so an older giveaway is matched before a newer
    # one when two happen to want the same amount.
    waiting.sort(key=lambda r: r["created_at"])
    used_tx = set()
    for req in waiting:
        match = next((t for t in incoming
                      if t.id not in used_tx and int(t.stars.amount) == int(req["amount"])), None)
        if match:
            used_tx.add(match.id)
            gid = gdb.match_payment(req["id"], str(match.id))
            log.info("matched Stars payment request %s -> giveaway %s (tx %s)",
                      req["id"], gid, match.id)


async def run_forever():
    if not enabled():
        log.info("stars_watch disabled (BANK_API_ID/BANK_API_HASH/BANK_STRING_SESSION not set)")
        return
    client = await _make_client()
    log.info("stars_watch connected, polling every %ss", POLL_SECONDS)
    try:
        while True:
            try:
                await _poll_once(client)
            except Exception:
                log.exception("stars_watch poll failed")
            await asyncio.sleep(POLL_SECONDS)
    finally:
        await client.disconnect()
