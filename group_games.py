"""Group mini-games: /game (admins start a round), /end (close it + winners list).

Players send Telegram's own dice emojis (🎰 🎲 🎯 ⚽ 🏀). Telegram generates the
result, the bot only reads the value, so nobody can fake a win.

Money is never involved here: this is entertainment only.

Telegram dice values for slot/football/basketball are NOT documented as a
plain symbol table. The mappings below are best guesses and MUST be checked
with a few test sends before a real round (see VALUE_CHECK_NOTE).
"""
import asyncio
import logging
import random
import re
from datetime import datetime, timedelta, timezone

from aiogram import F
from aiogram.filters import Command
from aiogram.types import (CallbackQuery, ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup,
                           Message, ReactionTypeEmoji)

import db

log = logging.getLogger("boostly.games")

# ---------------- premium emoji ids (from the lists you sent) ----------------
EMO = {
    "pick_game": "6003710083274381871", "casino": "5881831195020369702", "dice": "5305651964938315230",
    "dart": "5350460637182993292", "football": "5373101763442255191", "basketball": "5384088040677319401",
    "start": "5145427681680032825", "end": "5411520005386806155", "list": "5956561916573782596",
    "notify": "5909201569898827582", "settings": "5877260593903177342", "settings_adv": "5877260593903177342",
    "mode_one": "5920344347152224466", "mode_all": "5846008814129649022", "tries": "6005843436479975944",
    "duration": "5776219138917668486", "on": "5872829476143894491", "off": "5352759161945867747",
    "back": "5775937998948404844", "plus": "5877413297170419326", "minus": "5825794181183836432",
    "confirm": "5775937998948404844", "slot_777": "5882006249297420539", "slot_grape": "5882235626320830558",
    "slot_bar": "5882095696286327204", "slot_lemon": "5881801040054985094", "winner_header": "5424767999515040992",
    "lucky": "5395325195542078574",
}
LT_EMO = {
    "started": "5282806754718012568", "per_msg": "5974464899336637626", "wait": "5787321032377378670",
    "settings": "5974104203688152439", "ended": "5820914716083491557", "list": "6001526766714227911",
    "kicked": "6039706685218491358", "winners": "5424767999515040992", "duration": "5936170807716745162",
}
DUR_UNITS = {"day": 1440, "hour": 60, "minute": 1}      # minutes per unit
DUR_STEP = {"day": 1, "hour": 1, "minute": 5}           # ➕➖ step per unit
DUR_MAX = {"day": 30, "hour": 23, "minute": 55}         # upper bound per unit
UNIT_FA = {"day": "روز", "hour": "ساعت", "minute": "دقیقه"}
RANDOM_PREMIUM = ["5821017653564675773", "5823629217018942182", "5821422617441080163",
                  "5823716537999046267", "5823234251826401952"]
LT_BTN = {
    "more": "5974388500458375909", "less": "5974405791996710295", "time": "5974585609392492550",
    "winners": "5821017653564675773", "no_admins": "6039706685218491358", "admins": "5974048815789903111",
    "unlimited": "5976544483846654540",
}
# winner messages: (plain fallback emoji, text, premium id) -- the 10 random lines
# (plain emoji, sentence, premium id for that sentence's own emoji)
WINNER_MSGS = [
    ("🏆", "تبریک {name}! برنده‌ی این دور شدی.", "5461151367559141950"),
    ("🎉", "{name} عالی بود! این دور مال تو شد.", "5819193894486679525"),
    ("🔥", "{name} درست همون چیزی بود که می‌خواستیم. برنده‌ی این دور تویی!", "5217822164362739968"),
    ("👑", "{name} شاه این دور شدی. دستت درد نکنه!", "5418238674267556907"),
    ("⭐", "{name} کارت درست بود و جایزه رو گرفتی!", "5983534912488082920"),
    ("🚀", "{name} سریع و دقیق بودی، مبارک باشه!", "6006061397480315684"),
    ("💎", "{name} درخشیدی و برنده شدی. خوش اومدی به جمع برنده‌ها!", "5350460637182993292"),
    ("🎯", "{name} دقیقاً نقطه‌ی هدف رو زدی. تبریک!", "5884500392640780142"),
    ("🥇", "{name} برنده‌ی این بازی شد. دمت گرم!", "5258040062028822951"),
    ("🍀", "{name} شانس این دور با تو بود. تبریک!", "5395325195542078574"),
]
# dice faces 1..6 (premium)
DICE_FACE = {1: "5456269518751948393", 2: "5456250195694080809", 3: "5456382802809347478",
             4: "5456503547224939436", 5: "5458597846292911883", 6: "5456409693599586877"}

# ---------------- value tables ----------------
# VALUE_CHECK_NOTE: dice (🎲) and dart (🎯) are plain 1..6, safe.
# Slot/football/basketball mappings below are guesses. Test them first.
# Source: TDesktop's slot decoding (documented in mtcute). The value is 1..64 and
# encodes three reels, each 0..3: 0 = BAR, 1 = grapes, 2 = lemon, 3 = seven.
# All three reels equal gives: bar=1, grapes=22, lemon=43, 777=64.
SLOT_VALUES = {"777": [64], "bar": [1], "grape": [22], "lemon": [43]}
FOOTBALL_VALUES = {"goal": [3, 4, 5], "post": [2], "out": [1]}   # guess
BASKETBALL_VALUES = {"goal": [4, 5], "rim": [2], "stuck": [3], "out": [1]}  # guess

