"""aiohttp application for the Giveaway Mini App.

Runs inside the same process as the aiogram bot (started from bot.main()).
Serves the Mini App's static file and a JSON API under /api/, with every
/api/ call authenticated via Telegram's WebApp initData (see
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app).

NOTE: this has not been run against a live bot token / real Telegram client —
only checked for syntax. Test it end to end before relying on it.
"""
import hashlib
import hmac
import json
import os
import time
import logging
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qsl

from aiohttp import web

import giveaways_db as gdb
from profile_card import render_card, verify_card

log = logging.getLogger("boostly.webapp")

STATIC_DIR = Path(__file__).with_name("public")
INIT_DATA_MAX_AGE = 24 * 3600  # seconds; reject stale initData


def verify_init_data(init_data: str, bot_token: str, max_age=INIT_DATA_MAX_AGE):
    """Returns the parsed dict (with 'user' as a dict) if init_data is a
    genuine, fresh Telegram WebApp init string signed with this bot's token;
    otherwise None. See Telegram's "Validating data" docs for the algorithm."""
    if not init_data or not bot_token:
        return None
    try:
        pairs = dict(parse_qsl(init_data, strict_parsing=True))
    except ValueError:
        return None
    recv_hash = pairs.pop("hash", None)
    if not recv_hash:
        return None
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, recv_hash):
        return None
    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError:
        return None
    if max_age and time.time() - auth_date > max_age:
        return None
    out = dict(pairs)
    if "user" in out:
        try:
            out["user"] = json.loads(out["user"])
        except Exception:
            out["user"] = None
    return out


# The Mini App's static files can live on a different origin than this API
# (e.g. hosted on Telegram Serverless/tgcloud while this server stays on
# Railway) -- that makes every fetch() call cross-origin, so the browser
# needs these headers or it blocks the request before it ever reaches us.
MINIAPP_CORS_ORIGIN = os.getenv("MINIAPP_CORS_ORIGIN", "*")


@web.middleware
async def cors_middleware(request, handler):
    if request.path.startswith("/api/") and request.method == "OPTIONS":
        return web.Response(headers={
            "Access-Control-Allow-Origin": MINIAPP_CORS_ORIGIN,
            "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, X-Telegram-Init-Data",
            "Access-Control-Max-Age": "86400",
        })
    response = await handler(request)
    if request.path.startswith("/api/"):
        response.headers["Access-Control-Allow-Origin"] = MINIAPP_CORS_ORIGIN
    return response


def json_error(message, status=400, code=None):
    payload = {"error": message}
    if code:
        payload["code"] = code
    return web.json_response(payload, status=status)


@web.middleware
async def auth_middleware(request, handler):
    """Every /api/ route gets request["user"] (a dict) and
    request["init_data"] (the verified raw mapping), or 401s."""
    if not request.path.startswith("/api/"):
        return await handler(request)
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    if not init_data and request.method == "GET":
        init_data = request.query.get("init_data", "")
    parsed = verify_init_data(init_data, request.app["bot_token"])
    if not parsed or not parsed.get("user"):
        return json_error("Unauthorized Telegram init data", status=401)
    request["user"] = parsed["user"]
    request["init_data"] = parsed
    return await handler(request)


def is_admin_user(app, user_id):
    is_admin_fn = app.get("is_admin_fn")
    if is_admin_fn:
        try:
            return bool(is_admin_fn(user_id))
        except Exception:
            pass
    return user_id == app["owner_id"]


def require_admin(request):
    if not is_admin_user(request.app, request["user"]["id"]):
        raise web.HTTPForbidden(reason="admin only")


def giveaway_public(g, viewer_id=None):
    """Shapes a giveaway row for the Mini App; strips payment/internal fields
    unless the viewer is the owner or an admin."""
    out = {k: g[k] for k in (
        "public_id", "title", "prize_text", "category", "pay_mode", "winners_count",
        "distribution", "capacity", "requires_premium", "requires_boost_channel",
        "requires_boost_count", "captcha_enabled", "banner_text", "status", "ends_at",
        "channels", "ranks", "entries_count", "owner_id")}
    if viewer_id == g["owner_id"]:
        out.update(amount_due=g["amount_due"], pay_asset=g["pay_asset"], pay_memo=g["pay_memo"])
    return out


