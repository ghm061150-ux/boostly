"""Database layer for the Giveaway feature (Mini App + bot).

Shares the same SQLite file as db.py (db.conn()/db.DB_PATH) but keeps its
own schema in separate tables, so it can be developed/rolled back
independently of the rest of the shop bot.
"""
import json, uuid, secrets
import db

PAY_BOT = "bot"
PAY_ORG = "org"
CAT_GIFTS, CAT_STARS, CAT_PREM, CAT_NFT, CAT_GRAM, CAT_TGI, CAT_OTHER = (
    "gifts", "stars", "prem", "nft", "gram", "tgi", "oth")

STATUS_AWAITING_PAYMENT = "awaiting_payment"   # bot-paid, waiting for Stars/GRAM to arrive
STATUS_PENDING = "pending"                      # awaiting management-group approval
STATUS_ACTIVE = "active"
STATUS_PAUSED = "paused"
STATUS_REJECTED = "rejected"
STATUS_BANNED = "banned"
STATUS_ENDED = "ended"
STATUS_SCHEDULED = "scheduled"  # approved/paid, waiting for its own starts_at before going active


def init_db():
    with db.conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS giveaways(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          public_id TEXT UNIQUE NOT NULL,
          owner_id INTEGER NOT NULL,
          title TEXT NOT NULL,
          prize_text TEXT NOT NULL,
          category TEXT NOT NULL DEFAULT '',
          pay_mode TEXT NOT NULL DEFAULT 'org',
          winners_count INTEGER NOT NULL DEFAULT 1,
          distribution TEXT NOT NULL DEFAULT 'rand',  -- rand | first | ref
          capacity INTEGER,                            -- NULL = unlimited
          requires_premium INTEGER NOT NULL DEFAULT 0,
          requires_boost_channel TEXT DEFAULT '',
          requires_boost_count INTEGER NOT NULL DEFAULT 0,
          captcha_enabled INTEGER NOT NULL DEFAULT 0,
          banner_text TEXT DEFAULT '',
          banner_file_id TEXT DEFAULT '',
          amount_due REAL NOT NULL DEFAULT 0,          -- Stars or GRAM owed (pay_mode=bot)
          pay_asset TEXT DEFAULT '',                   -- 'stars' | 'gram' | ''
          pay_memo TEXT DEFAULT '',
          status TEXT NOT NULL DEFAULT 'pending',
          ends_at TEXT NOT NULL,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          ban_reason TEXT DEFAULT ''
        );
        """)
        # Migrations for columns added after the table already existed in
        # production -- CREATE TABLE IF NOT EXISTS above won't add these to
        # an existing table, so check/alter explicitly, once, safely.
        for r in c.execute("SELECT id, channel FROM giveaway_channels").fetchall():
            fixed = norm_channel(r["channel"])
            if fixed and fixed != r["channel"]:
                c.execute("UPDATE giveaway_channels SET channel=? WHERE id=?", (fixed, r["id"]))
        cols = {r["name"] for r in c.execute("PRAGMA table_info(giveaways)")}
        if "starts_at" not in cols:
            c.execute("ALTER TABLE giveaways ADD COLUMN starts_at TEXT")
        if "legacy" not in cols:
            c.execute("ALTER TABLE giveaways ADD COLUMN legacy INTEGER NOT NULL DEFAULT 0")
        if "prize_groups" not in cols:
            c.execute("ALTER TABLE giveaways ADD COLUMN prize_groups TEXT DEFAULT ''")
        if "channels_posted" not in cols:
            c.execute("ALTER TABLE giveaways ADD COLUMN channels_posted INTEGER NOT NULL DEFAULT 0")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS giveaway_channels(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          giveaway_id INTEGER NOT NULL REFERENCES giveaways(id) ON DELETE CASCADE,
          channel TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS giveaway_ranks(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          giveaway_id INTEGER NOT NULL REFERENCES giveaways(id) ON DELETE CASCADE,
          rank INTEGER NOT NULL,
          prize_text TEXT NOT NULL,
          UNIQUE(giveaway_id, rank)
        );
        CREATE TABLE IF NOT EXISTS giveaway_entries(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          giveaway_id INTEGER NOT NULL REFERENCES giveaways(id) ON DELETE CASCADE,
          user_id INTEGER NOT NULL,
          username TEXT DEFAULT '',
          first_name TEXT DEFAULT '',
          ref_code TEXT UNIQUE,
          invited_by INTEGER,                          -- another entry's user_id, if via referral
          extra_chances INTEGER NOT NULL DEFAULT 0,     -- admin-granted, 0..100
          joined_at TEXT NOT NULL,
          UNIQUE(giveaway_id, user_id)
        );
        CREATE TABLE IF NOT EXISTS giveaway_winners(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          giveaway_id INTEGER NOT NULL REFERENCES giveaways(id) ON DELETE CASCADE,
          user_id INTEGER NOT NULL,
          rank INTEGER NOT NULL,
          prize_text TEXT NOT NULL,
          claim_status TEXT NOT NULL DEFAULT 'ready',   -- ready | requested | paid
          claim_dest TEXT DEFAULT '',
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS giveaway_flags(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          giveaway_id INTEGER NOT NULL REFERENCES giveaways(id) ON DELETE CASCADE,
          reporter_id INTEGER NOT NULL,
          reason TEXT NOT NULL,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS giveaway_payment_requests(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          giveaway_id INTEGER NOT NULL REFERENCES giveaways(id) ON DELETE CASCADE,
          asset TEXT NOT NULL,                          -- 'stars' | 'gram'
          amount REAL NOT NULL,
          memo TEXT DEFAULT '',
          sender_hint TEXT DEFAULT '',                  -- expected payer's @username/id if known
          status TEXT NOT NULL DEFAULT 'waiting',        -- waiting | matched | expired
          matched_tx TEXT DEFAULT '',
          created_at TEXT NOT NULL,
          matched_at TEXT
        );
        CREATE TABLE IF NOT EXISTS giveaway_rates(
          key TEXT PRIMARY KEY, value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS user_prefs(
          user_id INTEGER PRIMARY KEY, lang TEXT DEFAULT '', theme TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS giveaway_drafts(
          draft_id TEXT PRIMARY KEY,
          owner_id INTEGER NOT NULL,
          banner_text TEXT DEFAULT '',
          banner_file_id TEXT DEFAULT '',
          created_at TEXT NOT NULL
        );
        """)


