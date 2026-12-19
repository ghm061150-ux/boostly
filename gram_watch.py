"""Background poller that watches the bank's GRAM/TON wallet for incoming
transfers and matches them, by exact amount and the memo (comment) we gave
the giveaway creator, against giveaways waiting on a GRAM payment.

Requires:
  GRAM_WALLET_ADDRESS   — the bank's wallet address (also shown in the Mini App)
  TONCENTER_API_KEY     — optional but recommended (higher rate limit),
                           from https://toncenter.com

This file has not been run against a live wallet — only checked for syntax.
It assumes incoming transfers carry a text comment equal to the memo
("GW" + the giveaway's public_id, upper-cased) stored in
giveaway_payment_requests.memo — confirm that's actually how transfers from
Telegram's built-in "Money" wallet show up before relying on this; if that
wallet doesn't let the sender attach a custom comment, this whole matching
strategy needs to change (e.g. a unique micro-amount suffix per giveaway
instead of a comment).
"""
import asyncio
import base64
import logging
import os

import giveaways_db as gdb

log = logging.getLogger("boostly.gram_watch")

POLL_SECONDS = int(os.getenv("GRAM_WATCH_POLL_SECONDS", "30"))
TONCENTER_BASE = os.getenv("TONCENTER_BASE", "https://toncenter.com/api/v2")


def enabled():
    return bool(os.getenv("GRAM_WALLET_ADDRESS"))


def _decode_comment(msg):
    body = (msg or {}).get("msg_data", {})
    if body.get("@type") == "msg.dataText":
        try:
            return base64.b64decode(body.get("text", "")).decode("utf-8", "ignore").strip()
        except Exception:
            return ""
    return ""


async def _poll_once(fetch):
    waiting = gdb.waiting_payment_requests("gram")
    if not waiting:
        return
    address = os.getenv("GRAM_WALLET_ADDRESS")
    params = {"address": address, "limit": 50, "archival": "true"}
    if os.getenv("TONCENTER_API_KEY"):
        params["api_key"] = os.getenv("TONCENTER_API_KEY")
    qs = "&".join(f"{k}={v}" for k, v in params.items())
    res = await fetch(f"{TONCENTER_BASE}/getTransactions?{qs}")
    if not res.ok:
        log.warning("toncenter getTransactions failed: %s", res.status)
        return
    data = await res.json()
    txs = data.get("result", [])

    waiting.sort(key=lambda r: r["created_at"])
    used = set()
    for req in waiting:
        for tx in txs:
            tx_id = tx.get("transaction_id", {}).get("hash")
            if not tx_id or tx_id in used:
                continue
            in_msg = tx.get("in_msg") or {}
            value_gram = int(in_msg.get("value", "0")) / 1e9
            comment = _decode_comment(in_msg)
            if comment == req["memo"] and abs(value_gram - float(req["amount"])) < 1e-6:
                used.add(tx_id)
                gid = gdb.match_payment(req["id"], tx_id)
                log.info("matched GRAM payment request %s -> giveaway %s (tx %s)",
                          req["id"], gid, tx_id)
                break


async def run_forever(fetch=None):
    if not enabled():
        log.info("gram_watch disabled (GRAM_WALLET_ADDRESS not set)")
        return
    if fetch is None:
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async def _fetch(url):
                async with session.get(url) as resp:
                    text = await resp.text()
                    import json as _json
                    class _R:
                        ok = resp.status == 200
                        status = resp.status
                        async def json(self_inner):
                            return _json.loads(text)
                    return _R()
            await _run_loop(_fetch)
    else:
        await _run_loop(fetch)


async def _run_loop(fetch):
    log.info("gram_watch polling every %ss", POLL_SECONDS)
    while True:
        try:
            await _poll_once(fetch)
        except Exception:
            log.exception("gram_watch poll failed")
        await asyncio.sleep(POLL_SECONDS)