GAME_KIND = {"casino": "🎰", "dice": "🎲", "dart": "🎯", "football": "⚽", "basketball": "🏀"}
EMOJI_TO_KIND = {v: k for k, v in GAME_KIND.items()}
CHOICE_GAMES = {"casino", "football", "basketball"}  # pick from a list
NUMBER_GAMES = {"dice", "dart"}                      # pick 1..6 with ➕➖

OUTCOME_LABEL = {
    "casino": {"777": "۷۷۷", "grape": "انگور", "bar": "بار", "lemon": "لیمو"},
    "football": {"goal": "⚽ گل", "post": "🥅 تیرک", "out": "🚫 اوت"},
    "basketball": {"goal": "⚽ گل", "rim": "🏀 برخورد با سبد", "stuck": "🤏 گیر کردن", "out": "🚫 اوت"},
}


# ---------------- storage ----------------
def init_lottery_db():
    with db.conn() as c:
        cols = {r["name"] for r in c.execute("PRAGMA table_info(lt_entries)")} if c.execute(
            "SELECT name FROM sqlite_master WHERE name='lt_entries'").fetchone() else set()
        c.executescript("""
        CREATE TABLE IF NOT EXISTS lt_sessions(
          chat_id INTEGER PRIMARY KEY, active INTEGER DEFAULT 1, winners_count INTEGER DEFAULT 1,
          ends_at TEXT, include_admins INTEGER DEFAULT 0, created_at TEXT);
        CREATE TABLE IF NOT EXISTS lt_entries(
          chat_id INTEGER, user_id INTEGER, name TEXT, tickets INTEGER DEFAULT 0, blocked INTEGER DEFAULT 0,
          PRIMARY KEY(chat_id, user_id));
        CREATE TABLE IF NOT EXISTS lt_winners(
          id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, user_id INTEGER, name TEXT, created_at TEXT);
        """)
        if "last_msg_id" not in {r["name"] for r in c.execute("PRAGMA table_info(lt_entries)")}:
            c.execute("ALTER TABLE lt_entries ADD COLUMN last_msg_id INTEGER")
        if "msg_id" not in {r["name"] for r in c.execute("PRAGMA table_info(lt_winners)")}:
            c.execute("ALTER TABLE lt_winners ADD COLUMN msg_id INTEGER")


def lt_active(chat_id):
    with db.conn() as c:
        return c.execute("SELECT * FROM lt_sessions WHERE chat_id=? AND active=1", (chat_id,)).fetchone()


