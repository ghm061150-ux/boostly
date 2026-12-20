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
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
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
# winner messages: (plain fallback emoji, text, premium id) -- the 10 random lines
WINNER_MSGS = [
    ("🏆", "تبریک {name}! مقدار رو درست آوردی.", "5461151367559141950"),
    ("🎉", "{name} دمت گرم! این بار شانس با تو بود.", "5819193894486679525"),
    ("🔥", "{name} عالی بود! برنده‌ی این دور تویی.", "5217822164362739968"),
    ("👑", "{name} شاه این دور شدی!", "5418238674267556907"),
    ("⭐", "{name} کارت درست بود، برنده شدی!", "5983534912488082920"),
    ("🚀", "{name} سریع‌ترین دست این گروه بودی!", "6006061397480315684"),
    ("💎", "{name} درخشیدی! برنده‌ای.", "5350460637182993292"),
    ("🎯", "{name} دقیقاً همون چیزی که می‌خواستیم رو آوردی!", "5884500392640780142"),
    ("🥇", "{name} برنده‌ی این بازی شد، ماشاءالله!", "5258040062028822951"),
    ("🍀", "{name} خوش‌شانس بودی، تبریک!", "5395325195542078574"),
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
def init_games_db():
    with db.conn() as c:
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


def _add_winner(chat_id, user_id, name):
    with db.conn() as c:
        c.execute("INSERT INTO gm_winners(chat_id,user_id,name,created_at) VALUES(?,?,?,?)",
                  (chat_id, user_id, name, datetime.now(timezone.utc).isoformat(timespec="seconds")))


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


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def is_admin(bot, chat_id, user_id):
    try:
        m = await bot.get_chat_member(chat_id, user_id)
        return m.status in ("administrator", "creator")
    except Exception:
        return False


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
        return f"{GAME_KIND[kind]} عدد {target}"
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
    lines = [f"{pe('start','🚀')} <b>بازی شروع شد!</b>", "",
             f"{ikon} <b>برنده:</b> {esc(target_label(kind, target))}"]
    if s["mode"] == "one":
        lines.append(f"{pe('mode_one','👤')} <b>حالت:</b> فقط اولین نفر")
    if s["tries"]:
        lines.append(f"{pe('tries','🔁')} <b>هر کاربر:</b> {s['tries']} بار")
    if s["winners_limit"] and s["mode"] != "one":
        lines.append(f"🥇 <b>تعداد برنده:</b> {s['winners_limit']}")
    if s["duration_min"]:
        lines.append(f"{pe('duration','⏱')} <b>مدت:</b> {s['duration_min']} دقیقه")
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
    _add_winner(m.chat.id, m.from_user.id, name)
    if s["notify_win"]:
        fb, text, eid = random.choice(WINNER_MSGS)
        line = text.format(name=esc(name)).replace(fb, f'<tg-emoji emoji-id="{eid}">{fb}</tg-emoji>', 1)
        await m.reply(line, parse_mode="HTML")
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
        return
    sess = get_session(m.chat.id)
    if not sess:
        await m.reply("بازی فعالی نیست."); return
    end_session(m.chat.id)
    await finish_round(m.bot, m.chat.id)


async def finish_round(bot, chat_id):
    s = get_settings(chat_id)
    if s["notify_end"]:
        await bot.send_message(chat_id, f"{pe('end','🏁')} <b>بازی تموم شد.</b>", parse_mode="HTML")
    if s["show_list"]:
        ws = winners(chat_id)
        if ws:
            lines = [f"{i}. {esc(w['name'])}" for i, w in enumerate(ws, start=1)]
            await bot.send_message(chat_id, f"{pe('list','📄')} <b>برنده‌های این بازی</b>\n" + "\n".join(lines),
                                   parse_mode="HTML")
        else:
            await bot.send_message(chat_id, "کسی برنده نشد.")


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


# ---------------- registration ----------------
def register(dp):
    """Call once from bot.py, BEFORE the catch-all fallback handler, so dice and
    /game messages are seen by these handlers first."""
    group = F.chat.type.in_({"group", "supergroup"})
    dp.message.register(cmd_game, Command("game"), group)
    dp.message.register(cmd_end, Command("end"), group)
    dp.message.register(on_dice, F.dice, group)
    dp.callback_query.register(cb_pick_kind, F.data.startswith("gm:k:"))
    dp.callback_query.register(cb_number, F.data.startswith("gm:n:"))
    dp.callback_query.register(cb_choice_target, F.data.startswith("gm:t:"))
    dp.callback_query.register(cb_go, F.data == "gm:go")
    dp.callback_query.register(cb_back, F.data == "gm:back")
    dp.callback_query.register(cb_adv, F.data == "gm:adv")
    dp.callback_query.register(cb_adv_change, F.data.regexp(r"^gm:(mode|tries|dur|tg|wl):"))
    dp.callback_query.register(cb_noop, F.data == "gm:noop")