def norm_channel(raw):
    """Turns whatever the admin pasted (@name, name, t.me/name, https://t.me/name/)
    into '@name'. Returns None for private invite links (+xxxx), which the bot
    can't check membership for."""
    s = (raw or "").strip()
    for p in ("https://", "http://"):
        if s.lower().startswith(p): s = s[len(p):]
    for p in ("www.", "telegram.me/", "telegram.dog/", "t.me/"):
        if s.lower().startswith(p): s = s[len(p):]
    if s.lower().startswith("t.me/"): s = s[5:]
    s = s.split("?")[0].strip("/")
    if not s or s.startswith("+") or s.startswith("joinchat"):
        return None
    if s.lstrip("-").isdigit():
        return s
    return s if s.startswith("@") else "@" + s


def mark_legacy_once():
    """Everything that existed before this release is 'legacy': the scheduler
    never auto-ends, announces or posts anything for those rows."""
    with db.conn() as c:
        done = c.execute("SELECT value FROM giveaway_rates WHERE key='legacy_marked'").fetchone()
        if done:
            return
        c.execute("UPDATE giveaways SET legacy=1")
        c.execute("INSERT INTO giveaway_rates(key,value) VALUES('legacy_marked','1')")


def new_public_id():
    return uuid.uuid4().hex[:12]


def new_ref_code(giveaway_public_id, user_id):
    return f"{giveaway_public_id}_{user_id}_{secrets.token_hex(3)}"


# ---------- rates (edited from the admin panel, both Mini App and bot) ----------

DEFAULT_RATES = {
    "gram_per_100_stars": "1.1",
    "prem_3m_gram": "12", "prem_6m_gram": "16", "prem_12m_gram": "28",
    "gifts_json": json.dumps([{"n": "Teddy", "s": 15, "cfg": ""}, {"n": "Heart", "s": 15, "cfg": ""},
                               {"n": "Rose", "s": 25, "cfg": ""}, {"n": "Cake", "s": 50, "cfg": ""}]),
    "gram_wallet": "", "stars_bank_username": "",
}


def rate(key):
    with db.conn() as c:
        row = c.execute("SELECT value FROM giveaway_rates WHERE key=?", (key,)).fetchone()
    return row["value"] if row else DEFAULT_RATES.get(key, "")