async def bot_is_channel_admin(bot, channel):
    """A channel can only be required for a giveaway (or checked for
    membership) once this bot is an admin there -- otherwise
    get_chat_member for ordinary members fails/lies anyway, so we reject the
    channel up front with a clear reason instead of creating a giveaway
    that can never actually verify joins."""
    try:
        me = await bot.get_me()
        member = await bot.get_chat_member(channel, me.id)
        return member.status in ("administrator", "creator")
    except Exception as e:
        log.info("bot-admin check failed for %s: %s", channel, e)
        return False


async def check_membership(bot, user_id, channels):
    """Returns {channel: bool} — best effort; a failed lookup (bot not admin
    there, channel renamed, etc.) counts as not-a-member rather than raising,
    so one bad channel doesn't 500 the whole check."""
    out = {}
    for ch in channels:
        try:
            member = await bot.get_chat_member(ch, user_id)
            out[ch] = member.status in ("member", "administrator", "creator")
        except Exception as e:
            log.info("membership check failed for %s / %s: %s", ch, user_id, e)
            out[ch] = False
    return out


async def check_boost(bot, user_id, channel, required):
    if not channel or required <= 0:
        return True
    try:
        boosts = await bot.get_user_chat_boosts(channel, user_id)
        return len(boosts.boosts or []) >= required
    except Exception as e:
        log.info("boost check failed for %s / %s: %s", channel, user_id, e)
        return False