def init_games_db():
    init_lottery_db()
    with db.conn() as c:
        if "msg_id" not in {r["name"] for r in c.execute("PRAGMA table_info(gm_winners)")}:
            c.execute("ALTER TABLE gm_winners ADD COLUMN msg_id INTEGER")
        c.execute("CREATE TABLE IF NOT EXISTS gm_settings(chat_id INTEGER PRIMARY KEY)")
        c.execute("CREATE TABLE IF NOT EXISTS gm_meta(k TEXT PRIMARY KEY, v TEXT)")
        cols = {r["name"] for r in c.execute("PRAGMA table_info(gm_settings)")}
        for name, ddl in [("mode", "TEXT DEFAULT 'one'"), ("tries", "INTEGER DEFAULT 1"),
                          ("duration_min", "INTEGER DEFAULT 0"), ("notify_start", "INTEGER DEFAULT 1"),
                          ("notify_win", "INTEGER DEFAULT 1"), ("notify_end", "INTEGER DEFAULT 1"),
                          ("show_list", "INTEGER DEFAULT 1"), ("winners_limit", "INTEGER DEFAULT 0")]:
            if name not in cols:
                c.execute(f"ALTER TABLE gm_settings ADD COLUMN {name} {ddl}")
        # one-time reset: rounds run without limits until an admin sets them in advanced settings
        if not c.execute("SELECT 1 FROM gm_meta WHERE k='defaults_v2'").fetchone():
            c.execute("UPDATE gm_settings SET mode='all', tries=0, winners_limit=0")
            c.execute("INSERT INTO gm_meta(k,v) VALUES('defaults_v2','1')")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS gm_settings(
          chat_id INTEGER PRIMARY KEY, mode TEXT DEFAULT 'one', tries INTEGER DEFAULT 1,
          duration_min INTEGER DEFAULT 0, notify_start INTEGER DEFAULT 1,
          notify_win INTEGER DEFAULT 1, notify_end INTEGER DEFAULT 1, show_list INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS gm_sessions(
          chat_id INTEGER PRIMARY KEY, kind TEXT, target TEXT, mode TEXT, tries INTEGER,
          ends_at TEXT, active INTEGER DEFAULT 1, created_at TEXT);
        CREATE TABLE IF NOT EXISTS gm_plays(
          chat_id INTEGER, user_id INTEGER, name TEXT, plays INTEGER DEFAULT 0,
          PRIMARY KEY(chat_id, user_id));
        CREATE TABLE IF NOT EXISTS gm_winners(
          id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, user_id INTEGER,
          name TEXT, created_at TEXT);
        """)


def get_settings(chat_id):
    with db.conn() as c:
        row = c.execute("SELECT * FROM gm_settings WHERE chat_id=?", (chat_id,)).fetchone()
        if not row:
            c.execute("INSERT INTO gm_settings(chat_id,mode,tries,winners_limit) VALUES(?,'all',0,0)", (chat_id,))
            row = c.execute("SELECT * FROM gm_settings WHERE chat_id=?", (chat_id,)).fetchone()
        return dict(row)


def set_setting(chat_id, key, value):
    get_settings(chat_id)
    with db.conn() as c:
        c.execute(f"UPDATE gm_settings SET {key}=? WHERE chat_id=?", (value, chat_id))


def get_session(chat_id):
    with db.conn() as c:
        row = c.execute("SELECT * FROM gm_sessions WHERE chat_id=? AND active=1", (chat_id,)).fetchone()
        return dict(row) if row else None


def start_session(chat_id, kind, target, s):
    now = datetime.now(timezone.utc)
    ends = (now + timedelta(minutes=s["duration_min"])).isoformat(timespec="seconds") if s["duration_min"] else None
    with db.conn() as c:
        c.execute("DELETE FROM gm_plays WHERE chat_id=?", (chat_id,))
        c.execute("DELETE FROM gm_winners WHERE chat_id=?", (chat_id,))
        c.execute("INSERT OR REPLACE INTO gm_sessions(chat_id,kind,target,mode,tries,ends_at,active,created_at) "
                  "VALUES(?,?,?,?,?,?,1,?)",
                  (chat_id, kind, str(target), s["mode"], s["tries"], ends, now.isoformat(timespec="seconds")))


def end_session(chat_id):
    with db.conn() as c:
        c.execute("UPDATE gm_sessions SET active=0 WHERE chat_id=?", (chat_id,))


def winners(chat_id):
    with db.conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM gm_winners WHERE chat_id=? ORDER BY id", (chat_id,))]


def _count_play(chat_id, user_id, name):
    with db.conn() as c:
        c.execute("INSERT INTO gm_plays(chat_id,user_id,name,plays) VALUES(?,?,?,1) "
                  "ON CONFLICT(chat_id,user_id) DO UPDATE SET plays=plays+1, name=excluded.name",
                  (chat_id, user_id, name))
        return c.execute("SELECT plays FROM gm_plays WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone()["plays"]


def _add_winner(chat_id, user_id, name, msg_id=None):
    with db.conn() as c:
        c.execute("INSERT INTO gm_winners(chat_id,user_id,name,msg_id,created_at) VALUES(?,?,?,?,?)",
                  (chat_id, user_id, name, msg_id, datetime.now(timezone.utc).isoformat(timespec="seconds")))


# ---------------- helpers ----------------
def pe(key_or_id, fallback):
    """HTML for a premium emoji (falls back to the plain emoji if no id)."""
    eid = EMO.get(key_or_id, key_or_id)
    return f'<tg-emoji emoji-id="{eid}">{fallback}</tg-emoji>' if eid else fallback


def btn(text, cb, style=None, icon_key=None):
    kw = {}
    if style:
        kw["style"] = style
    if icon_key and EMO.get(icon_key):
        # the premium icon replaces the plain emoji, so drop the plain one (no double emoji)
        kw["icon_custom_emoji_id"] = EMO[icon_key]
        text = re.sub(r"^[^\w\s]+\s*", "", text) or text
    try:
        return InlineKeyboardButton(text=text, callback_data=cb, **kw)
    except Exception:
        return InlineKeyboardButton(text=text, callback_data=cb)


def msg_link(chat_id, msg_id):
    """Public link to a message in a supergroup (-100… ids). None for other chats."""
    if msg_id and str(chat_id).startswith("-100"):
        return f"https://t.me/c/{str(chat_id)[4:]}/{msg_id}"
    return None


def winner_line(i, name, user_id, chat_id, msg_id):
    link = msg_link(chat_id, msg_id)
    tail = f' (<a href="{link}">پیام برنده</a>)' if link else ""
    return f"{i}. {_link(user_id, name)}{tail}"


def _link(user_id, name):
    return f'<a href="tg://user?id={int(user_id)}">{esc(name)}</a>'


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def is_admin(bot, chat_id, user_id):
    try:
        m = await bot.get_chat_member(chat_id, user_id)
        return m.status in ("administrator", "creator")
    except Exception as e:
        log.warning("admin check failed chat=%s user=%s: %s", chat_id, user_id, e)
        return False


NOT_ADMIN_TEXT = ("⚠️ <b>این دستور فقط برای مدیران گروه است.</b>\n"
                  "اگر مدیر هستید و پاسخی دریافت نکردید، ربات را مدیر گروه کنید.")


def target_ok(kind, target, value):
    if kind in NUMBER_GAMES:
        return value == int(target)
    if kind == "casino":
        return value in SLOT_VALUES.get(target, [])
    if kind == "football":
        return value in FOOTBALL_VALUES.get(target, [])
    if kind == "basketball":
        return value in BASKETBALL_VALUES.get(target, [])
    return False


def target_label(kind, target):
    if kind in NUMBER_GAMES:
        return f"عدد {target}"
    return OUTCOME_LABEL.get(kind, {}).get(target, str(target))


# in-memory wizard state: (chat_id, user_id) -> {"kind":..., "target":...}
WIZ = {}


# ---------------- /game menu ----------------
def menu_markup():
    rows = [
        [btn("🎰 کازینو", "gm:k:casino", "primary", "casino"), btn("🎲 تاس", "gm:k:dice", "primary", "dice")],
        [btn("🎯 دارت", "gm:k:dart", "primary", "dart"), btn("⚽ فوتبال", "gm:k:football", "primary", "football")],
        [btn("🏀 بسکتبال", "gm:k:basketball", "primary", "basketball")],
        [btn("⚙️ تنظیمات پیشرفته", "gm:adv", "primary", "settings_adv")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def cmd_game(m: Message):
    if not await is_admin(m.bot, m.chat.id, m.from_user.id):
        await m.reply(NOT_ADMIN_TEXT)
        return
    if get_session(m.chat.id):
        await m.reply(f"{pe('start','🚀')} یه بازی در جریان هست. با /end تمومش کن.", parse_mode="HTML")
        return
    await m.reply(f"{pe('pick_game','🎮')} <b>چه بازی‌ای رو شروع کنیم؟</b>", parse_mode="HTML", reply_markup=menu_markup())


async def cb_pick_kind(cq: CallbackQuery):
    if not await is_admin(cq.bot, cq.message.chat.id, cq.from_user.id):
        await cq.answer("فقط ادمین‌ها."); return
    kind = cq.data.split(":")[2]
    key = (cq.message.chat.id, cq.from_user.id)
    WIZ[key] = {"kind": kind, "target": None}
    if kind in CHOICE_GAMES:
        if kind == "casino":
            opts = [("۷۷۷", "777", "slot_777"), ("انگور", "grape", "slot_grape"),
                    ("بار", "bar", "slot_bar"), ("لیمو", "lemon", "slot_lemon")]
        elif kind == "football":
            opts = [("⚽ گل", "goal", "football"), ("🥅 تیرک", "post", "football"), ("🚫 اوت", "out", "football")]
        else:
            opts = [("⚽ گل", "goal", "basketball"), ("🏀 برخورد با سبد", "rim", "basketball"),
                    ("🤏 گیر کردن", "stuck", "basketball"), ("🚫 اوت", "out", "basketball")]
        rows = [[btn(lbl, f"gm:t:{v}", "primary", ik)] for lbl, v, ik in opts]
        rows.append([btn("🔙 بازگشت", "gm:back", "danger", "back")])
        await cq.message.edit_text(f"{pe('pick_game','🎮')} <b>کدوم نتیجه برنده باشه؟</b>", parse_mode="HTML",
                                   reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    else:
        WIZ[key]["target"] = 1
        await show_number_picker(cq)
    await cq.answer()


async def show_number_picker(cq):
    key = (cq.message.chat.id, cq.from_user.id)
    t = WIZ[key]["target"]
    kind = WIZ[key]["kind"]
    rows = [[btn("➖", "gm:n:-1", "danger", "minus"), btn(f"{t}", "gm:noop", "primary"), btn("➕", "gm:n:1", "success", "plus")],
            [btn("✅ شروع بازی", "gm:go", "success", "start")],
            [btn("🔙 بازگشت", "gm:back", "danger", "back")]]
    await cq.message.edit_text(f"{pe(kind if kind in EMO else 'dice', GAME_KIND[kind])} <b>عدد برنده:</b> {t}",
                               parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


async def cb_number(cq: CallbackQuery):
    key = (cq.message.chat.id, cq.from_user.id)
    if key not in WIZ:
        await cq.answer("دوباره /game بزن."); return
    d = int(cq.data.split(":")[2])
    t = max(1, min(6, WIZ[key]["target"] + d))
    WIZ[key]["target"] = t
    await show_number_picker(cq)
    await cq.answer()


async def cb_choice_target(cq: CallbackQuery):
    key = (cq.message.chat.id, cq.from_user.id)
    if key not in WIZ:
        await cq.answer("دوباره /game بزن."); return
    WIZ[key]["target"] = cq.data.split(":")[2]
    await cb_go(cq)


async def cb_go(cq: CallbackQuery):
    key = (cq.message.chat.id, cq.from_user.id)
    if key not in WIZ or WIZ[key]["target"] is None:
        await cq.answer("اول یه مقدار انتخاب کن."); return
    if not await is_admin(cq.bot, cq.message.chat.id, cq.from_user.id):
        await cq.answer("فقط ادمین‌ها."); return
    kind, target = WIZ[key]["kind"], WIZ[key]["target"]
    s = get_settings(cq.message.chat.id)
    start_session(cq.message.chat.id, kind, target, s)
    WIZ.pop(key, None)
    if s["notify_start"]:
        await cq.message.answer(start_text(kind, target, s), parse_mode="HTML")
    await cq.message.edit_text(f"{pe('start','🚀')} بازی شروع شد. نتیجه‌ها رو بفرستین!", parse_mode="HTML")
    await cq.answer()


async def cb_noop(cq: CallbackQuery):
    await cq.answer()


SLOT_KEY = {"777": "slot_777", "grape": "slot_grape", "bar": "slot_bar", "lemon": "slot_lemon"}


def start_text(kind, target, s):
    if kind == "casino":
        ikon = pe(SLOT_KEY.get(target, "casino"), "🎰")
    else:
        ikon = pe(kind, GAME_KIND[kind])
    lines = [f"{pe('start','🚀')} <b>بازی شروع شد</b>", "",
             f"{ikon} <b>برنده:</b> {esc(target_label(kind, target))}"]
    quote = []
    if s["mode"] == "one":
        quote.append("<b>حالت:</b> فقط اولین نفر")
    if s["tries"]:
        quote.append(f"<b>تعداد دفعه برای هر کاربر:</b> {s['tries']}")
    if s["winners_limit"] and s["mode"] != "one":
        quote.append(f"<b>تعداد برنده:</b> {s['winners_limit']}")
    if s["duration_min"]:
        quote.append(f"<b>مدت:</b> {s['duration_min']} دقیقه")
    if quote:
        lines += ["", "<blockquote>" + "\n".join(quote) + "</blockquote>"]
    return "\n".join(lines)


async def cb_back(cq: CallbackQuery):
    key = (cq.message.chat.id, cq.from_user.id)
    WIZ.pop(key, None)
    await cq.message.edit_text(f"{pe('pick_game','🎮')} <b>چه بازی‌ای رو شروع کنیم؟</b>", parse_mode="HTML",
                               reply_markup=menu_markup())
    await cq.answer()


# ---------------- advanced settings ----------------
def adv_markup(s):
    mode_txt = "👤 فقط یه نفر" if s["mode"] == "one" else "👥 همه‌ی برنده‌ها"
    tries_txt = "نامحدود" if not s["tries"] else str(s["tries"])
    dur_txt = "تا /end" if not s["duration_min"] else f"{s['duration_min']} دقیقه"
    def tog(v): return "✅ روشن" if v else "❌ خاموش"
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn(f"حالت برنده: {mode_txt}", "gm:mode", "primary", "mode_one")],
        [btn("➖", "gm:wl:-1", "danger", "minus"), btn(f"🥇 تعداد برنده: {s['winners_limit'] or 'نامحدود'}", "gm:noop", "primary"),
         btn("➕", "gm:wl:1", "success", "plus")],
        [btn("➖", "gm:tries:-1", "danger", "minus"), btn(f"🔁 تعداد دفعه: {tries_txt}", "gm:noop", "primary"),
         btn("➕", "gm:tries:1", "success", "plus")],
        [btn("➖", "gm:dur:-10", "danger", "minus"), btn(f"⏱ مدت: {dur_txt}", "gm:noop", "primary"),
         btn("➕", "gm:dur:10", "success", "plus")],
        [btn(f"🔔 شروع: {tog(s['notify_start'])}", "gm:tg:notify_start", "primary", "notify")],
        [btn(f"🔔 برنده: {tog(s['notify_win'])}", "gm:tg:notify_win", "primary", "notify")],
        [btn(f"🔔 پایان: {tog(s['notify_end'])}", "gm:tg:notify_end", "primary", "notify")],
        [btn(f"📄 نمایش لیست برنده‌ها: {tog(s['show_list'])}", "gm:tg:show_list", "primary", "list")],
        [btn("🔙 بازگشت", "gm:back", "danger", "back")],
    ])


async def cb_adv(cq: CallbackQuery):
    if not await is_admin(cq.bot, cq.message.chat.id, cq.from_user.id):
        await cq.answer("فقط ادمین‌ها."); return
    await cq.message.edit_text(f"{pe('settings_adv','🛠')} <b>تنظیمات پیشرفته</b>", parse_mode="HTML",
                               reply_markup=adv_markup(get_settings(cq.message.chat.id)))
    await cq.answer()


async def cb_adv_change(cq: CallbackQuery):
    if not await is_admin(cq.bot, cq.message.chat.id, cq.from_user.id):
        await cq.answer("فقط ادمین‌ها."); return
    chat = cq.message.chat.id
    parts = cq.data.split(":")
    s = get_settings(chat)
    action = parts[1]
    if action == "mode":
        set_setting(chat, "mode", "all" if s["mode"] == "one" else "one")
    elif action == "tries":
        set_setting(chat, "tries", max(0, min(10, s["tries"] + int(parts[2]))))
    elif action == "wl":
        set_setting(chat, "winners_limit", max(0, min(50, s["winners_limit"] + int(parts[2]))))
    elif action == "dur":
        set_setting(chat, "duration_min", max(0, min(600, s["duration_min"] + int(parts[2]))))
    elif action == "tg":
        key = parts[2]
        set_setting(chat, key, 0 if s[key] else 1)
    s = get_settings(chat)
    await cq.message.edit_reply_markup(reply_markup=adv_markup(s))
    await cq.answer()


# ---------------- playing: read the dice ----------------
async def on_dice(m: Message):
    kind = EMOJI_TO_KIND.get(m.dice.emoji)
    sess = get_session(m.chat.id)
    if kind and not sess and await is_admin(m.bot, m.chat.id, m.from_user.id):
        # calibration: admins send a dice with no round running and get its value back
        await m.reply(f"🔎 مقدار این {m.dice.emoji}: <code>{m.dice.value}</code>", parse_mode="HTML")
        return
    if not kind or not sess or sess["kind"] != kind:
        return
    if not target_ok(kind, sess["target"], m.dice.value):
        # a wrong try still uses up one of the player's tries
        if sess["tries"]:
            _count_play(m.chat.id, m.from_user.id, m.from_user.first_name or "")
        return
    s = get_settings(m.chat.id)
    limit = 1 if sess["mode"] == "one" else (s["winners_limit"] or None)
    if limit and len(winners(m.chat.id)) >= limit:
        return
    if sess["tries"]:
        plays = _count_play(m.chat.id, m.from_user.id, m.from_user.first_name or "")
        if plays > sess["tries"]:
            return
    name = m.from_user.first_name or (("@" + m.from_user.username) if m.from_user.username else "کاربر")
    if any(w["user_id"] == m.from_user.id for w in winners(m.chat.id)):
        return
    _add_winner(m.chat.id, m.from_user.id, name, m.message_id)
    if s["notify_win"]:
        fb, text, eid = random.choice(WINNER_MSGS)
        await m.reply(f'<tg-emoji emoji-id="{eid}">{fb}</tg-emoji> ' + text.format(name=_link(m.from_user.id, name)),
                      parse_mode="HTML")
    try:
        await m.bot.set_message_reaction(chat_id=m.chat.id, message_id=m.message_id,
                                         reaction=[ReactionTypeEmoji(emoji="🏆")])
    except Exception:
        log.exception("couldn't add the trophy reaction")
    if limit and len(winners(m.chat.id)) >= limit:
        end_session(m.chat.id)
        await finish_round(m.bot, m.chat.id)


# ---------------- /end ----------------
async def cmd_end(m: Message):
    if not await is_admin(m.bot, m.chat.id, m.from_user.id):
        await m.reply(NOT_ADMIN_TEXT)
        return
    ended_any = False
    if lt_active(m.chat.id):
        await finish_lottery(m.bot, m.chat.id)
        ended_any = True
    if get_session(m.chat.id):
        end_session(m.chat.id)
        await finish_round(m.bot, m.chat.id)
        ended_any = True
    if not ended_any:
        await m.reply("بازی یا لاتاری فعالی نیست.")


async def finish_round(bot, chat_id):
    s = get_settings(chat_id)
    ws = winners(chat_id)
    parts = []
    if s["notify_end"]:
        parts.append(f"{pe('end','🏁')} <b>بازی به پایان رسید</b>")
    if s["show_list"]:
        if ws:
            lines = [winner_line(i, w["name"], w["user_id"], chat_id, w.get("msg_id")) for i, w in enumerate(ws, start=1)]
            parts.append(f"<blockquote>{pe('list','📋')} <b>لیست برندگان</b>\n" + "\n".join(lines) + "</blockquote>")
        else:
            parts.append("<blockquote>کسی در این بازی برنده نشد.</blockquote>")
    if parts:
        await bot.send_message(chat_id, "\n\n".join(parts), parse_mode="HTML")


async def watchdog(bot):
    """Ends rounds whose duration is over (checked every 30 seconds)."""
    while True:
        try:
            with db.conn() as c:
                rows = [dict(r) for r in c.execute("SELECT * FROM gm_sessions WHERE active=1 AND ends_at IS NOT NULL")]
            now = datetime.now(timezone.utc)
            for r in rows:
                if datetime.fromisoformat(r["ends_at"]) <= now:
                    end_session(r["chat_id"])
                    await finish_round(bot, r["chat_id"])
        except Exception:
            log.exception("game watchdog tick failed")
        await asyncio.sleep(30)


def start_game_watchdog(bot):
    return asyncio.create_task(watchdog(bot))


# ---------------- lottery ----------------
# admins/owner: /lottery -> winners, duration (one unit at a time), admins in/out, start
# every normal group message while it runs = 1 ticket for that user
# /kick (reply) -> that user is removed and blocked from this lottery
LT_WIZ = {}


def _lt_w(chat_id):
    return LT_WIZ.setdefault(chat_id, {"winners": 1, "unit": "minute", "value": 10, "admins": 0})


def _lt_minutes(w):
    return w["value"] * DUR_UNITS[w["unit"]]


def _lt_duration_text(w):
    if not w["value"]:
        return "نامحدود (تا /end)"
    return f"{w['value']} {UNIT_FA[w['unit']]}"


def _ibtn(text, cb, style, icon_id):
    kw = {"style": style} if style else {}
    if icon_id:
        kw["icon_custom_emoji_id"] = icon_id
    try:
        return InlineKeyboardButton(text=text, callback_data=cb, **kw)
    except Exception:
        return InlineKeyboardButton(text=text, callback_data=cb)


def lt_settings_markup(chat_id):
    w = _lt_w(chat_id)
    adm = ("ادمین‌ها حساب میشن", "admins") if w["admins"] else ("ادمین‌ها حساب نمیشن", "no_admins")
    unit_row = [_ibtn(UNIT_FA[u], f"lt:u:{u}", "success" if w["unit"] == u else "primary", LT_EMO["duration"])
                for u in ("day", "hour", "minute")]
    return InlineKeyboardMarkup(inline_keyboard=[
        [_ibtn("کم", "lt:w:-1", "danger", LT_BTN["less"]),
         _ibtn(f"برنده: {w['winners']}", "gm:noop", "primary", LT_BTN["winners"]),
         _ibtn("زیاد", "lt:w:1", "success", LT_BTN["more"])],
        unit_row,
        [_ibtn("کم", "lt:v:-1", "danger", LT_BTN["less"]),
         _ibtn(f"مدت: {_lt_duration_text(w)}", "gm:noop", "primary", LT_BTN["time"]),
         _ibtn("زیاد", "lt:v:1", "success", LT_BTN["more"])],
        [_ibtn("تایم نامحدود", "lt:v:0", "primary", LT_BTN["unlimited"])],
        [_ibtn(adm[0], "lt:a", "primary", LT_BTN[adm[1]])],
        [_ibtn("شروع لاتاری", "lt:go", "success", None)],
    ])


async def cmd_lottery(m: Message):
    if not await is_admin(m.bot, m.chat.id, m.from_user.id):
        await m.reply(NOT_ADMIN_TEXT, parse_mode="HTML")
        return
    if lt_active(m.chat.id):
        await m.reply("یک لاتاری در جریان است. برای پایان دادن، <b>/end</b> را بفرستید.", parse_mode="HTML")
        return
    _lt_w(m.chat.id)
    await m.reply(f"{pe(LT_EMO['settings'],'⚙️')} <b>تنظیمات لاتاری</b>", parse_mode="HTML",
                  reply_markup=lt_settings_markup(m.chat.id))


async def cb_lt(cq: CallbackQuery):
    if not await is_admin(cq.bot, cq.message.chat.id, cq.from_user.id):
        await cq.answer("فقط مدیران گروه."); return
    chat = cq.message.chat.id
    w = _lt_w(chat)
    parts = cq.data.split(":")
    if parts[1] == "w":
        w["winners"] = max(1, min(50, w["winners"] + int(parts[2])))
    elif parts[1] == "u":
        w["unit"] = parts[2]
        w["value"] = min(w["value"], DUR_MAX[w["unit"]])
    elif parts[1] == "v":
        if parts[2] == "0":
            w["value"] = 0
        else:
            step = DUR_STEP[w["unit"]] * int(parts[2])
            w["value"] = max(0, min(DUR_MAX[w["unit"]], w["value"] + step))
    elif parts[1] == "a":
        w["admins"] = 0 if w["admins"] else 1
    elif parts[1] == "go":
        now = datetime.now(timezone.utc)
        minutes = _lt_minutes(w)
        ends = (now + timedelta(minutes=minutes)).isoformat(timespec="seconds") if minutes else None
        with db.conn() as c:
            c.execute("DELETE FROM lt_entries WHERE chat_id=?", (chat,))
            c.execute("INSERT OR REPLACE INTO lt_sessions(chat_id,active,winners_count,ends_at,include_admins,created_at) "
                      "VALUES(?,1,?,?,?,?)", (chat, w["winners"], ends, w["admins"], now.isoformat(timespec="seconds")))
        await cq.message.edit_text(
            f"{pe(LT_EMO['started'],'🎉')} <b>لاتاری شروع شد</b>\n"
            f"{pe(LT_EMO['per_msg'],'💬')} <b>هر پیام = 1 شانس</b>\n"
            f"{pe(LT_EMO['wait'],'⏳')} <b>منتظر چی هستید؟ شروع کنید!</b>\n\n"
            f"<blockquote>{pe(LT_EMO['winners'],'🏆')} <b>برنده: {w['winners']} نفر</b>\n"
            f"{pe(LT_EMO['duration'],'⏱')} <b>{_lt_duration_text(w)}</b></blockquote>",
            parse_mode="HTML")
        await cq.answer(); return
    await cq.message.edit_reply_markup(reply_markup=lt_settings_markup(chat))
    await cq.answer()


def lt_group_message(m: Message) -> bool:
    """Filter: a running lottery counts this message (non-command, non-bot text)."""
    return bool(m.chat.type in ("group", "supergroup") and m.from_user and not m.from_user.is_bot
                and not (m.text or "").startswith("/") and lt_active(m.chat.id))


async def lt_count(m: Message):
    sess = lt_active(m.chat.id)
    if not sess:
        return
    if not sess["include_admins"] and await is_admin(m.bot, m.chat.id, m.from_user.id):
        return
    name = m.from_user.first_name or (("@" + m.from_user.username) if m.from_user.username else "کاربر")
    with db.conn() as c:
        row = c.execute("SELECT blocked FROM lt_entries WHERE chat_id=? AND user_id=?", (m.chat.id, m.from_user.id)).fetchone()
        if row and row["blocked"]:
            return
        c.execute("INSERT INTO lt_entries(chat_id,user_id,name,tickets,blocked,last_msg_id) VALUES(?,?,?,1,0,?) "
                  "ON CONFLICT(chat_id,user_id) DO UPDATE SET tickets=tickets+1, name=excluded.name, last_msg_id=excluded.last_msg_id",
                  (m.chat.id, m.from_user.id, name, m.message_id))


async def cmd_kick_lottery(m: Message):
    if not await is_admin(m.bot, m.chat.id, m.from_user.id):
        return
    if not lt_active(m.chat.id) or not m.reply_to_message or not m.reply_to_message.from_user:
        return
    target = m.reply_to_message.from_user
    with db.conn() as c:
        c.execute("INSERT INTO lt_entries(chat_id,user_id,name,tickets,blocked) VALUES(?,?,?,0,1) "
                  "ON CONFLICT(chat_id,user_id) DO UPDATE SET tickets=0, blocked=1",
                  (m.chat.id, target.id, target.first_name or ""))
    await m.reply(f"{pe(LT_EMO['kicked'],'🚫')} <b>کاربر از لاتاری حذف شد.</b>", parse_mode="HTML")


async def finish_lottery(bot, chat_id):
    sess = lt_active(chat_id)
    if not sess:
        return
    with db.conn() as c:
        c.execute("UPDATE lt_sessions SET active=0 WHERE chat_id=?", (chat_id,))
        pool = [dict(r) for r in c.execute(
            "SELECT user_id, name, tickets, last_msg_id FROM lt_entries WHERE chat_id=? AND blocked=0 AND tickets>0", (chat_id,))]
    chosen = []
    pool_w = list(pool)
    for _ in range(min(sess["winners_count"], len(pool_w))):
        total = sum(p["tickets"] for p in pool_w)
        r = random.uniform(0, total)
        acc = 0
        for i, p in enumerate(pool_w):
            acc += p["tickets"]
            if r <= acc:
                chosen.append(pool_w.pop(i))
                break
    with db.conn() as c:
        for w in chosen:
            c.execute("INSERT INTO lt_winners(chat_id,user_id,name,msg_id,created_at) VALUES(?,?,?,?,?)",
                      (chat_id, w["user_id"], w["name"], w["last_msg_id"], datetime.now(timezone.utc).isoformat(timespec="seconds")))
    text = f"{pe(LT_EMO['ended'],'🏁')} <b>لاتاری به پایان رسید</b>"
    if chosen:
        lines = [winner_line(i, w["name"], w["user_id"], chat_id, w["last_msg_id"]) for i, w in enumerate(chosen, start=1)]
        text += f"\n\n<blockquote>{pe(LT_EMO['list'],'📋')} <b>لیست برندگان</b>\n" + "\n".join(lines) + "</blockquote>"
    else:
        text += "\n\n<blockquote>کسی در این لاتاری برنده نشد.</blockquote>"
    await bot.send_message(chat_id, text, parse_mode="HTML")


async def lottery_watchdog(bot):
    while True:
        try:
            with db.conn() as c:
                rows = [dict(r) for r in c.execute("SELECT chat_id, ends_at FROM lt_sessions WHERE active=1 AND ends_at IS NOT NULL")]
            now = datetime.now(timezone.utc)
            for r in rows:
                if datetime.fromisoformat(r["ends_at"]) <= now:
                    await finish_lottery(bot, r["chat_id"])
        except Exception:
            log.exception("lottery watchdog tick failed")
        await asyncio.sleep(20)


def start_lottery_watchdog(bot):
    return asyncio.create_task(lottery_watchdog(bot))


# ---------------- welcome when the bot is added to a group ----------------
WELCOME_GROUP_EMOJI = "5821017653564675773"


async def send_group_welcome(bot, chat_id):
    await bot.send_message(
        chat_id,
        f'<tg-emoji emoji-id="{WELCOME_GROUP_EMOJI}">🎮</tg-emoji> <b>سلام! من بوستلی‌ام.</b>\n'
        "برای شروع بازی و لاتاری، ادمین‌ها می‌تونن /game یا /lottery بزنن.",
        parse_mode="HTML")


async def on_bot_added(upd: ChatMemberUpdated):
    me = await upd.bot.get_me()
    if upd.new_chat_member.user.id != me.id:
        return
    if upd.new_chat_member.status not in ("member", "administrator"):
        return
    if upd.chat.type not in ("group", "supergroup"):
        return
    await send_group_welcome(upd.bot, upd.chat.id)


# ---------------- registration ----------------
def CMD_RE(name):
    """Matches /name, /name@bot and '/name @bot' (space before the mention)."""
    return rf"^/{name}(?:@\w+)?(?:\s+@\w+)?\s*$"


def _debug_group_update(obj) -> bool:
    """Debug only: logs every group message/membership change the bot receives.
    Always returns False, so it never handles or blocks anything."""
    try:
        chat = obj.chat
        if chat.type in ("group", "supergroup"):
            text = getattr(obj, "text", None) or ""
            log.info("group update chat=%s title=%r type=%s text=%r", chat.id, chat.title, chat.type, text[:60])
    except Exception:
        pass
    return False


def register(dp):
    """Call once from bot.py, BEFORE the catch-all fallback handler, so dice and
    /game messages are seen by these handlers first."""
    group = F.chat.type.in_({"group", "supergroup"})
    dp.message.register(lambda m: None, _debug_group_update)
    dp.my_chat_member.register(on_bot_added)
    dp.message.register(cmd_game, F.text.regexp(CMD_RE("game")), group)
    dp.message.register(cmd_end, F.text.regexp(CMD_RE("end")), group)
    dp.message.register(on_dice, F.dice, group)
    dp.message.register(cmd_lottery, F.text.regexp(CMD_RE("lottery")), group)
    dp.message.register(cmd_kick_lottery, F.text.regexp(CMD_RE("kick")), group)
    dp.callback_query.register(cb_lt, F.data.startswith("lt:"))
    dp.message.register(lt_count, lt_group_message)
    dp.callback_query.register(cb_pick_kind, F.data.startswith("gm:k:"))
    dp.callback_query.register(cb_number, F.data.startswith("gm:n:"))
    dp.callback_query.register(cb_choice_target, F.data.startswith("gm:t:"))
    dp.callback_query.register(cb_go, F.data == "gm:go")
    dp.callback_query.register(cb_back, F.data == "gm:back")
    dp.callback_query.register(cb_adv, F.data == "gm:adv")
    dp.callback_query.register(cb_adv_change, F.data.regexp(r"^gm:(mode|tries|dur|tg|wl):"))
    dp.callback_query.register(cb_noop, F.data == "gm:noop")