def set_rate(key, value):
    with db.conn() as c:
        c.execute("INSERT INTO giveaway_rates(key,value) VALUES(?,?) "
                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


def all_rates():
    return {k: rate(k) for k in DEFAULT_RATES}


# ---------- giveaways ----------

def create_giveaway(owner_id, title, prize_text, category, pay_mode, winners_count,
                     ends_at, channels, distribution="rand", capacity=None,
                     requires_premium=False, requires_boost_channel="", requires_boost_count=0,
                     captcha_enabled=False, banner_text="", banner_file_id="",
                     amount_due=0.0, pay_asset="", ranks=None, starts_at=None, prize_groups=None):
    pid = new_public_id()
    gated = False
    memo = ""
    if pay_mode == PAY_BOT and amount_due > 0:
        status = STATUS_AWAITING_PAYMENT; gated = True
        memo = f"GW{pid.upper()}"
    elif pay_mode == PAY_BOT:
        status = STATUS_PENDING; gated = True
    else:
        status = STATUS_ACTIVE
    if not gated:
        # org-paid, nothing to wait on except (maybe) its own scheduled start time
        status = STATUS_SCHEDULED if (starts_at and starts_at > db.now()) else STATUS_ACTIVE
    now = db.now()
    with db.conn() as c:
        cur = c.execute(
            "INSERT INTO giveaways(public_id,owner_id,title,prize_text,category,pay_mode,"
            "winners_count,distribution,capacity,requires_premium,requires_boost_channel,"
            "requires_boost_count,captcha_enabled,banner_text,banner_file_id,amount_due,"
            "pay_asset,pay_memo,status,ends_at,starts_at,created_at,updated_at,prize_groups) VALUES "
            "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, owner_id, title, prize_text, category, pay_mode, winners_count,
             distribution, capacity, int(requires_premium), requires_boost_channel,
             requires_boost_count, int(captcha_enabled), banner_text, banner_file_id,
             amount_due, pay_asset, memo, status, ends_at, starts_at, now, now,
             json.dumps(prize_groups or [])))
        gid = cur.lastrowid
        for ch in channels or []:
            c.execute("INSERT INTO giveaway_channels(giveaway_id,channel) VALUES(?,?)", (gid, ch))
        for r in (ranks or []):
            if r.get("prize"):
                c.execute("INSERT INTO giveaway_ranks(giveaway_id,rank,prize_text) VALUES(?,?,?)",
                          (gid, r["rank"], r["prize"]))
        if status == STATUS_AWAITING_PAYMENT:
            c.execute("INSERT INTO giveaway_payment_requests(giveaway_id,asset,amount,memo,"
                      "status,created_at) VALUES(?,?,?,?,?,?)",
                      (gid, pay_asset, amount_due, memo, "waiting", now))
    return gid, pid, memo


def get_giveaway(gid=None, public_id=None):
    with db.conn() as c:
        row = c.execute(
            "SELECT * FROM giveaways WHERE id=? OR public_id=?",
            (gid or -1, public_id or "")).fetchone()
        if not row:
            return None
        g = dict(row)
        g["channels"] = [r["channel"] for r in c.execute(
            "SELECT channel FROM giveaway_channels WHERE giveaway_id=?", (g["id"],))]
        g["ranks"] = [dict(r) for r in c.execute(
            "SELECT rank, prize_text FROM giveaway_ranks WHERE giveaway_id=? ORDER BY rank",
            (g["id"],))]
        g["entries_count"] = c.execute(
            "SELECT COUNT(*) n FROM giveaway_entries WHERE giveaway_id=?", (g["id"],)).fetchone()["n"]
        g["flags_count"] = c.execute(
            "SELECT COUNT(*) n FROM giveaway_flags WHERE giveaway_id=?", (g["id"],)).fetchone()["n"]
        return g


def list_giveaways(status=None, owner_id=None, limit=200):
    q = ("SELECT g.*, (SELECT COUNT(*) FROM giveaway_entries e WHERE e.giveaway_id=g.id) AS entries_count, "
         "(SELECT COUNT(*) FROM giveaway_flags f WHERE f.giveaway_id=g.id) AS flags_count FROM giveaways g")
    where, args = [], []
    if status:
        where.append("g.status=?"); args.append(status)
    if owner_id:
        where.append("g.owner_id=?"); args.append(owner_id)
    if where:
        q += " WHERE " + " AND ".join(where)
    q += " ORDER BY g.id DESC LIMIT ?"; args.append(limit)
    with db.conn() as c:
        return [dict(r) for r in c.execute(q, args)]