def routes(app):
    r = web.RouteTableDef()

    @r.get("/")
    async def index(request):
        # Telegram's in-app WebView is known to cache a Mini App's HTML
        # aggressively across deploys, independent of a normal browser's
        # cache -- explicit no-store headers here are the fix (closing and
        # reopening the Mini App, or restarting the Telegram app, is the
        # user-side equivalent when a stale version is already cached).
        f = STATIC_DIR / "index.html"
        if not f.exists():
            return web.Response(text="Mini App build not found (public/index.html missing)",
                                 status=500)
        html = f.read_text(encoding="utf-8")
        return web.Response(text=html, content_type="text/html", headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache", "Expires": "0"})

    @r.get("/api/me")
    async def me(request):
        u = request["user"]
        return web.json_response({
            "id": u["id"], "first_name": u.get("first_name", ""),
            "username": u.get("username", ""), "is_premium": bool(u.get("is_premium")),
            "is_admin": is_admin_user(app, u["id"]),
            "hosted": gdb.list_giveaways(owner_id=u["id"]),
            "won": gdb.my_wins(u["id"]),
            "prefs": gdb.user_pref(u["id"]),  # {lang, theme} chosen on first /start in chat, if any
        })

    @r.get("/api/giveaways")
    async def list_active(request):
        uid = request["user"]["id"]
        rows = [giveaway_public(g, uid) for g in gdb.list_giveaways(status=gdb.STATUS_ACTIVE)]
        return web.json_response(rows)

    @r.get("/api/giveaways/{pid}")
    async def detail(request):
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        if not g:
            return json_error("not found", 404)
        return web.json_response(giveaway_public(g, request["user"]["id"]))

    @r.post("/api/giveaways/{pid}/check")
    async def check(request):
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        if not g:
            return json_error("not found", 404)
        uid = request["user"]["id"]
        mem = await check_membership(app["bot"], uid, g["channels"])
        premium_ok = (not g["requires_premium"]) or bool(request["user"].get("is_premium"))
        boost_ok = await check_boost(app["bot"], uid, g["requires_boost_channel"],
                                      g["requires_boost_count"])
        return web.json_response({"channels": mem, "premium_ok": premium_ok, "boost_ok": boost_ok,
                                   "ok": all(mem.values()) and premium_ok and boost_ok})

    @r.post("/api/giveaways/{pid}/join")
    async def join(request):
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        if not g:
            return json_error("not found", 404)
        uid = request["user"]["id"]
        mem = await check_membership(app["bot"], uid, g["channels"])
        if not all(mem.values()):
            return json_error("join the required channels first", 409, code="NEEDS_JOIN")
        body = await request.json() if request.can_read_body else {}
        ref = (body or {}).get("ref")
        code, err = gdb.join(g["id"], SimpleNamespace(**request["user"]), ref_code_used=ref)
        if err == "already_joined":
            return json_error("already joined", 409, code="ALREADY_JOINED")
        if err:
            return json_error(err, 409)
        return web.json_response({"ref_code": code})

    @r.post("/api/giveaways/{pid}/cancel")
    async def cancel(request):
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        if not g:
            return json_error("not found", 404)
        gdb.cancel_join(g["id"], request["user"]["id"])
        return web.json_response({"ok": True})

    @r.post("/api/channels/check")
    async def channel_check(request):
        body = await request.json()
        channel = str(body.get("channel", "")).strip()
        if not channel:
            return json_error("missing channel", 400)
        ok = await bot_is_channel_admin(app["bot"], channel)
        return web.json_response({"ok": ok, "channel": channel})

    @r.post("/api/giveaways")
    async def create(request):
        u = request["user"]
        body = await request.json()
        try:
            title = str(body["title"])[:120]
            prize_text = str(body.get("prize_text") or title)[:300]
            winners = max(1, min(100, int(body.get("winners_count", 1))))
            days = max(1, int(body.get("days", 1)))
            channels = [gdb.norm_channel(c) for c in body.get("channels", []) if c and str(c).strip()]
            channels = [c for c in channels if c][:10]
            boost_channel = str(body.get("requires_boost_channel", "")).strip()
            channels_to_verify = list(channels) + ([boost_channel] if boost_channel else [])
            bad = [c for c in channels_to_verify
                   if not await bot_is_channel_admin(app["bot"], c)]
            if bad:
                return json_error(
                    "ربات در این کانال‌ها ادمین نیست، پس نمی‌تواند عضویت را بررسی کند: "
                    + ", ".join(bad), 400, code="BOT_NOT_ADMIN")
            pay_mode = body.get("pay_mode") if body.get("pay_mode") in (gdb.PAY_BOT, gdb.PAY_ORG) else gdb.PAY_ORG
            category = body.get("category", "") if pay_mode == gdb.PAY_BOT else ""
            distribution = body.get("distribution") if body.get("distribution") in ("rand", "first", "ref") else "rand"
            ranks = body.get("ranks", [])
        except (KeyError, ValueError, TypeError) as e:
            return json_error(f"bad input: {e}", 400)

        amount_due, pay_asset = 0.0, ""
        if pay_mode == gdb.PAY_BOT:
            if category == gdb.CAT_GIFTS:
                gifts = json.loads(gdb.rate("gifts_json"))
                total = sum(g["s"] * int(body.get("gifts", {}).get(str(i), 0))
                            for i, g in enumerate(gifts))
                if total < 50:
                    return json_error("gift total must be at least 50 Stars", 400, code="MIN_50")
                amount_due, pay_asset = total, "stars"
            elif category == gdb.CAT_STARS:
                amount_due, pay_asset = float(body.get("amount", 0)), "stars"
            elif category == gdb.CAT_GRAM:
                amount_due, pay_asset = float(body.get("amount", 0)), "gram"
            elif category == gdb.CAT_PREM:
                plan = str(body.get("plan", "3"))
                amount_due = float(gdb.rate(f"prem_{plan}m_gram") or 0)
                pay_asset = "gram"
            # CAT_NFT / CAT_TGI / CAT_OTHER: coordinated manually, no auto amount

        from datetime import datetime, timedelta, timezone
        ends_at = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat(timespec="seconds")
        draft = gdb.get_draft(body.get("draft_id", "")) if body.get("draft_id") else None

        gid, pid, memo = gdb.create_giveaway(
            owner_id=u["id"], title=title, prize_text=prize_text, category=category,
            pay_mode=pay_mode, winners_count=winners, ends_at=ends_at, channels=channels,
            distribution=distribution, requires_premium=bool(body.get("requires_premium")),
            requires_boost_channel=body.get("requires_boost_channel", ""),
            requires_boost_count=int(body.get("requires_boost_count", 0) or 0),
            captcha_enabled=bool(body.get("captcha_enabled")),
            banner_text=(draft or {}).get("banner_text", ""),
            banner_file_id=(draft or {}).get("banner_file_id", ""),
            amount_due=amount_due, pay_asset=pay_asset, ranks=ranks)

        g = gdb.get_giveaway(gid=gid)
        if g["status"] == gdb.STATUS_PENDING:
            await notify_management_group(app, g)
        return web.json_response(giveaway_public(g, u["id"]))

    @r.get("/card/{uid}")
    async def profile_card(request):
        """Profile card as a JPEG for inline results. Values come in the URL and are
        signed with the bot token, so nobody can ask for someone else's card."""
        q = request.query
        try:
            uid = int(request.match_info["uid"])
            name = q.get("n", "")[:40]
            prem = q.get("p", "0") == "1"
            c, won, joined = int(q.get("c", 0)), int(q.get("w", 0)), int(q.get("j", 0))
        except ValueError:
            return web.Response(status=400)
        if not verify_card(app["bot_token"], uid, name, prem, c, won, joined, q.get("s", "")):
            return web.Response(status=403)
        data = render_card(name, prem, c, won, joined)
        return web.Response(body=data, content_type="image/jpeg",
                            headers={"Cache-Control": "public, max-age=300"})

    @r.get("/api/drafts/{did}")
    async def draft_get(request):
        d = gdb.get_draft(request.match_info["did"])
        if not d or d["owner_id"] != request["user"]["id"]:
            return web.json_response({"banner_text": "", "has_image": False})
        return web.json_response({"banner_text": d["banner_text"],
                                   "has_image": bool(d["banner_file_id"])})

    @r.post("/api/claim")
    async def claim(request):
        body = await request.json()
        winner_id, dest = body.get("winner_id"), str(body.get("dest", "")).strip()
        if not winner_id or len(dest) < 3:
            return json_error("missing winner_id/dest", 400)
        gdb.request_claim(winner_id, dest)
        return web.json_response({"ok": True})

    # ---------------- admin ----------------

    @r.get("/api/admin/giveaways")
    async def admin_list(request):
        require_admin(request)
        status = request.query.get("status") or None
        return web.json_response(gdb.list_giveaways(status=status))

    @r.get("/api/admin/giveaways/{pid}")
    async def admin_detail(request):
        require_admin(request)
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        if not g:
            return json_error("not found", 404)
        return web.json_response(g)

    @r.post("/api/admin/giveaways/{pid}/approve")
    async def admin_approve(request):
        require_admin(request)
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        gdb.set_status(g["id"], gdb.STATUS_ACTIVE)
        return web.json_response({"ok": True})

    @r.post("/api/admin/giveaways/{pid}/reject")
    async def admin_reject(request):
        require_admin(request)
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        gdb.set_status(g["id"], gdb.STATUS_REJECTED)
        return web.json_response({"ok": True})

    @r.post("/api/admin/giveaways/{pid}/ban")
    async def admin_ban(request):
        require_admin(request)
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        body = await request.json()
        gdb.set_status(g["id"], gdb.STATUS_BANNED, ban_reason=str(body.get("reason", "")))
        if body.get("ban_owner"):
            gdb.ban_owner_giveaways(g["owner_id"], str(body.get("reason", "")))
        return web.json_response({"ok": True})

    @r.post("/api/admin/giveaways/{pid}/pause")
    async def admin_pause(request):
        require_admin(request)
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        gdb.set_status(g["id"], gdb.STATUS_PAUSED if g["status"] == gdb.STATUS_ACTIVE else gdb.STATUS_ACTIVE)
        return web.json_response({"ok": True})

    @r.put("/api/admin/giveaways/{pid}")
    async def admin_edit(request):
        require_admin(request)
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        body = await request.json()
        fields = {k: body[k] for k in ("title", "prize_text", "winners_count", "ends_at") if k in body}
        gdb.update_fields(g["id"], **fields)
        return web.json_response({"ok": True})

    @r.post("/api/admin/giveaways/{pid}/draw")
    async def admin_draw(request):
        require_admin(request)
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        winners = gdb.draw_winners(g["id"])
        return web.json_response({"winners": winners})

    @r.get("/api/admin/giveaways/{pid}/entries")
    async def admin_entries(request):
        require_admin(request)
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        return web.json_response(gdb.list_entries(g["id"], request.query.get("q", "")))

    @r.post("/api/admin/giveaways/{pid}/chances")
    async def admin_chances(request):
        require_admin(request)
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        body = await request.json()
        extra = gdb.set_extra_chances(g["id"], int(body["user_id"]), int(body.get("extra", 0)))
        return web.json_response({"extra": extra})

    @r.post("/api/admin/giveaways/{pid}/flags/dismiss")
    async def admin_dismiss(request):
        require_admin(request)
        g = gdb.get_giveaway(public_id=request.match_info["pid"])
        gdb.dismiss_flags(g["id"])
        return web.json_response({"ok": True})

    @r.post("/api/admin/winners/{wid}/mark_paid")
    async def admin_mark_paid(request):
        # Prize delivery is manual-only by design: an admin sends the prize
        # themselves (outside the bot), then calls this just to update the
        # record -- nothing here ever sends anything to anyone.
        require_admin(request)
        w = gdb.winner_by_id(request.match_info["wid"])
        if not w:
            return json_error("not found", 404)
        gdb.mark_paid(w["id"])
        return web.json_response({"ok": True})

    @r.get("/api/admin/rates")
    async def admin_rates_get(request):
        require_admin(request)
        return web.json_response(gdb.all_rates())

    @r.post("/api/admin/rates")
    async def admin_rates_set(request):
        require_admin(request)
        body = await request.json()
        for k in gdb.DEFAULT_RATES:
            if k in body:
                gdb.set_rate(k, body[k])
        return web.json_response(gdb.all_rates())

    app.add_routes(r)


async def notify_management_group(app, g):
    bot = app["bot"]
    custom_emoji = app.get("custom_emoji_fn") or (lambda eid, fb: fb)
    text = (f"{custom_emoji('5877410604225924969','📨')} <b>درخواست جایزه جدید</b>\n\n"
            f"🎁 {g['title']}\n"
            f"💳 {g['amount_due']} {'⭐' if g['pay_asset']=='stars' else 'GRAM'}\n"
            f"👤 owner: <code>{g['owner_id']}</code>\n"
            f"کد پیگیری: <code>{g['public_id']}</code>")
    try:
        await bot.send_message(app["management_group_id"], text)
    except Exception as e:
        log.warning("could not notify management group: %s", e)


async def build_webapp(bot, missing_mandatory_channels_fn, custom_emoji_fn,
                        management_group_id, owner_id, is_admin_fn=None):
    """Builds and starts (setup only, no TCP bind) the aiohttp app; bot.py
    binds it to a port with a TCPSite and starts that site itself."""
    gdb.init_db()
    app = web.Application(middlewares=[cors_middleware, auth_middleware])
    app["bot"] = bot
    app["bot_token"] = bot.token
    app["management_group_id"] = management_group_id
    app["owner_id"] = owner_id
    app["is_admin_fn"] = is_admin_fn
    app["custom_emoji_fn"] = custom_emoji_fn
    routes(app)
    if STATIC_DIR.exists():
        app.router.add_static("/assets/", STATIC_DIR, name="assets")
    runner = web.AppRunner(app)
    await runner.setup()
    return runner