def set_status(gid, status, ban_reason=""):
    with db.conn() as c:
        c.execute("UPDATE giveaways SET status=?,ban_reason=?,updated_at=? WHERE id=?",
                  (status, ban_reason, db.now(), gid))


def ban_owner_giveaways(owner_id, reason):
    with db.conn() as c:
        c.execute("UPDATE giveaways SET status=?,ban_reason=?,updated_at=? WHERE owner_id=? "
                  "AND status NOT IN ('ended','rejected')",
                  (STATUS_BANNED, reason, db.now(), owner_id))


def update_fields(gid, **fields):
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    with db.conn() as c:
        c.execute(f"UPDATE giveaways SET {cols}, updated_at=? WHERE id=?",
                  (*fields.values(), db.now(), gid))


def dismiss_flags(gid):
    with db.conn() as c:
        c.execute("DELETE FROM giveaway_flags WHERE giveaway_id=?", (gid,))


def add_flag(gid, reporter_id, reason):
    with db.conn() as c:
        c.execute("INSERT INTO giveaway_flags(giveaway_id,reporter_id,reason,created_at) "
                  "VALUES(?,?,?,?)", (gid, reporter_id, reason, db.now()))


# ---------- entries / chances ----------

def join(gid, user, ref_code_used=None):
    g = get_giveaway(gid=gid)
    if not g or g["status"] != STATUS_ACTIVE:
        return None, "not_active"
    if g["capacity"] and g["entries_count"] >= g["capacity"]:
        return None, "full"
    inviter = None
    if ref_code_used:
        ref = str(ref_code_used).strip()
        with db.conn() as c:
            # The deep link carries the INVITER's user id (drawref_<pid>_<uid>), not a
            # ref_code, so look them up by user id. Must already be in this giveaway,
            # and can't be yourself.
            if ref.lstrip("-").isdigit() and int(ref) != user.id:
                row = c.execute("SELECT user_id FROM giveaway_entries WHERE user_id=? AND giveaway_id=?",
                                 (int(ref), gid)).fetchone()
            else:
                row = c.execute("SELECT user_id FROM giveaway_entries WHERE ref_code=? AND giveaway_id=?",
                                 (ref, gid)).fetchone()
            if row and row["user_id"] != user.id:
                inviter = row["user_id"]
    pid = g["public_id"]
    code = new_ref_code(pid, user.id)
    with db.conn() as c:
        try:
            c.execute(
                "INSERT INTO giveaway_entries(giveaway_id,user_id,username,first_name,"
                "ref_code,invited_by,joined_at) VALUES(?,?,?,?,?,?,?)",
                (gid, user.id, getattr(user, "username", "") or "",
                 getattr(user, "first_name", "") or "", code, inviter, db.now()))
        except Exception:
            return None, "already_joined"
    return code, None


def cancel_join(gid, user_id):
    with db.conn() as c:
        c.execute("DELETE FROM giveaway_entries WHERE giveaway_id=? AND user_id=?", (gid, user_id))


def my_entry(gid, user_id):
    with db.conn() as c:
        row = c.execute("SELECT * FROM giveaway_entries WHERE giveaway_id=? AND user_id=?",
                         (gid, user_id)).fetchone()
        return dict(row) if row else None


def list_entries(gid, search="", limit=500):
    q = "SELECT * FROM giveaway_entries WHERE giveaway_id=?"
    args = [gid]
    if search:
        q += " AND (username LIKE ? OR first_name LIKE ? OR CAST(user_id AS TEXT) LIKE ?)"
        like = f"%{search}%"; args += [like, like, like]
    q += " ORDER BY joined_at LIMIT ?"; args.append(limit)
    with db.conn() as c:
        return [dict(r) for r in c.execute(q, args)]


def set_extra_chances(gid, user_id, extra):
    extra = max(0, min(100, int(extra)))
    with db.conn() as c:
        c.execute("UPDATE giveaway_entries SET extra_chances=? WHERE giveaway_id=? AND user_id=?",
                  (extra, gid, user_id))
    return extra


def referral_counts(gid):
    """user_id -> number of valid referred entries, for distribution='ref'."""
    with db.conn() as c:
        rows = c.execute(
            "SELECT invited_by, COUNT(*) n FROM giveaway_entries "
            "WHERE giveaway_id=? AND invited_by IS NOT NULL GROUP BY invited_by", (gid,))
        return {r["invited_by"]: r["n"] for r in rows}


# ---------- draw / winners ----------

def draw_winners(gid):
    import random as _r
    g = get_giveaway(gid=gid)
    entries = list_entries(gid)
    if not entries:
        return []
    groups = json.loads(g.get("prize_groups") or "[]")
    if groups:
        counts = referral_counts(gid)
        chosen, out, rank = set(), [], 1
        with db.conn() as c:
            for grp in groups:
                pool = [e for e in entries if e["user_id"] not in chosen]
                if grp["method"] == "first":
                    pool.sort(key=lambda e: e["joined_at"])
                    picked = pool[:grp["count"]]
                elif grp["method"] == "ref":
                    pool.sort(key=lambda e: (-counts.get(e["user_id"], 0), e["joined_at"]))
                    picked = pool[:grp["count"]]
                else:
                    tickets = []
                    for e in pool:
                        tickets += [e] * (1 + e["extra_chances"])
                    _r.shuffle(tickets)
                    picked, seen = [], set()
                    for e in tickets:
                        if e["user_id"] not in seen:
                            seen.add(e["user_id"]); picked.append(e)
                        if len(picked) >= grp["count"]: break
                for e in picked:
                    chosen.add(e["user_id"])
                    c.execute("INSERT INTO giveaway_winners(giveaway_id,user_id,rank,prize_text,created_at) VALUES(?,?,?,?,?)",
                              (gid, e["user_id"], rank, grp["prize"], db.now()))
                    out.append({"user_id": e["user_id"], "rank": rank, "prize": grp["prize"]})
                    rank += 1
        set_status(gid, STATUS_ENDED)
        return out
    n = g["winners_count"]
    if g["distribution"] == "first":
        picked = sorted(entries, key=lambda e: e["joined_at"])[:n]
    elif g["distribution"] == "ref":
        counts = referral_counts(gid)
        picked = sorted(entries, key=lambda e: counts.get(e["user_id"], 0), reverse=True)[:n]
    else:
        pool = []
        for e in entries:
            pool += [e] * (1 + e["extra_chances"])
        _r.shuffle(pool)
        seen, picked = set(), []
        for e in pool:
            if e["user_id"] not in seen:
                seen.add(e["user_id"]); picked.append(e)
            if len(picked) >= n:
                break
    ranks = {r["rank"]: r["prize_text"] for r in g["ranks"]}
    out = []
    with db.conn() as c:
        for i, e in enumerate(picked, start=1):
            prize = ranks.get(i, g["prize_text"])
            c.execute("INSERT INTO giveaway_winners(giveaway_id,user_id,rank,prize_text,created_at) "
                      "VALUES(?,?,?,?,?)", (gid, e["user_id"], i, prize, db.now()))
            out.append({"user_id": e["user_id"], "rank": i, "prize": prize})
    set_status(gid, STATUS_ENDED)
    return out


def winners_of(gid):
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM giveaway_winners WHERE giveaway_id=? ORDER BY rank", (gid,))]


def my_wins(user_id):
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT w.*, g.title, g.public_id FROM giveaway_winners w "
            "JOIN giveaways g ON g.id=w.giveaway_id WHERE w.user_id=? ORDER BY w.id DESC",
            (user_id,))]


def user_joined_count(user_id):
    with db.conn() as c:
        return c.execute("SELECT COUNT(*) n FROM giveaway_entries WHERE user_id=?", (user_id,)).fetchone()["n"]


def global_top_referrers(limit=10):
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT e.invited_by AS user_id, COUNT(*) AS n, MAX(u.username) AS username, MAX(u.first_name) AS first_name "
            "FROM giveaway_entries e LEFT JOIN giveaway_entries u ON u.user_id=e.invited_by "
            "WHERE e.invited_by IS NOT NULL GROUP BY e.invited_by ORDER BY n DESC LIMIT ?", (limit,))]


def my_tickets(user_id):
    with db.conn() as c:
        rows = c.execute(
            "SELECT e.extra_chances FROM giveaway_entries e JOIN giveaways g ON g.id=e.giveaway_id "
            "WHERE e.user_id=? AND g.status=?", (user_id, STATUS_ACTIVE)).fetchall()
    return sum(1 + r["extra_chances"] for r in rows)


def platform_stats():
    with db.conn() as c:
        return {
            "active": c.execute("SELECT COUNT(*) n FROM giveaways WHERE status=?", (STATUS_ACTIVE,)).fetchone()["n"],
            "total": c.execute("SELECT COUNT(*) n FROM giveaways").fetchone()["n"],
            "entries": c.execute("SELECT COUNT(*) n FROM giveaway_entries").fetchone()["n"],
            "people": c.execute("SELECT COUNT(DISTINCT user_id) n FROM giveaway_entries").fetchone()["n"],
        }


def winner_by_id(winner_id):
    with db.conn() as c:
        row = c.execute("SELECT * FROM giveaway_winners WHERE id=?", (winner_id,)).fetchone()
        return dict(row) if row else None


def request_claim(winner_row_id, dest):
    with db.conn() as c:
        c.execute("UPDATE giveaway_winners SET claim_status='requested',claim_dest=? WHERE id=?",
                  (dest, winner_row_id))


def mark_paid(winner_row_id):
    with db.conn() as c:
        c.execute("UPDATE giveaway_winners SET claim_status='paid' WHERE id=?", (winner_row_id,))


# ---------- payment matching (used by stars_watch.py / gram_watch.py) ----------

def waiting_payment_requests(asset):
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM giveaway_payment_requests WHERE asset=? AND status='waiting'", (asset,))]


def set_user_pref(user_id, lang=None, theme=None):
    with db.conn() as c:
        c.execute("INSERT INTO user_prefs(user_id,lang,theme) VALUES(?,?,?) "
                  "ON CONFLICT(user_id) DO UPDATE SET "
                  "lang=COALESCE(excluded.lang, user_prefs.lang), "
                  "theme=COALESCE(excluded.theme, user_prefs.theme)",
                  (user_id, lang, theme))


def user_pref(user_id):
    with db.conn() as c:
        row = c.execute("SELECT lang, theme FROM user_prefs WHERE user_id=?", (user_id,)).fetchone()
        return dict(row) if row else {"lang": "", "theme": ""}


def get_or_create_draft(draft_id, owner_id):
    with db.conn() as c:
        row = c.execute("SELECT * FROM giveaway_drafts WHERE draft_id=?", (draft_id,)).fetchone()
        if row:
            return dict(row)
        c.execute("INSERT INTO giveaway_drafts(draft_id,owner_id,created_at) VALUES(?,?,?)",
                  (draft_id, owner_id, db.now()))
        return {"draft_id": draft_id, "owner_id": owner_id, "banner_text": "", "banner_file_id": ""}


def set_draft_banner_text(draft_id, text):
    with db.conn() as c:
        c.execute("UPDATE giveaway_drafts SET banner_text=? WHERE draft_id=?", (text, draft_id))


def set_draft_banner_photo(draft_id, file_id):
    with db.conn() as c:
        c.execute("UPDATE giveaway_drafts SET banner_file_id=? WHERE draft_id=?", (file_id, draft_id))


def get_draft(draft_id):
    with db.conn() as c:
        row = c.execute("SELECT * FROM giveaway_drafts WHERE draft_id=?", (draft_id,)).fetchone()
        return dict(row) if row else None


def match_payment(request_id, tx_ref):
    with db.conn() as c:
        row = c.execute("SELECT giveaway_id FROM giveaway_payment_requests WHERE id=?",
                         (request_id,)).fetchone()
        if not row:
            return None
        c.execute("UPDATE giveaway_payment_requests SET status='matched',matched_tx=?,"
                  "matched_at=? WHERE id=?", (tx_ref, db.now(), request_id))
        gid = row["giveaway_id"]
        # Never flip straight to ACTIVE here -- land on SCHEDULED and let
        # bot.py's giveaway_scheduler() (which has the live Bot instance,
        # unlike this module) post the banner and go active, immediately
        # if starts_at is already past, or whenever it arrives otherwise.
        c.execute("UPDATE giveaways SET status=?,updated_at=? WHERE id=? AND status=?",
                  (STATUS_SCHEDULED, db.now(), gid, STATUS_AWAITING_PAYMENT))
        return gid
