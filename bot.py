import asyncio, os, re, tempfile, html, json, logging, traceback, random, uuid
from decimal import Decimal, InvalidOperation
from urllib.parse import quote
import aiohttp
from datetime import datetime, timezone
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, FSInputFile, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, WebAppInfo
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
import db
import giveaways_db as gdb
from webapp import build_webapp, bot_is_channel_admin
import stars_watch
import gram_watch

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("boostly")
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
OWNER_ID = 8292338949
DEVELOPER_ID = 858897695
import jalali
import group_games
from datetime import timedelta as _timedelta, timezone as _timezone
TZ_IR = _timezone(_timedelta(hours=3, minutes=30))
GW_ADMIN_IDS = {OWNER_ID, DEVELOPER_ID}  # giveaway panel: strictly only these two, chat AND Mini App
def is_gw_admin(uid): return uid in GW_ADMIN_IDS
MANAGEMENT_GROUP_ID = -1003987452469
REPORT_GROUP_ID = -1004330961547
REQUIRED_ADMIN_ACCOUNT = "@Parsa_0102"
OWNER_NOTIFY_USERNAME = os.getenv("OWNER_NOTIFY_USERNAME", "@zigge").strip()
OWNER_NOTIFY_CHAT_ID = os.getenv("OWNER_NOTIFY_CHAT_ID", "").strip()
WEB_PORT = int(os.getenv("PORT", "8080"))
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")  # e.g. https://xxx.up.railway.app
MINIAPP_URL = os.getenv("MINIAPP_URL", "").strip().rstrip("/")
BOT_NAME = "Boostly Ads"
if not TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN is missing")

bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())

# Button icons use the custom emoji IDs supplied by the owner. ReplyKeyboard only.
ICONS = {
    "خانه": "5823442050934116771", "حساب کاربری": "5821179994738529951",
    "تنظیمات": "5821293029687825738", "راهنما": "5823513922916848442",
    "اطلاعات": "6006061397480315684", "اعلان‌ها": "6008070651900861977",
    "بازگشت": "4987769821769761823", "بستن": "4987991119959688124",
    "تأیید": "4990068230568543199", "هشدار": "4990298741463319592",
    "جستجو": "5823310053704208766", "بروزرسانی": "5823551254772586211",
    "خدمات تبلیغاتی": "5823539211684287784", "ثبت سفارش": "5823698361697440934",
    "تبلیغات": "5823338018236272848", "تبلیغ کانال": "5823392736119624565",
    "تبلیغات گروه": "5823310053704208766", "تبلیغات گیووای": "5823678145286382134",
    "سفارش‌های من": "4990298741463319592", "سفارش جدید": "4990075566372685240",
    "در انتظار پرداخت": "4990203285815166156", "در انتظار بررسی": "4987991119959688124",
    "تأیید شده": "4990533856563036953", "در حال انجام": "4988012783774729470",
    "تکمیل شده": "4987775237723522533", "لغو شده": "4990519099055408115",
    "رد شده": "6005892472121597245", "امور مالی": "6032888897082497570",
    "پرداخت": "6006061397480315684", "ارز دیجیتال": "6030704695759084316",
    "کیف پول": "6032818979309888002", "شبکه انتقال": "6008124493610885197",
    "تراکنش": "6007923248623263109", "ارسال رسید": "6007814255238192870",
    "پنل مدیریت": "5823338018236272848", "گزارشات": "5823442050934116771",
    "پشتیبان‌گیری": "5823430231184118947", "پشتیبانی": "5821179994738529951",
    "تیکت جدید": "5823551254772586211", "پیام": "5823551254772586211",
    "پیوست": "5823349206626079506", "ویژه": "5823392736119624565",
    "ثبت کانال": "4990226723451699964", "ادمین کردم": "4990226723451699964",
    "شارژ کیف پول": "6032818979309888002", "تاریخچه کیف پول": "6006061397480315684", "برداشت از کیف پول": "6032818979309888002", "تنظیمات ربات": "5821293029687825738",
    "درخواست‌های کانال": "5823513922916848442", "کانال‌های تأییدشده": "5823392736119624565",
    "همه سفارش‌ها": "4990298741463319592", "بررسی پرداخت‌ها": "6005892472121597245",
    "تیکت‌های پشتیبانی": "5821179994738529951", "مدیریت خدمات": "5821179994738529951",
    "روش‌های پرداخت": "6032818979309888002", "مدیریت کاربران": "5823678145286382134",
    "مدیریت مدیران": "4990036306076632013", "افزودن ادمین": "4990226723451699964",
    "حذف ادمین": "5823513922916848442", "افزودن خدمت": "5823338018236272848",
    "افزودن پکیج": "5823698361697440934", "منوی مدیریت": "5823442050934116771",
    "کمپین": "5823678145286382134", "وضعیت من": "5823612273372959359",
    "لیدربورد": "5823551254772586211", "مدیریت کمپین": "5821179994738529951",
    "مدیریت بونوس": "4990247536863216681", "ایجاد بونوس": "4990247536863216681", "فهرست بونوس‌ها": "6008124493610885197",
    "ایجاد کمپین": "5823539211684287784", "جوین اجباری": "5823442050934116771",
    "افزودن کانال اجباری": "5823513922916848442", "فهرست کمپین‌ها": "5823430231184118947",
    "اعلام نتایج کمپین": "5823664203822536260",
    "گیم": "5823698361697440934", "شروع بازی": "5775981206319402773",
    "پرتاب تاس": "5960608239623082921", "امتیاز": "5461151367559141950",
    "بدون امتیاز": "5821003407158154414", "امتیاز من": "5424767999515040992",
    "تنظیمات کیف پول": "5823698361697440934", "حداقل واریز": "5443127283898405358",
    "حداقل برداشت": "5445355530111437729", "محدودیت مبلغ": "4990184005706974101",
    "بازی دوباره": "5845943483382110702",
    # --- Giveaway feature (ReplyKeyboard entries only; inline buttons stay plain emoji) ---
    "گیووی‌ها": "6032937473162614352", "ساخت گیووی": "5775937998948404844",
    "گیووی‌های من": "5954175920506933873", "مدیریت گیووی": "5846008814129649022",
}

# Premium emoji ids used inline in giveaway message TEXT via custom_emoji(), not in ICONS/kb()
# (inline keyboard buttons can't carry a custom-emoji icon in the Bot API -- only
# ReplyKeyboardMarkup/KeyboardButton can, which is what ICONS above is for).
GW_EMOJI = {
    "join": "5778575233422200567", "status": "5942826671290715541",
    "cancel": "5877413297170419326", "member_ok": "5951665890079544884",
    "captcha": "5933905551770522490", "ticket": "5960608239623082921",
    "ref_link": "5891093751555694829", "time_left": "5796440171364749940",
    "won": "5994502837327892086", "lost": "5908808657700655253",
    "trophy": "5985481550580420813", "lock": "5872829476143894491",
    "premium_req": "5956148757899776734", "boost_req": "5843553939672274145",
    "owner": "5967411695453213733", "req_channel": "5771695636411847302",
    "capacity": "5942877472163892475", "participants": "5942877472163892475",
    "pending": "5877410604225924969", "approve": "5775937998948404844",
    "reject": "5877413297170419326", "ban": "5872829476143894491",
    "pause": "5879785854284599288", "resume": "5778202206922608769",
    "draw": "5933613451044720529", "add_chances": "5897850551156084824",
    "flags": "5877485980901971030", "transfer_channel": "5884343982816759327",
    "claim": "6032937473162614352", "paid": "5776219138917668486",
    "awaiting_payment": "5879501875341955281",
    # this round's additions (exact text each one belongs to is in cw_ask())
    "cw_title": "5886749847402319507", "cw_prize": "5823392736119624565",
    "cw_winners": "5424767999515040992", "cw_time": "5823347149336744703",
    "cw_empty": "5823393706782232983", "cw_ask_channel": "5823681194713158777",
    "cw_channel_note": "5776032707272252912", "cw_not_admin": "5823658946782564729",
    # round-3 list
    "top": "5979027086612892618", "table": "6039550820855319523",
    "now": "5283232785409005556", "pick_time": "5783078953308655968",
    "confirm_time": "5283131458540557072", "hour": "5974585609392492550",
    "month": "5974585609392492550", "banner_photo": "5855199992603480264",
    "saved": "5974089910036990990", "started": "5282806754718012568",
    "banner_sent": "5974166407699501213", "rank_prize": "6006047670764834362",
    "your_invites": "6001526766714227911", "captcha_label": "5976553640716930004",
    "congrats": "5823629217018942182", "ref_user": "5974048815789903111",
    "ref_entered": "5823229106455581222", "tickets_count": "5789844385793314484",
    "num_1": "5283176289409192195", "num_2": "5282962820944646897", "num_3": "5283069211579533301",
    "num_4": "5283045524834898854", "num_5": "5283215790223413909",
}
def ge(key, fallback=""):
    return custom_emoji(GW_EMOJI.get(key, ""), fallback)

def ibtn(text, style=None, icon=None, **kwargs):
    """InlineKeyboardButton with an optional color (Bot API 'style':
    primary/success/danger -- a real but very recent field; this degrades
    silently to a plain button if the installed aiogram/Bot API doesn't
    support it yet, instead of crashing the whole wizard over a color."""
    if style or icon:
        try:
            extra = {}
            if style: extra["style"] = style
            if icon: extra["icon_custom_emoji_id"] = icon
            return InlineKeyboardButton(text=text, **extra, **kwargs)
        except Exception:
            pass
        if style:
            try:
                return InlineKeyboardButton(text=text, style=style, **kwargs)
            except Exception:
                pass
    return InlineKeyboardButton(text=text, **kwargs)

BUTTON_STYLE = {
    "ثبت سفارش": "success", "ادمین کردم": "success", "تأیید": "success",
    "تأیید کانال": "success", "رد کانال": "danger", "لغو": "danger",
    "تبلیغات گروه": "primary", "تبلیغ کانال": "primary", "تبلیغات گیووای": "primary",
    "در حال انجام": "primary", "تکمیل شده": "success", "لغو شده": "danger",
}

def kb(rows):
    keyboard=[]
    for row in rows:
        buttons=[]
        for label in row:
            if isinstance(label, KeyboardButton):
                buttons.append(label); continue
            text=str(label)
            # Dynamic labels inherit icon from their leading semantic token.
            icon = ICONS.get(text)
            if not icon:
                for key, value in ICONS.items():
                    if text.startswith(key + " ") or text.startswith(key + " | "):
                        icon=value; break
            style=BUTTON_STYLE.get(text, "primary")
            kwargs={"text":text, "style":style}
            if icon: kwargs["icon_custom_emoji_id"]=icon
            buttons.append(KeyboardButton(**kwargs))
        keyboard.append(buttons)
    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True, is_persistent=True)

def esc(x): return html.escape(str(x if x is not None else ""))

def display_channel_link(link):
    link=str(link or "")
    if "t.me/+" in link or "joinchat/" in link:
        return link
    if link.startswith("https://t.me/") or link.startswith("http://t.me/"):
        return "@" + link.split("t.me/",1)[1].strip("/")
    return link

async def _send_rich_table_core(chat_id, title, headers, rows, reply_markup=None, fallback_text=None):
    """Send a native structured table using Telegram Bot API 10.1+ Rich Messages."""
    cells = [[{"text": str(h), "is_header": True, "align": "right"} for h in headers]]
    for row in rows:
        cells.append([{"text": str(value), "align": "right"} for value in row])
    rich_message = {
        "is_rtl": True,
        "blocks": [
            {"type": "heading", "text": str(title), "size": 2},
            {"type": "table", "cells": cells, "is_bordered": True, "is_striped": True, "is_compact": True}
        ]
    }
    payload = {"chat_id": chat_id, "rich_message": rich_message}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup.model_dump(exclude_none=True) if hasattr(reply_markup, "model_dump") else reply_markup
    try:
        timeout = aiohttp.ClientTimeout(total=25)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(f"https://api.telegram.org/bot{TOKEN}/sendRichMessage", json=payload) as response:
                data = await response.json(content_type=None)
        if not data.get("ok"):
            raise RuntimeError(data.get("description", "sendRichMessage failed"))
        return data.get("result")
    except Exception as exc:
        log.warning("Rich table failed; falling back to formatted text: %s", exc)
        if fallback_text is None:
            fallback_text = title + "\n" + " | ".join(headers) + "\n" + "\n".join(" | ".join(map(str, r)) for r in rows)
        return await bot.send_message(chat_id, f"<b>{esc(title)}</b>\n<pre>{esc(fallback_text)}</pre>", reply_markup=reply_markup)

async def send_rich_markdown(chat_id, markdown, reply_markup=None, fallback_html=None):
    """Send Bot API Rich Message markdown; fallback to classic HTML message."""
    payload = {"chat_id": chat_id, "rich_message": {"is_rtl": True, "markdown": markdown}}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup.model_dump(exclude_none=True) if hasattr(reply_markup, "model_dump") else reply_markup
    try:
        timeout = aiohttp.ClientTimeout(total=25)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(f"https://api.telegram.org/bot{TOKEN}/sendRichMessage", json=payload) as response:
                data = await response.json(content_type=None)
        if not data.get("ok"):
            raise RuntimeError(data.get("description", "sendRichMessage failed"))
        return data.get("result")
    except Exception as exc:
        log.warning("Rich markdown failed; falling back to sendMessage: %s", exc)
        return await bot.send_message(chat_id, fallback_html or esc(markdown), parse_mode="HTML", reply_markup=reply_markup)

async def send_wallet_balance_notice(user_id, amount, added=True):
    sign = "+" if added else "-"
    amount_text = f"{sign}{float(amount):g} TON"
    if added:
        body = (
            f"{custom_emoji('5823338018236272848', '💎')} "
            "با تشکر از اعتماد شما موجودی کیف پول با موفقیت افزایش یافت"
        )
    else:
        body = f"{custom_emoji('5823338018236272848', '💎')} موجودی کیف پول شما کسر شد."
    body += f"\n\n<b>{esc(amount_text)}</b> {custom_emoji('5872872125169146997', '💎')}"
    # Use classic HTML entities so Premium custom emoji IDs are preserved and
    # no literal HTML entities such as &#x20; leak into the visible message.
    return await bot.send_message(user_id, body, parse_mode="HTML")

def custom_emoji(emoji_id, fallback):
    # no id configured yet -> plain emoji, never an empty <tg-emoji> (Telegram rejects it)
    if not emoji_id:
        return fallback
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'

def random_premium_emoji(fallback="✨"):
    ids=list(dict.fromkeys(ICONS.values()))
    return custom_emoji(random.choice(ids),fallback) if ids else fallback

async def send_report(text):
    """Operational event reports go to the dedicated reporting group."""
    try:
        return await bot.send_message(REPORT_GROUP_ID, text, parse_mode="HTML", disable_web_page_preview=True)
    except Exception:
        log.exception("Cannot send event report to reporting group")
        return None

def user_mention(user_id, first_name="", username="", is_premium=False):
    label = first_name or ("@" + username if username else str(user_id))
    badge = " <b>TGP</b>" if is_premium else ""
    return f'<a href="tg://user?id={int(user_id)}">{esc(label)}</a>{badge}'

def tonkeeper_url(address, amount, memo):
    # Tonkeeper transfer link: amount is expressed in nanotons (1 TON = 1e9 nanotons).
    nanotons = int((Decimal(str(amount)) * Decimal("1000000000")).to_integral_value())
    return f"https://app.tonkeeper.com/transfer/{quote(str(address), safe='')}?amount={nanotons}&text={quote(str(memo), safe='')}"

def receipt_choice_keyboard(kind):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📎 ارسال تصویر رسید", callback_data=f"ba:receipt:photo:{kind}")],
        [InlineKeyboardButton(text="رسید ندارم", callback_data=f"ba:receipt:skip:{kind}")],
        [InlineKeyboardButton(text="🔙 بازگشت", callback_data=f"ba:receipt:back:{kind}")]
    ])

def role_label(uid):
    u=db.user(uid); role=u["role"] if u else "customer"
    return {"owner":"مالک", "developer":"توسعه‌دهنده", "admin":"ادمین", "customer":"کاربر"}.get(role,role)
def home(uid):
    mapping={"تبلیغات گروه":"home_group_ads","تبلیغ کانال":"home_channel_ads","تبلیغات گیووای":"home_giveaway","ثبت کانال":"home_submit_channel","سفارش‌های من":"home_orders","حساب کاربری":"home_profile","کمپین":"home_campaign","پشتیبانی":"home_support","راهنما":"home_help","برداشت از کیف پول":"home_withdraw","گیم":"home_game","گیووی‌ها":"home_giveaways_menu"}
    candidates=[["گیووی‌ها"],["تبلیغات گروه","تبلیغ کانال"],["تبلیغات گیووای","ثبت کانال"],["سفارش‌های من","حساب کاربری"],["کمپین","پشتیبانی"],["برداشت از کیف پول"],["گیم"],["راهنما"]]
    rows=[]
    for row in candidates:
        visible=[x for x in row if db.setting(mapping[x],"1")=="1"]
        if visible: rows.append(visible)
    if db.is_staff(uid): rows.append(["پنل مدیریت"])
    if MINIAPP_URL:
        for row in rows:
            for i,x in enumerate(row):
                if x=="گیووی‌ها":
                    row[i]=KeyboardButton(text="گیووی‌ها", web_app=WebAppInfo(url=MINIAPP_URL),
                                           icon_custom_emoji_id=ICONS.get("گیووی‌ها"),
                                           style=BUTTON_STYLE.get("گیووی‌ها","primary"))
    return kb(rows)
def admin_kb():
    return kb([["مدیریت گیووی","درخواست‌های کانال"], ["همه سفارش‌ها","بررسی پرداخت‌ها"], ["مدیریت خدمات","کیف پول TON"], ["مدیریت کاربران","درخواست تبدیل امتیاز"], ["مدیریت مدیران", "مدیریت کمپین"], ["جوین اجباری", "کانال‌های تأییدشده"], ["مدیریت بونوس", "گزارش کلی"], ["تنظیمات ربات", "پشتیبان‌گیری"], ["منوی اصلی"]])

class Flow(StatesGroup):
    choose_target=State(); choose_product=State(); choose_package=State(); destination=State(); join_target=State()
    banner=State(); ad_text=State(); notes=State(); confirm=State(); choose_payment=State(); txid=State(); receipt=State()
    channel_admin_confirm=State(); channel_link=State(); support=State(); followup=State()
    wallet_deposit_amount=State(); wallet_deposit_method=State(); wallet_deposit_txid=State(); wallet_deposit_receipt=State(); withdrawal_amount=State(); withdrawal_address=State(); rem_reason=State(); support_username=State()
    add_package_product=State(); add_package_title=State(); add_package_desc=State(); add_package_price=State()
    add_package_currency=State(); add_package_duration=State(); add_product_category=State(); add_product_title=State()
    add_product_kind=State(); add_product_desc=State(); add_wallet_currency=State(); add_wallet_network=State()
    add_wallet_address=State(); add_admin_id=State(); remove_admin_id=State(); order_status=State();
    user_lookup=State(); user_action_amount=State(); user_block_reason=State(); custom_channel_link=State(); giveaway_prize_type=State(); giveaway_prize_value=State(); giveaway_duration=State(); giveaway_channel_count=State(); giveaway_channels=State(); campaign_title=State(); campaign_prize=State(); campaign_winners=State(); campaign_captcha=State(); campaign_winner_ids=State(); campaign_winner_prizes=State(); campaign_winner_confirm=State(); campaign_rank_prizes=State(); referral_captcha=State(); mandatory_chat=State(); mandatory_title=State(); mandatory_url=State(); wallet_address=State(); channel_reject_reason=State(); bonus_title=State(); bonus_amount=State(); bonus_capacity=State(); bonus_start=State(); bonus_end=State(); wallet_min_deposit=State(); wallet_min_withdrawal=State(); game_reward=State(); game_cooldown=State(); points_reward=State()

async def send_group(text, reply_markup=None):
    try:
        msg=await bot.send_message(MANAGEMENT_GROUP_ID, text, parse_mode="HTML", reply_markup=reply_markup)
        return msg
    except Exception as e:
        log.exception("Cannot send to management group")
        return None

async def notify_staff(text):
    return await send_group(text)

async def group_notice(kind, ref_id, uid, text, reply_markup=None):
    msg=await send_group(text, reply_markup=reply_markup)
    if msg: db.add_group_link(msg.message_id, kind, ref_id, uid)
    return msg

async def start_order(message:Message, state:FSMContext, slug:str):
    with db.conn() as c: cat=c.execute("SELECT * FROM categories WHERE slug=? AND active=1",(slug,)).fetchone()
    if not cat:
        await message.answer("این دسته خدمات فعلاً فعال نیست.", reply_markup=home(message.from_user.id)); return
    targets=db.available_channels(message.from_user.id)
    await state.clear(); await state.update_data(category_id=cat["id"], category_title=cat["title"], category_slug=slug)
    await state.set_state(Flow.choose_target)
    await message.answer("<b>ابتدا فهرست کانال‌ها و گروه‌های موجود را باز کنید.</b>\nپس از مشاهده فهرست، مقصد موردنظر را انتخاب کنید.", parse_mode="HTML", reply_markup=kb([["نمایش لیست کانال‌ها"],["کانال مدنظر من در لیست نیست"],["بازگشت","منوی اصلی"]]))

async def missing_mandatory_channels(user_id:int):
    missing=[]
    for ch in db.mandatory_channels():
        try:
            chat_ref=str(ch["chat_id"] or "").strip()
            # Repair legacy rows where the display label was accidentally saved as chat_id.
            # A public t.me/<username> link is a safe source for the canonical username.
            if not (chat_ref.startswith("@") or re.fullmatch(r"-?\d+", chat_ref)):
                join_url=str(ch["join_url"] or "").strip()
                match=re.fullmatch(r"https?://(?:www\.)?t\.me/([A-Za-z0-9_]{5,})/?", join_url)
                if match:
                    chat_ref="@"+match.group(1)
                    with db.conn() as conn:
                        conn.execute("UPDATE mandatory_channels SET chat_id=? WHERE id=?",(chat_ref,ch["id"]))
                else:
                    raise ValueError("شناسه کانال نامعتبر است؛ شناسه عددی یا @username ثبت کنید")
            chat=await bot.get_chat(chat_ref)
            member=await bot.get_chat_member(chat.id,user_id)
            if member.status not in ("creator","administrator","member") and not (member.status=="restricted" and bool(getattr(member,"is_member",False))):
                missing.append(ch)
        except Exception as e:
            log.exception("mandatory membership check failed for channel %s", ch["chat_id"])
            missing.append(ch)
    return missing

def mandatory_join_markup(channels):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=ch["title"],url=ch["join_url"])] for ch in channels
    ]+[[InlineKeyboardButton(text="عضو شدم، بررسی عضویت",callback_data="ba:joincheck")]])

async def deliver_bonus_claim(user_id:int, first_name:str, username:str, payload:str, message:Message):
    try:
        bid, token = payload.split("_", 1)
        ok, reason, bonus = db.claim_bonus(int(bid), token, user_id)
        if ok:
            await message.answer(f"{custom_emoji('5823539211684287784','🎁')} <b>بونوس با موفقیت به کیف پول شما اضافه شد!</b>\nمبلغ: <b>+{float(bonus['amount']):g} TON</b>",parse_mode="HTML",reply_markup=home(user_id))
            await send_report(f"{custom_emoji('5823539211684287784','🎁')} <b>دریافت بونوس</b>\nکاربر: {user_mention(user_id,first_name,username)}\nبونوس: <b>{esc(bonus['title'])}</b>\nمبلغ: <b>{float(bonus['amount']):g} TON</b>\nشناسه: <code>{user_id}</code>")
        else:
            messages={"invalid":"لینک بونوس معتبر نیست.","inactive":"این بونوس غیرفعال شده است.","not_started":"زمان شروع این بونوس هنوز نرسیده است.","expired":"مهلت دریافت این بونوس به پایان رسیده است.","already":"شما قبلاً این بونوس را دریافت کرده‌اید.","exhausted":"ظرفیت دریافت این بونوس تکمیل شده است."}
            await message.answer(messages.get(reason,"امکان دریافت بونوس وجود ندارد."),reply_markup=home(user_id))
    except Exception:
        log.exception("bonus claim failed")
        await message.answer("لینک بونوس نامعتبر است.",reply_markup=home(user_id))

@dp.message(CommandStart())
async def start(m:Message,state:FSMContext):
    if m.chat.type in ("group","supergroup"):
        # /start inside a group: just the group welcome, never the private onboarding
        await group_games.send_group_welcome(m.bot, m.chat.id)
        return
    existing = db.user(m.from_user.id)
    db.upsert_user(m.from_user); await state.clear()
    if not existing:
        await send_report(f"{custom_emoji('5823678145286382134','👤')} <b>ثبت‌نام کاربر جدید</b>\nکاربر: {user_mention(m.from_user.id,m.from_user.first_name,m.from_user.username,bool(getattr(m.from_user,'is_premium',False)))}\nشناسه: <code>{m.from_user.id}</code>")
        if not (m.text and " " in m.text):  # plain /start, no deep link to interrupt
            await state.set_state(GFlow.gw_onboard)
            await m.answer("🎉 خوش اومدی! قبل از هر چیز دو تا سؤال کوچیک.\n\n🌐 زبان ربات رو انتخاب کن:",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="فارسی 🇮🇷", callback_data="ob:lang:fa"),
                    InlineKeyboardButton(text="English 🇬🇧", callback_data="ob:lang:en")]]))
            return
    if m.text and " " in m.text:
        payload = m.text.split(" ",1)[1].strip()
        if await handle_giveaway_deeplink(m, state, payload):
            return
    bonus_payload = None
    if m.text and "bonus_" in m.text:
        bonus_payload=m.text.split("bonus_",1)[1].split()[0]
    if db.setting("force_join_enabled","0")=="1":
        missing=await missing_mandatory_channels(m.from_user.id)
        if missing:
            if bonus_payload:
                await state.update_data(pending_bonus_start=bonus_payload)
            notice="برای ادامه و دریافت بونوس، ابتدا باید عضو تمام کانال‌های اجباری شوید. پس از عضویت دکمه بررسی را بزنید."
            await m.answer(f"{custom_emoji('5823442050934116771','🔒')} <b>{notice}</b>",parse_mode="HTML",reply_markup=mandatory_join_markup(missing))
            return
    # Bonus deep links are claimed only after the mandatory membership check.
    if bonus_payload:
        await deliver_bonus_claim(m.from_user.id,m.from_user.first_name,m.from_user.username,bonus_payload,m)
        return
    if m.text and "ref_" in m.text:
        try:
            inviter=int(m.text.split("ref_",1)[1].split()[0])
            if inviter != m.from_user.id:
                camp=db.active_campaign()
                pending=bool(camp and camp["captcha_required"])
                prior=db.referral_by_invitee(m.from_user.id)
                created=False
                if not prior and not existing:
                    created=db.referral_link_user(inviter,m.from_user.id,not pending)
                    prior=db.referral_by_invitee(m.from_user.id)
                if prior and prior['inviter_id'] != inviter:
                    prior=None
                if created:
                    display=user_mention(m.from_user.id,m.from_user.first_name,m.from_user.username)
                    await bot.send_message(inviter, f"{custom_emoji('5823539211684287784','👤')} کاربر {display} با لینک تو ثبت نام کرد", parse_mode="HTML")
                if prior and not prior['valid'] and pending:
                    a,b=random.randint(2,9),random.randint(1,8); correct=str(a+b)
                    options=list({correct,str(a+b+1),str(max(0,a+b-1)),str(a+b+2)})
                    random.shuffle(options)
                    await state.update_data(ref_inviter=inviter,ref_answer=correct)
                    await state.set_state(Flow.referral_captcha)
                    await m.answer(f"برای ثبت دعوت معتبر، این محاسبه ساده را حل کنید: {a} + {b} = ؟",reply_markup=kb([[x] for x in options]))
                    return
                if created and prior and prior['valid']:
                    await bot.send_message(inviter, f"{custom_emoji('5823678145286382134','🎉')} تبریک میگم به عنوان رفرال تو ثبت شد", parse_mode="HTML")
        except Exception: log.exception("referral attribution failed")
    await m.answer(f"{custom_emoji('5823539211684287784', '👋')} <b>به {BOT_NAME} خوش آمدید</b>\n\n{custom_emoji('5823392736119624565', '🚀')} <b>توسعه چنل و گروهتون را به ما بسپارید</b>\n\n{custom_emoji('5821179994738529951', '💬')} <b>درصورت ایجاد هرگونه مشکل در سفارشات با تیم پشتیبانی ما در ارتباط باشید</b>\n\nاز منوی زیر خدمات موردنظر را انتخاب کنید.",parse_mode="HTML",reply_markup=home(m.from_user.id))

@dp.message(Command("id"))
async def get_id(m:Message): await m.answer(f"شناسه عددی شما: <code>{m.from_user.id}</code>",parse_mode="HTML")

@dp.message(F.text=="منوی مدیریت")
async def back_admin_menu(m:Message,state:FSMContext):
    if not db.is_staff(m.from_user.id): return
    await state.clear(); await m.answer("پنل مدیریت BoostlyAds:",reply_markup=admin_kb())

@dp.message(F.text.in_({"منوی اصلی","بازگشت"}))
async def main_menu(m:Message,state:FSMContext):
    await state.clear(); db.upsert_user(m.from_user); await m.answer("منوی اصلی:",reply_markup=home(m.from_user.id))

@dp.message(F.text=="تبلیغات گروه")
async def group_ads(m:Message,state:FSMContext): await start_order(m,state,"group_ads")
@dp.message(F.text=="تبلیغ کانال")
async def channel_ads(m:Message,state:FSMContext): await start_order(m,state,"channel_ads")
@dp.message(F.text=="تبلیغات گیووای")
async def giveaway_ads(m:Message,state:FSMContext): await start_order(m,state,"giveaway_ads")

@dp.message(F.text=="ثبت کانال")
async def channel_register(m:Message,state:FSMContext):
    await state.set_state(Flow.channel_admin_confirm)
    await m.answer(f"{custom_emoji('5823551254772586211','📌')} <b>ثبت کانال یا گروه</b>\n\nابتدا اکانت <b>{REQUIRED_ADMIN_ACCOUNT}</b> را در کانال یا گروه خود ادمین کنید.\n\n{custom_emoji('6007944173703929511','✅')} پس از انجام، دکمه «ادمین کردم» را بزنید.",parse_mode="HTML",reply_markup=kb([["ادمین کردم"],["بازگشت","منوی اصلی"]]))

@dp.message(Flow.channel_admin_confirm,F.text=="ادمین کردم")
async def channel_admin_done(m:Message,state:FSMContext):
    await state.set_state(Flow.channel_link)
    await m.answer("حالا لینک عمومی یا لینک دعوت کانال/گروه خود را ارسال کنید:",reply_markup=kb([["بازگشت"]]))

@dp.message(Flow.channel_link)
async def channel_link(m:Message,state:FSMContext):
    link=(m.text or "").strip()
    if not (link.startswith("https://t.me/") or link.startswith("http://t.me/") or link.startswith("@")):
        await m.answer("لطفاً لینک معتبر تلگرام مثل https://t.me/channel را ارسال کنید."); return
    cid=db.submit_channel(m.from_user.id,"channel/group",link)
    await group_notice("channel",cid,m.from_user.id,
        f"<b>درخواست ثبت کانال/گروه</b>\nشناسه درخواست: <code>#{cid}</code>\nکاربر: <code>{m.from_user.id}</code> (@{esc(m.from_user.username or '-')})\nلینک: {esc(link)}\n\nاز دکمه‌های زیر برای بررسی درخواست استفاده کنید.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="تأیید کانال",callback_data=f"ba:channel:yes:{cid}"),InlineKeyboardButton(text="رد کانال",callback_data=f"ba:channel:no:{cid}")]]))
    await state.clear()
    await m.answer(f"{custom_emoji('5823338018236272848','✅')} <b>درخواست ثبت شد.</b> پس از بررسی مدیریت، نتیجه از همین ربات به شما اطلاع داده می‌شود.",parse_mode="HTML",reply_markup=home(m.from_user.id))

@dp.message(Flow.choose_target)
async def choose_target(m:Message,state:FSMContext):
    if m.text == "نمایش لیست کانال‌ها":
        targets=db.available_channels(m.from_user.id)
        rows=[]
        for x in targets:
            link=x['invite_link']
            shown=display_channel_link(link)
            rows.append([f"{shown}  #{x['id']}"])
        if not rows:
            await m.answer("هنوز مقصد تأییدشده‌ای در فهرست نیست. می‌توانید کانال مدنظر خود را برای بررسی ارسال کنید.",reply_markup=kb([["کانال مدنظر من در لیست نیست"],["بازگشت","منوی اصلی"]])); return
        await m.answer("<b>فهرست کانال‌ها و گروه‌های تأییدشده</b>\nبرای انتخاب، روی نام مقصد بزنید.",parse_mode="HTML",reply_markup=kb(rows+[["کانال مدنظر من در لیست نیست"],["بازگشت","منوی اصلی"]]))
        return
    if m.text == "کانال مدنظر من در لیست نیست":
        await state.set_state(Flow.custom_channel_link)
        await m.answer("<b>لینک یا آیدی کانال مدنظرتان را ارسال کنید.</b> درخواست شما برای رایزنی به مدیریت ارسال می‌شود.", parse_mode="HTML")
        return
    targets=db.available_channels(m.from_user.id); chosen=None
    for x in targets:
        link=x['invite_link']
        shown=display_channel_link(link)
        label=f"{shown}  #{x['id']}"
        if m.text==label: chosen=x; break
    if not chosen: await m.answer("یکی از کانال‌ها یا گروه‌های فهرست را انتخاب کنید."); return
    d=await state.get_data(); await state.update_data(target_id=chosen["id"],target_link=chosen["invite_link"])
    items=[]
    with db.conn() as c: items=c.execute("SELECT * FROM products WHERE category_id=? AND active=1 ORDER BY sort_order,id",(d["category_id"],)).fetchall()
    if not items: await m.answer("برای این دسته هنوز خدمتی تعریف نشده است.",reply_markup=home(m.from_user.id)); await state.clear(); return
    await state.set_state(Flow.choose_product)
    await m.answer("خدمت موردنظر را انتخاب کنید:",reply_markup=kb([[p["title"]] for p in items]+[["بازگشت","منوی اصلی"]]))

@dp.message(Flow.custom_channel_link)
async def custom_channel_link_save(m:Message,state:FSMContext):
    link=(m.text or "").strip()
    if not (link.startswith("https://t.me/") or link.startswith("http://t.me/") or link.startswith("@")):
        await m.answer("لطفاً لینک معتبر یا آیدی عمومی کانال را بفرستید."); return
    rid=db.submit_custom_channel(m.from_user.id,link)
    await group_notice("custom_channel",rid,m.from_user.id,
        f"<b>درخواست کانال خارج از فهرست</b>\nشناسه: <code>#{rid}</code>\nکاربر: <code>{m.from_user.id}</code>\nلینک: {esc(link)}\n\nوضعیت درخواست را با دکمه‌های زیر مشخص کنید.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="تأیید خصوصی",callback_data=f"ba:custom:private:{rid}"),InlineKeyboardButton(text="تأیید عمومی",callback_data=f"ba:custom:public:{rid}"),InlineKeyboardButton(text="رد درخواست",callback_data=f"ba:custom:no:{rid}")]]))
    await state.clear()
    await m.answer(f"{custom_emoji('5823392736119624565','📨')} <b>درخواست شما دریافت شد.</b>\n\n{custom_emoji('6007944173703929511','🔎')} تیم ما کانال موردنظر را بررسی و برای هماهنگی اقدام می‌کند. نتیجه را از همین ربات به شما اطلاع می‌دهیم.",parse_mode="HTML",reply_markup=home(m.from_user.id))

@dp.message(Flow.choose_product)
async def product_chosen(m:Message,state:FSMContext):
    d=await state.get_data()
    with db.conn() as c: p=c.execute("SELECT * FROM products WHERE category_id=? AND title=? AND active=1",(d["category_id"],m.text)).fetchone()
    if not p: await m.answer("لطفاً یکی از گزینه‌های نمایش‌داده‌شده را انتخاب کنید."); return
    packs=db.packages(p["id"])
    if not packs: await m.answer("برای این خدمت هنوز پکیجی تعریف نشده است.",reply_markup=home(m.from_user.id)); await state.clear(); return
    await state.update_data(product_id=p["id"],product_title=p["title"],product_kind=p["kind"])
    await state.set_state(Flow.choose_package)
    await m.answer("پکیج موردنظر را انتخاب کنید:",reply_markup=kb([[f"{x['title']} | {x['price']} {x['currency']}"] for x in packs]+[["بازگشت","منوی اصلی"]]))

@dp.message(Flow.choose_package)
async def package_chosen(m:Message,state:FSMContext):
    d=await state.get_data()
    with db.conn() as c: packs=c.execute("SELECT * FROM packages WHERE product_id=? AND active=1",(d["product_id"],)).fetchall()
    chosen=next((p for p in packs if m.text==f"{p['title']} | {p['price']} {p['currency']}"),None)
    if not chosen: await m.answer("لطفاً یکی از پکیج‌ها را انتخاب کنید."); return
    await state.update_data(package_id=chosen["id"],package_title=chosen["title"],price=chosen["price"],currency=chosen["currency"],duration=chosen["duration"],description=chosen["description"],details={})
    if d.get("category_slug") == "giveaway_ads":
        await state.set_state(Flow.giveaway_prize_type)
        await m.answer("<b>نوع جایزه گیووای را انتخاب کنید:</b>",parse_mode="HTML",reply_markup=kb([["گیفت تلگرام","استارز"],["TON"],["بازگشت","منوی اصلی"]]))
        return
    await state.set_state(Flow.destination)
    await m.answer("توضیحات یا لینک موردنیاز سفارش را ارسال کنید:")

@dp.message(Flow.giveaway_prize_type)
async def giveaway_prize_type(m:Message,state:FSMContext):
    prize_type=(m.text or "").strip()
    if prize_type not in ("گیفت تلگرام","استارز","TON"):
        await m.answer("یکی از گزینه‌های نمایش‌داده‌شده را انتخاب کنید."); return
    await state.update_data(giveaway_prize_type=prize_type)
    await state.set_state(Flow.giveaway_prize_value)
    if prize_type=="گیفت تلگرام":
        try:
            owner=await bot.get_chat(OWNER_ID); owner_label=f"@{owner.username}" if owner.username else f"شناسه: {OWNER_ID}"
        except Exception: owner_label=f"شناسه مالک: {OWNER_ID}"
        await m.answer(f"<b>جایزه گیفت</b>\nبرای هماهنگی و ارسال گیفت، حساب مالک: <a href=\"tg://user?id={OWNER_ID}\">{esc(owner_label)}</a>\n\nنام یا لینک گیفت موردنظر را وارد کنید:",parse_mode="HTML")
    elif prize_type=="استارز":
        try:
            owner=await bot.get_chat(OWNER_ID); owner_label=f"@{owner.username}" if owner.username else f"شناسه: {OWNER_ID}"
        except Exception: owner_label=f"شناسه مالک: {OWNER_ID}"
        await m.answer(f"<b>جایزه استارز</b>\nبرای هماهنگی ارسال استارز، حساب مالک: <a href=\"tg://user?id={OWNER_ID}\">{esc(owner_label)}</a>\n\nتعداد استارز را وارد کنید:",parse_mode="HTML")
    else:
        ton_methods=[x for x in db.methods() if x['currency'].upper()=="TON"]
        if ton_methods:
            await m.answer(f"<b>جایزه TON</b>\nآدرس کیف پول دریافت جایزه: <code>{esc(ton_methods[0]['address'])}</code>\n\nمقدار جایزه به TON را وارد کنید:",parse_mode="HTML")
        else:
            await m.answer(f"<b>جایزه TON</b>\nبرای دریافت آدرس کیف پول با <a href=\"tg://user?id={OWNER_ID}\">مالک</a> هماهنگ کنید.\n\nمقدار جایزه به TON را وارد کنید:",parse_mode="HTML")

@dp.message(Flow.giveaway_prize_value)
async def giveaway_prize_value(m:Message,state:FSMContext):
    value=(m.text or "").strip()
    if not value or len(value)>120:
        await m.answer("مقدار یا نام جایزه را به‌صورت معتبر وارد کنید."); return
    d=await state.get_data()
    if d.get('giveaway_prize_type') in ("استارز","TON"):
        try:
            number=float(value.replace(',','.'))
            if number<=0 or (d.get('giveaway_prize_type')=="استارز" and not number.is_integer()): raise ValueError()
        except ValueError:
            await m.answer("برای استارز تعداد صحیح و برای TON مقدار عددی بیشتر از صفر وارد کنید."); return
    await state.update_data(giveaway_prize_value=value)
    await state.set_state(Flow.giveaway_duration)
    await m.answer("<b>مدت‌زمان اجرای گیووای را وارد کنید.</b>\nمثلاً: ۳ روز یا ۷ روز",parse_mode="HTML")

@dp.message(Flow.giveaway_duration)
async def giveaway_duration(m:Message,state:FSMContext):
    duration=(m.text or "").strip()
    if not duration or len(duration)>40:
        await m.answer("مدت‌زمان را به‌صورت معتبر وارد کنید."); return
    await state.update_data(giveaway_duration=duration)
    await state.set_state(Flow.giveaway_channel_count)
    await m.answer("<b>گیووای در چند کانال برگزار شود؟</b>\nحداکثر ۴ کانال مجاز است. هزینه اضافه هر کانال: ۰٫۵ TON.",parse_mode="HTML",reply_markup=kb([["۱ کانال","۲ کانال"],["۳ کانال","۴ کانال"],["بازگشت","منوی اصلی"]]))

@dp.message(Flow.giveaway_channel_count)
async def giveaway_channel_count(m:Message,state:FSMContext):
    counts={"۱ کانال":1,"۲ کانال":2,"۳ کانال":3,"۴ کانال":4}
    count=counts.get((m.text or "").strip())
    if not count:
        await m.answer("تعداد کانال را از گزینه‌های ۱ تا ۴ انتخاب کنید."); return
    targets=db.approved_channels()
    if len(targets)<count:
        await m.answer(f"در حال حاضر فقط {len(targets)} کانال یا گروه تأییدشده وجود دارد. تعداد کمتری انتخاب کنید."); return
    d=await state.get_data()
    first=int(d.get('target_id') or 0)
    selected=[first] if first else []
    await state.update_data(giveaway_channel_count=count,giveaway_selected_channels=selected)
    await state.set_state(Flow.giveaway_channels)
    rows=[]
    for x in targets:
        link=x['invite_link']; shown=display_channel_link(link)
        mark='✓ ' if x['id'] in selected else ''
        rows.append([f"{mark}{shown}  #{x['id']}"])
    rows.append(["پایان انتخاب کانال‌ها"]); rows.append(["بازگشت","منوی اصلی"])
    await m.answer(f"<b>کانال‌های موردنظر را انتخاب کنید.</b>\nتعداد انتخاب‌شده: {len(selected)} از {count}\nبرای انتخاب یا برداشتن انتخاب، روی نام کانال بزنید.",parse_mode="HTML",reply_markup=kb(rows))

@dp.message(Flow.giveaway_channels)
async def giveaway_channels(m:Message,state:FSMContext):
    d=await state.get_data(); targets=db.approved_channels(); selected=list(d.get('giveaway_selected_channels',[])); count=int(d.get('giveaway_channel_count',1))
    if m.text=="پایان انتخاب کانال‌ها":
        if len(selected)!=count:
            await m.answer(f"باید دقیقاً {count} کانال انتخاب کنید. اکنون {len(selected)} کانال انتخاب شده است."); return
        lookup={x['id']:x for x in targets}
        selected_rows=[lookup[x] for x in selected if x in lookup]
        base=float(str(d['price']).replace(',','.')); final=base+(0.5*count)
        details={"target_id":selected_rows[0]['id'],"target_link":selected_rows[0]['invite_link'],"giveaway":True,
                 "prize_type":d['giveaway_prize_type'],"prize_value":d['giveaway_prize_value'],
                 "giveaway_duration":d['giveaway_duration'],"giveaway_channels":[{"id":x['id'],"link":x['invite_link']} for x in selected_rows],
                 "channel_extra_ton":0.5*count,"base_price_ton":base,"destination":"، ".join(x['invite_link'] for x in selected_rows)}
        await state.update_data(price=f"{final:.3f}",currency="TON",details=details)
        rows=[[x['invite_link'],f"#{x['id']}"] for x in selected_rows]
        preview=(f"<b>پیش‌نمایش گیووای</b>\nنوع جایزه: {esc(d['giveaway_prize_type'])}\nمقدار/نام جایزه: {esc(d['giveaway_prize_value'])}\nمدت‌زمان: {esc(d['giveaway_duration'])}\nتعداد کانال: {count}\nهزینه کانال‌ها: {0.5*count:.3f} TON\nمبلغ پایه: {base:.3f} TON\n<b>مبلغ نهایی: {final:.3f} TON</b>\n\nسفارش را ثبت می‌کنید؟")
        await state.set_state(Flow.confirm)
        await m.answer(preview,parse_mode="HTML",reply_markup=kb([["ثبت سفارش"],["منوی اصلی"]]))
        return
    chosen=None
    for x in targets:
        link=x['invite_link']; shown=display_channel_link(link)
        label=f"{'✓ ' if x['id'] in selected else ''}{shown}  #{x['id']}"
        # Accept both marked and unmarked button labels for reliable toggling.
        if m.text in (label, f"{shown}  #{x['id']}", f"✓ {shown}  #{x['id']}"):
            chosen=x; break
    if not chosen:
        await m.answer("یک کانال از فهرست را انتخاب کنید یا «پایان انتخاب کانال‌ها» را بزنید."); return
    if chosen['id'] in selected: selected.remove(chosen['id'])
    elif len(selected)<count: selected.append(chosen['id'])
    else: await m.answer(f"حداکثر {count} کانال می‌توانید انتخاب کنید."); return
    await state.update_data(giveaway_selected_channels=selected)
    rows=[]
    for x in targets:
        link=x['invite_link']; shown=display_channel_link(link)
        rows.append([f"{'✓ ' if x['id'] in selected else ''}{shown}  #{x['id']}"])
    rows += [["پایان انتخاب کانال‌ها"],["بازگشت","منوی اصلی"]]
    await m.answer(f"انتخاب ثبت شد: {len(selected)} از {count}",reply_markup=kb(rows))

@dp.message(Flow.destination)
async def destination(m:Message,state:FSMContext):
    await state.update_data(destination=m.text or m.caption or "")
    d=await state.get_data()
    if d["product_kind"]=="force_join":
        await state.set_state(Flow.join_target); await m.answer("لینک کانال/گروه جوین اجباری را ارسال کنید:")
    else:
        await state.set_state(Flow.banner); await m.answer("اگر بنر دارید تصویر را ارسال کنید؛ در غیر این صورت «ندارم» بنویسید:")

@dp.message(Flow.join_target)
async def join_target(m:Message,state:FSMContext):
    await state.update_data(join_target=m.text or ""); await state.set_state(Flow.ad_text); await m.answer("متن تبلیغ را ارسال کنید:")
@dp.message(Flow.banner)
async def banner(m:Message,state:FSMContext):
    fid=m.photo[-1].file_id if m.photo else (m.document.file_id if m.document else "")
    if not fid and (m.text or "").strip()!="ندارم": await m.answer("تصویر بنر یا عبارت «ندارم» را ارسال کنید."); return
    await state.update_data(banner_file_id=fid); await state.set_state(Flow.ad_text); await m.answer("متن تبلیغ را ارسال کنید:")
@dp.message(Flow.ad_text)
async def ad_text(m:Message,state:FSMContext):
    await state.update_data(ad_text=m.text or m.caption or ""); await state.set_state(Flow.notes); await m.answer("توضیحات تکمیلی (در صورت نداشتن «ندارم»):")
@dp.message(Flow.notes)
async def notes(m:Message,state:FSMContext):
    await state.update_data(notes=m.text or ""); d=await state.get_data()
    details={k:d.get(k,"") for k in ("destination","target_id","target_link","join_target","banner_file_id","ad_text","notes")}
    preview=(f"<b>پیش‌نمایش سفارش</b>\nدسته: {esc(d['category_title'])}\nمقصد: {esc(d.get('target_link','-'))}\n"
             f"خدمت: {esc(d['product_title'])}\nپکیج: {esc(d['package_title'])}\nمبلغ: <b>{esc(d['price'])} {esc(d['currency'])}</b>\n"
             f"توضیحات: {esc(details['destination'])}\nمتن تبلیغ: {esc(details['ad_text'])}\n\nسفارش را ثبت می‌کنید؟")
    await state.update_data(details=details); await state.set_state(Flow.confirm)
    await m.answer(preview,parse_mode="HTML",reply_markup=kb([["ثبت سفارش"],["بازگشت","منوی اصلی"]]))

@dp.message(Flow.confirm,F.text=="ثبت سفارش")
async def confirm_order(m:Message,state:FSMContext):
    d=await state.get_data()
    if str(d.get("currency", "")).upper() != "TON":
        await m.answer("این پکیج با واحد قیمت قدیمی ذخیره شده است. مدیریت باید آن را با تعرفه TON دوباره تعریف کند؛ هنوز سفارشی ثبت نشده است.",reply_markup=home(m.from_user.id))
        await state.clear(); return
    order=db.create_order(m.from_user.id,{"id":d["product_id"],"title":d["product_title"]},
        {"id":d["package_id"],"title":d["package_title"],"price":d["price"],"currency":d["currency"]},d["details"])
    db.audit(m.from_user.id,"order_created","order",order["order_no"])
    await send_report(f"{custom_emoji('6007944173703929511','🛍️')} <b>سفارش جدید ثبت شد</b>\nکاربر: {user_mention(m.from_user.id,m.from_user.first_name,m.from_user.username)}\nخدمت: <b>{esc(order['product_title'])}</b>\nپکیج: <b>{esc(order['package_title'])}</b>\nمبلغ: <b>{esc(order['price'])} {esc(order['currency'])}</b>\nشماره سفارش: <code>{esc(order['order_no'])}</code>")
    giveaway_summary=""
    if d.get('details',{}).get('giveaway'):
        gd=d['details']
        giveaway_summary=(f"\n<b>نوع جایزه:</b> {esc(gd.get('prize_type'))}\n<b>مقدار/نام جایزه:</b> {esc(gd.get('prize_value'))}\n<b>مدت:</b> {esc(gd.get('giveaway_duration'))}\n<b>کانال‌ها:</b> {esc(gd.get('destination'))}\n<b>هزینه اضافه کانال‌ها:</b> {float(gd.get('channel_extra_ton',0)):.3f} TON")
    await group_notice("order",order["order_no"],m.from_user.id,
        f"<b>سفارش جدید</b>\nشناسه: <code>{order['order_no']}</code>\nکاربر: <code>{m.from_user.id}</code>\nخدمت: {esc(order['product_title'])}\nمبلغ: {esc(order['price'])} {esc(order['currency'])}\nمقصد: {esc(d['details'].get('target_link','-'))}{giveaway_summary}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="در حال انجام",callback_data=f"ba:order:doing:{order['order_no']}"),InlineKeyboardButton(text="تکمیل",callback_data=f"ba:order:done:{order['order_no']}"),InlineKeyboardButton(text="لغو",callback_data=f"ba:order:cancel:{order['order_no']}")]]))
    methods=[x for x in db.methods() if x['currency'].upper() == "TON" and x['network'].lower().replace(" ","") in ("tonmainnet","ton")]
    if not methods:
        await state.clear(); await m.answer(f"سفارش <b>{order['order_no']}</b> ثبت شد. روش پرداخت TON هنوز تنظیم نشده است؛ برای هماهنگی با <a href=\"tg://user?id={OWNER_ID}\">مالک</a> ارتباط بگیرید.",parse_mode="HTML",reply_markup=home(m.from_user.id)); return
    await state.update_data(order_no=order["order_no"],order_id=order["id"]); await state.set_state(Flow.choose_payment)
    await m.answer(f"سفارش <b>{order['order_no']}</b> ثبت شد.\nروش پرداخت را انتخاب کنید:",parse_mode="HTML",
        reply_markup=kb([[f"{x['currency']} | {x['network']}"] for x in methods]+[["منوی اصلی"]]))

@dp.message(Flow.choose_payment)
async def payment_chosen(m:Message,state:FSMContext):
    methods=db.methods(); chosen=next((x for x in methods if m.text==f"{x['currency']} | {x['network']}"),None)
    if not chosen: await m.answer("یکی از روش‌های پرداخت را انتخاب کنید."); return
    d=await state.get_data(); memo=f"BA{uuid.uuid4().hex[:10].upper()}"; await state.update_data(method_id=chosen["id"],payment_memo=memo,payment_deadline=(datetime.now().astimezone().strftime('%H:%M'))); await state.set_state(Flow.txid)
    invoice = (
        f"{custom_emoji('5769403330761593044','🧾')} <b>فاکتور پرداخت سفارش {esc(d['order_no'])}</b>\n"
        f"{custom_emoji('5872872125169146997','💎')} عنوان: پرداخت سفارش BoostlyAds\n"
        f"{custom_emoji('5447410659077661506','🌐')} شبکه: TON Mainnet\n"
        f"{custom_emoji('5873230707693723886','📥')} آدرس دریافت TON:\n<code>{esc(chosen['address'])}</code>\n"
        f"{custom_emoji('6008341333624758856','💰')} مبلغ دقیق: <b>{esc(d['price'])} TON</b>\n"
        f"{custom_emoji('5933929504803134783','📝')} Memo / Comment: <code>{memo}</code>\n"
        f"{custom_emoji('5933850636318678448','⏳')} مهلت: ۳۰ دقیقه\n\n"
        f"{custom_emoji('6032666885927999842','⚠️')} Memo را دقیقاً وارد کنید. پس از پرداخت، TXID را ارسال کنید؛ تأیید نهایی دستی است."
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💎 پرداخت با Tonkeeper", url=tonkeeper_url(chosen['address'], d['price'], memo))]])
    await m.answer(invoice, parse_mode="HTML", reply_markup=markup)
@dp.message(Flow.txid)
async def txid(m:Message,state:FSMContext):
    if not m.text or len(m.text.strip())<8:
        await m.answer("لطفاً TXID معتبر را ارسال کنید.")
        return
    await state.update_data(txid=m.text.strip())
    await state.set_state(Flow.receipt)
    await m.answer("اگر رسید پرداخت دارید، دکمه ارسال تصویر رسید را بزنید؛ در غیر این صورت «رسید ندارم» را انتخاب کنید.", reply_markup=receipt_choice_keyboard("order"))

async def finalize_order_payment(user_id, data, fid=""):
    db.order_payment(data["order_id"],data["method_id"],data["txid"],fid,data.get("payment_memo",""))
    db.audit(user_id,"payment_submitted","order",data["order_no"])
    gmsg=await group_notice("payment",data["order_no"],user_id,
        f"<b>پرداخت برای بررسی</b>\nسفارش: <code>{data['order_no']}</code>\nکاربر: <code>{user_id}</code>\nمبلغ: {esc(data.get('price'))} TON\nMemo: <code>{esc(data.get('payment_memo',''))}</code>\nTXID: <code>{esc(data['txid'])}</code>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="تأیید پرداخت",callback_data=f"ba:payment:yes:{data['order_no']}"),InlineKeyboardButton(text="رد پرداخت",callback_data=f"ba:payment:no:{data['order_no']}")]]))
    if fid and gmsg:
        try: await bot.send_photo(MANAGEMENT_GROUP_ID,fid,caption=f"رسید پرداخت سفارش {data['order_no']}",reply_to_message_id=gmsg.message_id)
        except Exception: log.exception("receipt forward failed")

@dp.message(Flow.receipt)
async def receipt(m:Message,state:FSMContext):
    if not m.photo:
        await m.answer("برای ثبت رسید، ابتدا دکمه «ارسال تصویر رسید» را بزنید یا گزینه «رسید ندارم» را انتخاب کنید.", reply_markup=receipt_choice_keyboard("order"))
        return
    d=await state.get_data()
    await finalize_order_payment(m.from_user.id,d,m.photo[-1].file_id)
    await state.clear()
    await m.answer("رسید و اطلاعات پرداخت ثبت شد و پس از بررسی دستی نتیجه اعلام می‌شود.",reply_markup=home(m.from_user.id))

@dp.message(F.text=="سفارش‌های من")
async def my_orders(m:Message):
    rows=db.user_orders(m.from_user.id)
    if not rows: await m.answer("هنوز سفارشی ثبت نکرده‌اید.",reply_markup=home(m.from_user.id)); return
    labels=[]; table_rows=[]
    status_names={"cancelled":"لغو شده","completed":"تکمیل شده","in_progress":"در حال انجام","awaiting_payment":"در انتظار پرداخت","payment_under_review":"در انتظار بررسی","queued":"در صف اجرا","payment_rejected":"پرداخت رد شده"}
    for x in rows:
        status={"cancelled":"🔴","completed":"🟢","in_progress":"🔵","awaiting_payment":"⚪","payment_under_review":"🟡","queued":"🔵","payment_rejected":"🔴"}.get(x["status"],"⚪")
        labels.append([f"{status} {x['order_no']}"])
        table_rows.append([x['order_no'],x['product_title'],f"{x['price']} {x['currency']}",status_names.get(x['status'],x['status'])])
    await send_rich_table(m.chat.id,"سفارش‌های من",["شماره سفارش","خدمت","مبلغ","وضعیت"],table_rows,reply_markup=kb(labels+[["منوی اصلی"]]))

@dp.message(F.text.regexp(r"^(?:🔴 |🟢 |🔵 |⚪ |🟡 )?BA\d+"))
async def order_detail(m:Message,state:FSMContext):
    order_no=m.text.split()[-1]
    o=db.get_order(order_no)
    if not o or o["user_id"]!=m.from_user.id: return
    try: details=json.loads(o["details"])
    except: details={}
    status_map={"awaiting_payment":"در انتظار پرداخت","payment_under_review":"در انتظار بررسی پرداخت","queued":"تأیید شده / در صف اجرا","in_progress":"در حال انجام","completed":"تکمیل شده","cancelled":"لغو شده","payment_rejected":"پرداخت رد شده"}
    detail_rows=[["شماره سفارش",o['order_no']],["خدمت",o['product_title']],["پکیج",o['package_title']],
                 ["مبلغ",f"{o['price']} {o['currency']}"],["وضعیت",status_map.get(o['status'],o['status'])],
                 ["مقصد",details.get('target_link','-')],["توضیحات",details.get('destination','-')]]
    if o["status"]=="cancelled": detail_rows.append(["علت لغو",details.get('cancel_reason','ثبت نشده')])
    await send_rich_table(m.chat.id,f"جزئیات سفارش {o['order_no']}",["عنوان","مقدار"],detail_rows,reply_markup=kb([[f"پیگیری {o['order_no']}"] ,["سفارش‌های من","منوی اصلی"]]))

@dp.message(F.text.startswith("پیگیری BA"))
async def followup_start(m:Message,state:FSMContext):
    order_no=m.text.replace("پیگیری ","",1).strip(); o=db.get_order(order_no)
    if not o or o["user_id"]!=m.from_user.id: await m.answer("سفارش پیدا نشد."); return
    await state.update_data(followup_order=order_no); await state.set_state(Flow.followup)
    await m.answer("لطفاً مشکل یا درخواست پیگیری خود درباره این سفارش را بنویسید:")
@dp.message(Flow.followup)
async def followup_save(m:Message,state:FSMContext):
    d=await state.get_data(); order_no=d["followup_order"]; fid=db.create_followup(order_no,m.from_user.id,m.text or m.caption or "پیام")
    await group_notice("followup",fid,m.from_user.id,f"<b>پیگیری سفارش</b>\nسفارش: <code>{order_no}</code>\nکاربر: <code>{m.from_user.id}</code>\nپیام مشتری:\n{esc(m.text or m.caption or 'رسانه')}\n\nبرای پاسخ به مشتری، روی همین پیام Reply کنید و پاسخ را ارسال کنید.")
    await state.clear(); await m.answer("درخواست شما به کارشناسان ما ارسال شد. پاسخ از همین ربات برایتان فرستاده می‌شود.",reply_markup=home(m.from_user.id))

@dp.message(F.text=="حساب کاربری")
async def profile(m:Message):
    u=db.user(m.from_user.id); balance=float(u["balance_ton"] or 0) if u else 0
    rows=[["شناسه تلگرام",m.from_user.id],["نام",m.from_user.full_name],
          ["نام کاربری",("@"+m.from_user.username) if m.from_user.username else "ندارد"],
          ["نقش",role_label(m.from_user.id)],["موجودی کیف پول",f"{balance:.3f} TON"]]
    markup=kb([["شارژ کیف پول","تاریخچه کیف پول"],["منوی اصلی"]])
    await send_rich_table(m.chat.id,"👤 حساب کاربری",["عنوان","مقدار"],rows,reply_markup=markup)

@dp.message(F.text=="تاریخچه کیف پول")
async def wallet_history(m:Message):
    rows=db.wallet_history(m.from_user.id)
    if not rows: await m.answer("هنوز تراکنشی در کیف پول شما ثبت نشده است.",reply_markup=home(m.from_user.id)); return
    data=[[f"#{x['id']}",x['kind'],f"{x['amount']} {x['currency']}",x['status'],x['created_at'][:16]] for x in rows]
    await send_rich_table(m.chat.id,"تاریخچه کیف پول",["شناسه","نوع","مبلغ","وضعیت","تاریخ"],data,reply_markup=home(m.from_user.id))

@dp.message(F.text=="شارژ کیف پول")
async def wallet_deposit_start(m:Message,state:FSMContext):
    await state.set_state(Flow.wallet_deposit_amount); await m.answer(f"<b>مبلغ شارژ را به TON وارد کنید:</b>\nحداقل واریز: <b>{float(db.setting('wallet_min_deposit','0.1')):g} TON</b>",parse_mode="HTML")
@dp.message(Flow.wallet_deposit_amount)
async def wallet_deposit_amount(m:Message,state:FSMContext):
    try: amount=float(m.text.replace(",", ".")); assert amount>0
    except: await m.answer("مبلغ باید عددی و بیشتر از صفر باشد."); return
    minimum=float(db.setting("wallet_min_deposit","0.1"))
    if amount < minimum:
        await m.answer(f"حداقل مبلغ واریز {minimum:g} TON است."); return
    await state.update_data(deposit_amount=amount); await state.set_state(Flow.wallet_deposit_method)
    await m.answer("پرداخت فقط با TON روی شبکه TON Mainnet انجام می‌شود.",parse_mode="HTML",reply_markup=kb([["پرداخت با TON"],["بازگشت"]]))
@dp.message(Flow.wallet_deposit_method)
async def wallet_deposit_method(m:Message,state:FSMContext):
    d=await state.get_data()
    if d.get("deposit_ton_methods"):
        methods=[x for x in db.methods() if x['id'] in d["deposit_ton_methods"]]
        chosen=next((x for x in methods if m.text==f"{x['currency']} | {x['network']}"),None)
        if chosen:
            memo=f"WAL{uuid.uuid4().hex[:10].upper()}"
            await state.update_data(deposit_method=chosen["id"],deposit_memo=memo); await state.set_state(Flow.wallet_deposit_txid)
            invoice = (
                f"{custom_emoji('5769403330761593044','🧾')} <b>فاکتور شارژ کیف پول</b>\n"
                f"{custom_emoji('5872872125169146997','💎')} عنوان: شارژ از طریق گرام (تون)\n"
                f"{custom_emoji('5873230707693723886','📥')} آدرس دریافت TON:\n<code>{esc(chosen['address'])}</code>\n"
                f"{custom_emoji('6008341333624758856','💰')} مبلغ دقیق: <b>{d['deposit_amount']} TON</b>\n"
                f"{custom_emoji('5447410659077661506','🌐')} شبکه: TON Mainnet\n"
                f"{custom_emoji('5933929504803134783','📝')} Memo / Comment: <code>{memo}</code>\n"
                f"{custom_emoji('5933850636318678448','⏳')} مهلت: ۳۰ دقیقه\n\n"
                f"{custom_emoji('6032666885927999842','⚠️')} Memo را دقیقاً وارد کنید. TXID را پس از پرداخت ارسال کنید؛ تأیید شارژ دستی است."
            )
            markup = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💎 پرداخت با Tonkeeper", url=tonkeeper_url(chosen['address'], d['deposit_amount'], memo))]])
            await m.answer(invoice, parse_mode="HTML", reply_markup=markup)
            return
    if m.text not in ("پرداخت با TON", "پرداخت با تون (گرام)"):
        await m.answer("یکی از دو روش نمایش‌داده‌شده را انتخاب کنید."); return
    methods=[x for x in db.methods() if x['currency'].upper() == "TON" and x['network'].lower().replace(" ","") in ("tonmainnet","ton")]
    if not methods:
        await state.clear(); await m.answer(f"روش پرداخت TON هنوز تنظیم نشده است. برای هماهنگی با <a href=\"tg://user?id={OWNER_ID}\">مالک</a> ارتباط بگیرید.",parse_mode="HTML",reply_markup=home(m.from_user.id)); return
    await state.update_data(deposit_ton_methods=[x['id'] for x in methods]); await state.set_state(Flow.wallet_deposit_method)
    await m.answer("<b>شبکه پرداخت TON را انتخاب کنید:</b>",parse_mode="HTML",reply_markup=kb([[f"{x['currency']} | {x['network']}"] for x in methods]+[["بازگشت"]]))
@dp.message(Flow.wallet_deposit_txid)
async def wallet_deposit_txid(m:Message,state:FSMContext):
    if not m.text or len(m.text.strip())<8:
        await m.answer("TXID معتبر ارسال کنید.")
        return
    await state.update_data(deposit_txid=m.text.strip())
    await state.set_state(Flow.wallet_deposit_receipt)
    await m.answer("اگر رسید پرداخت دارید، دکمه ارسال تصویر رسید را بزنید؛ در غیر این صورت «رسید ندارم» را انتخاب کنید.", reply_markup=receipt_choice_keyboard("wallet"))

async def finalize_wallet_deposit(user_id, data, fid=""):
    entry=db.add_wallet_entry(user_id,data["deposit_amount"],"TON","deposit","pending",f"TXID:{data['deposit_txid']} MEMO:{data.get('deposit_memo','')} method:{data['deposit_method']} receipt:{fid}")
    gmsg=await group_notice("wallet",entry,user_id,f"<b>درخواست شارژ کیف پول</b>\nشناسه: #{entry}\nکاربر: <code>{user_id}</code>\nمبلغ: {data['deposit_amount']} TON\nTXID: <code>{esc(data['deposit_txid'])}</code>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="تأیید شارژ",callback_data=f"ba:wallet:yes:{entry}"),InlineKeyboardButton(text="رد شارژ",callback_data=f"ba:wallet:no:{entry}")]]))
    if fid and gmsg:
        try: await bot.send_photo(MANAGEMENT_GROUP_ID,fid,caption=f"رسید شارژ کیف پول #{entry}",reply_to_message_id=gmsg.message_id)
        except Exception: log.exception("wallet receipt forward failed")

@dp.message(Flow.wallet_deposit_receipt)
async def wallet_deposit_receipt(m:Message,state:FSMContext):
    if not m.photo:
        await m.answer("برای ثبت رسید، ابتدا دکمه «ارسال تصویر رسید» را بزنید یا گزینه «رسید ندارم» را انتخاب کنید.", reply_markup=receipt_choice_keyboard("wallet"))
        return
    d=await state.get_data()
    await finalize_wallet_deposit(m.from_user.id,d,m.photo[-1].file_id)
    await state.clear()
    await m.answer("درخواست شارژ ثبت شد و پس از بررسی دستی به موجودی اضافه می‌شود.",reply_markup=home(m.from_user.id))

@dp.callback_query(F.data.startswith("ba:receipt:"))
async def receipt_choice_callback(cq:CallbackQuery,state:FSMContext):
    parts=cq.data.split(":")
    action,kind=parts[2],parts[3]
    expected_state = Flow.receipt if kind=="order" else Flow.wallet_deposit_receipt
    if await state.get_state() != expected_state.state:
        await cq.answer("این مرحله منقضی شده است؛ دوباره فرایند پرداخت را آغاز کنید.",show_alert=True)
        return
    data=await state.get_data()
    if action=="back":
        await state.set_state(Flow.txid if kind=="order" else Flow.wallet_deposit_txid)
        await cq.answer()
        await cq.message.answer("لطفاً TXID تراکنش را دوباره ارسال کنید.")
        return
    if action=="photo":
        await cq.answer()
        await cq.message.answer("حالا تصویر رسید پرداخت را به‌صورت عکس ارسال کنید.")
        return
    if action=="skip":
        if kind=="order":
            await finalize_order_payment(cq.from_user.id,data,"")
            confirmation="اطلاعات پرداخت ثبت شد. پس از بررسی دستی نتیجه اعلام می‌شود."
        else:
            await finalize_wallet_deposit(cq.from_user.id,data,"")
            confirmation="درخواست شارژ ثبت شد و پس از بررسی دستی به موجودی اضافه می‌شود."
        await state.clear()
        await cq.message.answer(confirmation,reply_markup=home(cq.from_user.id))
        await cq.answer("ثبت شد.")
@dp.message(F.text=="راهنما")
async def help_user(m:Message):
    # Original Premium guide styling and custom emoji IDs supplied by the owner.
    guide = (
        f"{custom_emoji('5456269518751948393', '📣')} برای شروع، یکی از دسته‌بندی‌های تبلیغاتی را انتخاب کنید.\n\n"
        f"{custom_emoji('5456250195694080809', '🎯')} سپس مقصد تبلیغ را از فهرست کانال‌های تأییدشده انتخاب کنید. "
        f"{custom_emoji('5456382802809347478', '➕')} اگر مقصد شما در فهرست نیست، درخواست ثبت کانال یا گروه خود را ارسال کنید.\n\n"
        f"{custom_emoji('5456503547224939436', '🛍️')} در مرحله بعد، خدمت و پکیج موردنظرتان را انتخاب و سفارش خود را ثبت کنید.\n\n"
        f"{custom_emoji('5456503547224939436', '💳')} پرداخت را انجام دهید؛ پس از تأیید پرداخت توسط تیم BoostlyAds، اجرای تبلیغ شما آغاز می‌شود.\n\n"
        f"امیدواریم با {custom_emoji('5823664203822536260', '💎')} BoostlyAds به نتیجه‌ای عالی در تبلیغات خود برسید ❤️. "
        f"اگر در هر مرحله به راهنمایی نیاز داشتید، از طریق پشتیبانی با ما در ارتباط باشید {custom_emoji('5823551254772586211', '🎧')}."
    )
    await bot.send_message(m.chat.id, guide, parse_mode="HTML", reply_markup=home(m.from_user.id))
@dp.message(F.text=="پشتیبانی")
async def support_start(m:Message,state:FSMContext):
    await state.clear()
    if db.setting("support_forward_enabled","0")=="1":
        await state.set_state(Flow.support)
        await m.answer("پیام خود را برای پشتیبانی ارسال کنید. پیام شما به گروه مدیریت منتقل می‌شود.")
        return
    username=db.setting('support_username','Parsa_0102').lstrip('@')
    markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="ارتباط با پشتیبانی",url=f"https://t.me/{username}")]])
    await m.answer("برای ارتباط مستقیم با پشتیبانی BoostlyAds از دکمه زیر استفاده کنید.",reply_markup=markup)

@dp.message(Flow.support)
async def support_message_to_staff(m:Message,state:FSMContext):
    if not m.from_user: return
    body=m.text or m.caption or "[پیام غیرمتنی]"
    sent=await send_group(f"<b>پیام جدید پشتیبانی</b>\nکاربر: {user_mention(m.from_user.id,m.from_user.first_name,m.from_user.username)}\nشناسه: <code>{m.from_user.id}</code>\n\n{esc(body)}")
    if sent: db.add_group_link(sent.message_id,"support",str(m.from_user.id),m.from_user.id)
    if not m.text and not m.caption:
        try: await bot.copy_message(MANAGEMENT_GROUP_ID,m.chat.id,m.message_id)
        except Exception: log.exception("support media copy failed")
    await state.clear()
    await m.answer(f"{random_premium_emoji('🎧')} پیام شما برای پشتیبانی ارسال شد. در صورت نیاز پاسخ از همین ربات برایتان ارسال می‌شود.",reply_markup=home(m.from_user.id))

@dp.message(F.text=="پنل مدیریت")
async def admin_panel(m:Message):
    if not db.is_staff(m.from_user.id): return
    await m.answer("<b>پنل مدیریت Boostly Ads</b>\nبخش موردنظر را انتخاب کنید:",parse_mode="HTML",reply_markup=admin_kb())

@dp.message(F.text=="درخواست‌های کانال")
async def channel_admin_list(m:Message):
    if not db.is_staff(m.from_user.id): return
    rows=db.pending_channels()
    if not rows: await m.answer("درخواست تأییدنشده‌ای وجود ندارد.",reply_markup=admin_kb()); return
    for x in rows:
        await m.answer(f"درخواست #{x['id']}\nکاربر: {x['user_id']}\nلینک: {esc(x['invite_link'])}\nوضعیت: در انتظار بررسی\nبرای تأیید یا رد، پیام مربوط به همین درخواست را در گروه مدیریت پیدا کنید و از دکمه‌های آن استفاده کنید.",parse_mode="HTML")

@dp.message(F.text=="کانال‌های تأییدشده")
async def approved_channels_admin(m:Message):
    if not db.is_staff(m.from_user.id): return
    rows=db.approved_channels()
    if not rows: await m.answer("کانال یا گروه تأییدشده‌ای ثبت نشده است."); return
    await m.answer("\n".join(f"#{x['id']} | کاربر {x['user_id']} | {esc(x['invite_link'])}" for x in rows)+"\n\nبرای حذف، دستور /removechannel شناسه را ارسال کنید.",parse_mode="HTML")

@dp.message(Command("removechannel"))
async def remove_channel_cmd(m:Message):
    if not db.is_privileged(m.from_user.id): return
    parts=(m.text or '').split(maxsplit=1)
    if len(parts)!=2 or not parts[1].isdigit(): await m.answer("استفاده: /removechannel شناسه"); return
    db.deactivate_channel(int(parts[1])); db.audit(m.from_user.id,"channel_removed","channel",parts[1]); await m.answer("کانال از فهرست مقصدهای تبلیغاتی خارج شد.")

@dp.message(F.text=="گزارش کلی")
async def report(m:Message):
    if not db.is_staff(m.from_user.id): return
    s=db.stats()
    with db.conn() as c:
        active_users=c.execute("SELECT COUNT(*) n FROM users WHERE blocked=0 AND active=1").fetchone()['n']
        blocked_users=c.execute("SELECT COUNT(*) n FROM users WHERE blocked=1").fetchone()['n']
        completed=c.execute("SELECT COUNT(*) n FROM orders WHERE status='completed'").fetchone()['n']
        cancelled=c.execute("SELECT COUNT(*) n FROM orders WHERE status='cancelled'").fetchone()['n']
    await send_rich_table(m.chat.id,"گزارش کلی Boostly Ads",["شاخص","مقدار"],[["کل کاربران",s['users']],["کاربران فعال",active_users],["کاربران مسدود",blocked_users],["کل سفارش‌ها",s['orders']],["سفارش تکمیل‌شده",completed],["سفارش لغوشده",cancelled],["پرداخت‌های در انتظار",s['pending']],["مجموع فروش ثبت‌شده",f"{s['revenue']} TON"]],reply_markup=admin_kb())

@dp.message(F.text=="همه سفارش‌ها")
async def admin_orders(m:Message):
    if not db.is_staff(m.from_user.id): return
    rows=db.all_orders()
    if not rows: await m.answer("سفارشی ثبت نشده است."); return
    table_rows=[[x['order_no'],x['user_id'],x['product_title'],f"{x['price']} {x['currency']}",x['status']] for x in rows[:40]]
    await send_rich_table(m.chat.id,"همه سفارش‌ها",["شماره","کاربر","خدمت","مبلغ","وضعیت"],table_rows,reply_markup=admin_kb())
    await m.answer("برای تغییر وضعیت هر سفارش، دستور زیر را بفرستید:\n<code>وضعیت BA... </code>\nو سپس یکی از وضعیت‌های مجاز را وارد کنید.",parse_mode="HTML")

@dp.message(F.text=="بررسی پرداخت‌ها")
async def admin_payments(m:Message):
    if not db.is_staff(m.from_user.id): return
    rows=db.pending_payments()
    if not rows: await m.answer("پرداخت در انتظار بررسی وجود ندارد."); return
    await send_rich_table(m.chat.id,"پرداخت‌های در انتظار بررسی",["شناسه","سفارش","کاربر","مبلغ","TXID"],[[x['id'],x['order_no'],x['user_id'],f"{x['price']} {x['currency']}",x['txid']] for x in rows],reply_markup=admin_kb())
    for x in rows:
        await m.answer(f"<b>بررسی پرداخت #{x['id']}</b>\nبرای تأیید یا رد از دکمه‌های زیر استفاده کنید.",parse_mode="HTML",reply_markup=kb([[f"تأیید پرداخت {x['id']}",f"رد پرداخت {x['id']}"]]))

@dp.message(F.text.startswith("تأیید پرداخت "))
async def approve_payment(m:Message):
    if not db.is_staff(m.from_user.id): return
    try: pid=int(m.text.rsplit(" ",1)[1])
    except: return
    order=db.review_payment(pid,True,m.from_user.id)
    if not order: await m.answer("پرداخت پیدا نشد یا قبلاً بررسی شده است."); return
    db.audit(m.from_user.id,"payment_approved","payment",pid)
    await bot.send_message(order["user_id"],f"پرداخت سفارش {order['order_no']} تأیید شد و سفارش در صف اجرا قرار گرفت.")
    await m.answer("پرداخت تأیید شد.")
@dp.message(F.text.startswith("رد پرداخت "))
async def reject_payment(m:Message):
    if not db.is_staff(m.from_user.id): return
    try: pid=int(m.text.rsplit(" ",1)[1])
    except: return
    order=db.review_payment(pid,False,m.from_user.id)
    if not order: await m.answer("پرداخت پیدا نشد یا قبلاً بررسی شده است."); return
    db.audit(m.from_user.id,"payment_rejected","payment",pid)
    await bot.send_message(order["user_id"],f"پرداخت سفارش {order['order_no']} رد شد. برای راهنمایی با پشتیبانی تماس بگیرید.")
    await m.answer("پرداخت رد شد.")

@dp.message(F.text.startswith("تأیید شارژ "))
async def approve_deposit(m:Message):
    if not db.is_privileged(m.from_user.id): return
    try: eid=int(m.text.rsplit(" ",1)[1])
    except: return
    row=db.review_wallet_entry(eid,True,m.from_user.id)
    if not row: await m.answer("درخواست پیدا نشد یا بررسی شده است."); return
    await bot.send_message(row["user_id"],f"شارژ کیف پول شما به مبلغ {row['amount']} {row['currency']} تأیید شد.")
    await m.answer("شارژ تأیید و به موجودی اضافه شد.")
@dp.message(F.text.startswith("رد شارژ "))
async def reject_deposit(m:Message):
    if not db.is_privileged(m.from_user.id): return
    try: eid=int(m.text.rsplit(" ",1)[1])
    except: return
    row=db.review_wallet_entry(eid,False,m.from_user.id)
    if not row: await m.answer("درخواست پیدا نشد یا بررسی شده است."); return
    await bot.send_message(row["user_id"],"درخواست شارژ کیف پول شما رد شد. برای بررسی بیشتر با پشتیبانی تماس بگیرید.")
    await m.answer("درخواست شارژ رد شد.")

@dp.message(F.text=="مدیریت خدمات")
async def package_admin(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): await m.answer("دسترسی کافی ندارید."); return
    await state.clear()
    await m.answer("مدیریت خدمات: از این بخش می‌توانید خدمت یا پکیج جدید بسازید.",reply_markup=kb([["افزودن خدمت","افزودن پکیج"],["منوی مدیریت"]]))

@dp.message(F.text=="افزودن خدمت")
async def product_admin_start(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    cats=db.categories()
    await state.set_state(Flow.add_product_category)
    await m.answer("دسته محصول جدید را انتخاب کنید:",reply_markup=kb([[x["title"]] for x in cats]+[["لغو","منوی مدیریت"]]))

@dp.message(Flow.add_product_category)
async def product_category(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    if m.text in ("لغو","منوی مدیریت"): await state.clear(); await m.answer("لغو شد.",reply_markup=admin_kb()); return
    with db.conn() as c: cat=c.execute("SELECT * FROM categories WHERE title=? AND active=1",(m.text,)).fetchone()
    if not cat: await m.answer("یکی از دسته‌های نمایش‌داده‌شده را انتخاب کنید."); return
    await state.update_data(new_category_id=cat["id"]); await state.set_state(Flow.add_product_title); await m.answer("نام خدمت جدید را وارد کنید:")

@dp.message(Flow.add_product_title)
async def product_title(m:Message,state:FSMContext):
    await state.update_data(new_product_title=m.text.strip()); await state.set_state(Flow.add_product_kind)
    await m.answer("نوع خدمت را به‌صورت یک شناسه انگلیسی کوتاه وارد کنید؛ مثلاً manual_ads:")

@dp.message(Flow.add_product_kind)
async def product_kind(m:Message,state:FSMContext):
    kind=(m.text or '').strip().lower()
    if not kind.replace('_','').isalnum(): await m.answer("نوع خدمت فقط حروف انگلیسی، عدد و زیرخط باشد."); return
    await state.update_data(new_product_kind=kind); await state.set_state(Flow.add_product_desc); await m.answer("توضیحات خدمت یا «-»:")

@dp.message(Flow.add_product_desc)
async def product_desc(m:Message,state:FSMContext):
    d=await state.get_data(); pid=db.add_product(d['new_category_id'],d['new_product_title'],d['new_product_kind'],'' if m.text=='-' else (m.text or ''))
    db.audit(m.from_user.id,'product_created','product',pid)
    await state.clear(); await m.answer(f"خدمت با شناسه {pid} ساخته شد. حالا از بخش افزودن پکیج برای آن قیمت تعریف کنید.",reply_markup=admin_kb())

@dp.message(F.text=="افزودن پکیج")
async def package_add_start(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    with db.conn() as c: ps=c.execute("SELECT p.id,p.title,c.title category FROM products p JOIN categories c ON c.id=p.category_id WHERE p.active=1 ORDER BY c.id,p.id").fetchall()
    await state.set_state(Flow.add_package_product)
    await state.update_data(package_products={f"{p['category']} — {p['title']}":p['id'] for p in ps})
    await m.answer("خدمت موردنظر برای پکیج را انتخاب کنید:",reply_markup=kb([[f"{p['category']} — {p['title']}"] for p in ps]+[["لغو","منوی مدیریت"]]))
@dp.message(Flow.add_package_product)
async def pack_product(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    d=await state.get_data()
    if m.text in ("لغو","منوی مدیریت"): await state.clear(); await m.answer("لغو شد.",reply_markup=admin_kb()); return
    pid=d.get("package_products",{}).get(m.text)
    if not pid: await m.answer("یکی از خدمات نمایش‌داده‌شده را انتخاب کنید."); return
    await state.update_data(new_product_id=pid); await state.set_state(Flow.add_package_title); await m.answer("عنوان پکیج را بفرستید:")
@dp.message(Flow.add_package_title)
async def pack_title(m:Message,state:FSMContext):
    await state.update_data(new_title=m.text); await state.set_state(Flow.add_package_desc); await m.answer("توضیحات پکیج یا «-»:")
@dp.message(Flow.add_package_desc)
async def pack_desc(m:Message,state:FSMContext):
    await state.update_data(new_desc="" if m.text=="-" else m.text); await state.set_state(Flow.add_package_price); await m.answer("قیمت عددی:")
@dp.message(Flow.add_package_price)
async def pack_price(m:Message,state:FSMContext):
    try: float(m.text.replace(",",""))
    except: await m.answer("قیمت باید عددی باشد."); return
    await state.update_data(new_price=m.text,new_currency="TON"); await state.set_state(Flow.add_package_duration); await m.answer("<b>واحد قیمت همه خدمات TON است.</b>\nمدت/شرایط پکیج یا «-» را وارد کنید:",parse_mode="HTML")
@dp.message(Flow.add_package_duration)
async def pack_duration(m:Message,state:FSMContext):
    d=await state.get_data(); pid=db.add_package(d["new_product_id"],d["new_title"],d["new_desc"],d["new_price"],d["new_currency"],"" if m.text=="-" else m.text)
    db.audit(m.from_user.id,"package_created","package",pid); await state.clear(); await m.answer(f"پکیج با شناسه {pid} ساخته شد.",reply_markup=admin_kb())

@dp.message(F.text.in_({"روش‌های پرداخت","کیف پول TON"}))
async def wallet_admin(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    current=db.methods()
    addr=current[0]["address"] if current else "تنظیم نشده"
    await state.clear()
    await m.answer(f"<b>مدیریت کیف پول TON</b>\nشبکه: TON Mainnet\nآدرس فعلی: <code>{esc(addr)}</code>",parse_mode="HTML",reply_markup=kb([["ثبت/تغییر آدرس TON"],["حذف آدرس TON"],["منوی مدیریت"]]))

@dp.message(F.text=="ثبت/تغییر آدرس TON")
async def wallet_address_start(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    await state.set_state(Flow.wallet_address)
    await m.answer("آدرس دریافت TON روی شبکه TON Mainnet را ارسال کنید:",reply_markup=kb([["بازگشت","منوی مدیریت"]]))

@dp.message(Flow.wallet_address)
async def wallet_address_save(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    address=(m.text or "").strip()
    if not address or len(address)<20 or len(address)>128:
        await m.answer("آدرس TON معتبر ارسال کنید."); return
    mid=db.add_method("TON","TON Mainnet",address)
    db.audit(m.from_user.id,"ton_wallet_changed","payment_method",mid)
    await state.clear(); await m.answer("آدرس کیف پول TON ذخیره شد.",reply_markup=admin_kb())

@dp.message(F.text=="حذف آدرس TON")
async def wallet_address_remove(m:Message):
    if not db.is_privileged(m.from_user.id): return
    db.remove_method(); db.audit(m.from_user.id,"ton_wallet_removed","payment_method")
    await m.answer("آدرس دریافت TON غیرفعال شد.",reply_markup=admin_kb())

@dp.message(F.text=="تیکت‌های پشتیبانی")
async def admin_tickets(m:Message):
    if not db.is_staff(m.from_user.id): return
    rows=db.tickets()
    if not rows: await m.answer("درخواست پشتیبانی بازی وجود ندارد."); return
    for t in rows: await m.answer(f"پیام پشتیبانی | کاربر {t['user_id']}\nموضوع: {t['subject']}\nبرای پاسخ به پیام مربوط در گروه مدیریت Reply کنید.")

@dp.message(F.text=="مدیریت کمپین")
async def campaign_admin(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    await state.clear()
    await m.answer("مدیریت کمپین:",reply_markup=kb([["ایجاد کمپین"],["فهرست کمپین‌ها"],["اعلام نتایج کمپین"],["منوی مدیریت"]]))

@dp.message(F.text=="ایجاد کمپین")
async def campaign_create_start(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    await state.set_state(Flow.campaign_title); await m.answer("عنوان کمپین را ارسال کنید:",reply_markup=kb([["لغو","منوی مدیریت"]]))

@dp.message(Flow.campaign_title)
async def campaign_title_save(m:Message,state:FSMContext):
    if m.text in ("لغو","منوی مدیریت"): await state.clear(); await m.answer("لغو شد.",reply_markup=admin_kb()); return
    await state.update_data(c_title=(m.text or "")[:100]); await state.set_state(Flow.campaign_prize); await m.answer("جایزه کلی کمپین را مشخص کنید:")

@dp.message(Flow.campaign_prize)
async def campaign_prize_save(m:Message,state:FSMContext):
    await state.update_data(c_prize=(m.text or "")[:200]); await state.set_state(Flow.campaign_winners); await m.answer("تعداد برندگان را به عدد وارد کنید:")

@dp.message(Flow.campaign_winners)
async def campaign_winners_save(m:Message,state:FSMContext):
    try: n=int(m.text); assert 1<=n<=100
    except: await m.answer("عدد بین ۱ تا ۱۰۰ وارد کنید."); return
    await state.update_data(c_winners=n,c_rank_index=1,c_rank_prizes=[]); await state.set_state(Flow.campaign_rank_prizes)
    rank_icons=['5440539497383087970','5447203607294265305','5453902265922376865']
    await m.answer(f"{custom_emoji(rank_icons[0],'🥇')} <b>جایزه رتبه اول لیدربورد را مشخص کنید:</b>",parse_mode="HTML")

@dp.message(Flow.campaign_rank_prizes)
async def campaign_rank_prize_input(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    prize=(m.text or '').strip()
    if not prize: await m.answer("جایزه این رتبه را وارد کنید."); return
    d=await state.get_data(); prizes=list(d.get('c_rank_prizes',[])); prizes.append(prize[:200])
    rank=int(d['c_rank_index']); total=int(d['c_winners'])
    if rank<total:
        rank+=1; await state.update_data(c_rank_index=rank,c_rank_prizes=prizes)
        rank_icons=['5440539497383087970','5447203607294265305','5453902265922376865']
        icon=rank_icons[rank-1] if rank<=3 else '6007844603477106253'
        await m.answer(f"{custom_emoji(icon,'🏆')} <b>جایزه رتبه {rank} لیدربورد را مشخص کنید:</b>",parse_mode="HTML"); return
    await state.update_data(c_rank_prizes=prizes); await state.set_state(Flow.campaign_captcha)
    preview='\n'.join(f"رتبه {i+1}: <b>{esc(value)}</b>" for i,value in enumerate(prizes))
    await m.answer("<b>جوایز رتبه‌های کمپین</b>\n"+preview+"\n\nکپچا برای معتبر شدن دعوت‌ها اجباری باشد؟",parse_mode="HTML",reply_markup=kb([["کپچا اجباری","کپچا غیراجباری"],["لغو"]]))

@dp.message(Flow.campaign_captcha)
async def campaign_captcha_save(m:Message,state:FSMContext):
    if m.text not in ("کپچا اجباری","کپچا غیراجباری"): await m.answer("یکی از دکمه‌ها را انتخاب کنید."); return
    d=await state.get_data(); cid=db.create_campaign(d['c_title'],d['c_prize'],d['c_winners'],m.text=="کپچا اجباری",d.get('c_rank_prizes',[]))
    await state.clear(); await m.answer(f"کمپین #{cid} ساخته شد. جوایز هر رتبه ذخیره شدند؛ برای شروع از فهرست کمپین‌ها فعالش کنید.",reply_markup=admin_kb())

@dp.message(F.text=="اعلام نتایج کمپین")
async def campaign_results_start(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    camp=db.active_campaign()
    if not camp: await m.answer("کمپین فعالی برای اعلام نتایج وجود ندارد.",reply_markup=admin_kb()); return
    board=db.referral_leaderboard(camp["winners_count"])
    if len(board)<camp["winners_count"]: await m.answer("تعداد دعوت‌کنندگان معتبر از تعداد برندگان کمتر است.",reply_markup=admin_kb()); return
    configured=db.campaign_rank_prizes(camp['id'])
    if len(configured)>=camp['winners_count']:
        winner_prizes=[(board[i]['inviter_id'],configured[i]['prize']) for i in range(camp['winners_count'])]
        preview=[]; rank_icons=['5440539497383087970','5447203607294265305','5453902265922376865']
        for i,(uid,prize) in enumerate(winner_prizes):
            icon=rank_icons[i] if i<3 else '6007844603477106253'
            preview.append(f"{custom_emoji(icon,'🏆')} <b>رتبه {i+1}</b> — کاربر <code>{uid}</code> — جایزه: <b>{esc(prize)}</b>")
        await state.update_data(result_campaign=camp['id'],winner_prizes=winner_prizes)
        await state.set_state(Flow.campaign_winner_confirm)
        await m.answer(f"{custom_emoji('6007944173703929511','🏆')} <b>پیش‌نمایش نتایج کمپین</b>\n"+'\n'.join(preview)+"\n\nنتایج ثبت شوند؟",parse_mode="HTML",reply_markup=kb([["تأیید نتایج کمپین","لغو نتایج کمپین"]]))
        return
    await state.update_data(result_campaign=camp["id"],winner_rows=[(r["inviter_id"],r["username"],r["first_name"],r["n"]) for r in board],winner_index=0,winner_prizes=[])
    await state.set_state(Flow.campaign_winner_prizes)
    r=board[0]
    await m.answer(f"{custom_emoji('5440539497383087970','🥇')} <b>جایزه رتبه اول</b>\nکاربر: {r['inviter_id']} (@{r['username'] or '-'})\nدعوت معتبر: {r['n']}\n\nجایزه این رتبه را وارد کنید:",parse_mode="HTML")

@dp.message(Flow.campaign_winner_prizes)
async def campaign_winner_prize_input(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    d=await state.get_data(); idx=d["winner_index"]; rows=d["winner_rows"]; prizes=d["winner_prizes"]
    prizes.append((rows[idx][0],(m.text or "")[:200]))
    idx+=1
    if idx<len(rows):
        await state.update_data(winner_index=idx,winner_prizes=prizes)
        r=rows[idx]; rank_icon=['5440539497383087970','5447203607294265305','5453902265922376865'][idx] if idx<3 else '6007844603477106253'
        await m.answer(f"{custom_emoji(rank_icon,'🏆')} <b>جایزه رتبه {idx+1}</b>\nکاربر: {r[0]} (@{r[1] or '-'})\nدعوت معتبر: {r[3]}\n\nجایزه این رتبه را وارد کنید:",parse_mode="HTML"); return
    rank_icons=['5440539497383087970','5447203607294265305','5453902265922376865']
    preview="\n".join(f"{custom_emoji(rank_icons[i] if i<3 else '6007844603477106253','🏆')} <b>رتبه {i+1}</b> — کاربر {uid} — جایزه: <b>{esc(prize)}</b>" for i,(uid,prize) in enumerate(prizes))
    await state.update_data(winner_prizes=prizes); await state.set_state(Flow.campaign_winner_confirm)
    await m.answer(f"{custom_emoji('6007944173703929511','🏆')} <b>پیش‌نمایش نهایی برندگان</b>\n"+preview+"\n\nنتایج ثبت شوند؟",parse_mode="HTML",reply_markup=kb([["تأیید نتایج کمپین","لغو نتایج کمپین"]]))

@dp.message(Flow.campaign_winner_confirm)
async def campaign_winner_confirm(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    if m.text!="تأیید نتایج کمپین":
        await state.clear(); await m.answer("اعلام نتایج لغو شد.",reply_markup=admin_kb()); return
    d=await state.get_data(); rows=[]
    for rank,(uid,prize) in enumerate(d["winner_prizes"],1): rows.append((rank,uid,prize))
    db.campaign_set_winners(d["result_campaign"],rows)
    await state.clear(); await m.answer("نتایج کمپین ثبت شد و کمپین پایان یافت.",reply_markup=admin_kb())
    result_lines="\n".join(f"رتبه {rank}: کاربر <code>{uid}</code> — جایزه <b>{esc(prize)}</b>" for rank,uid,prize in rows)
    await send_report(f"{custom_emoji('6007944173703929511','🏆')} <b>نتیجه نهایی کمپین #{d['result_campaign']}</b>\n{result_lines}")
    for rank,uid,prize in rows:
        try:
            rank_icon=['5440539497383087970','5447203607294265305','5453902265922376865'][rank-1] if rank<=3 else '6007844603477106253'
            await bot.send_message(uid,f"{custom_emoji(rank_icon,'🏆')} <b>تبریک! شما رتبه {rank} کمپین را کسب کردید.</b>\n{custom_emoji('6007844603477106253','🎁')} جایزه شما: <b>{esc(prize)}</b>",parse_mode="HTML")
        except Exception: log.exception("campaign winner notification failed")

@dp.message(F.text=="فهرست کمپین‌ها")
async def campaign_list_admin(m:Message):
    if not db.is_privileged(m.from_user.id): return
    rows=db.campaign_list()
    if not rows: await m.answer("هنوز کمپینی ساخته نشده.",reply_markup=admin_kb()); return
    for c in rows:
        kb_rows=[[f"فعال‌سازی کمپین {c['id']}",f"خاموش‌کردن کمپین {c['id']}"],[f"حذف کمپین {c['id']}"]]
        rank_rows=db.campaign_rank_prizes(c['id'])
        rank_text='\n'.join(f"رتبه {r['rank']}: {esc(r['prize'])}" for r in rank_rows)
        await m.answer(f"#{c['id']} | <b>{esc(c['title'])}</b>\nجایزه کلی: {esc(c['prize'])}\nجوایز رتبه‌ها:\n{rank_text or 'برای این کمپین ثبت نشده'}\nبرندگان: {c['winners_count']}\nوضعیت: {'روشن' if c['active'] else 'خاموش'}\nکپچا: {'اجباری' if c['captcha_required'] else 'غیراجباری'}",parse_mode="HTML",reply_markup=kb(kb_rows))

@dp.message(F.text.regexp(r"^(فعال‌سازی کمپین|خاموش‌کردن کمپین|حذف کمپین) \d+$"))
async def campaign_action(m:Message):
    if not db.is_privileged(m.from_user.id): return
    action,cid_text=m.text.rsplit(" ",1); cid=int(cid_text); c=db.campaign_by_id(cid)
    if not c: await m.answer("کمپین پیدا نشد."); return
    if action=="حذف کمپین": db.delete_campaign(cid); result="حذف شد"
    else: db.set_campaign_active(cid,action=="فعال‌سازی کمپین"); result="به‌روزرسانی شد"
    db.audit(m.from_user.id,"campaign_"+action,"campaign",cid)
    await m.answer(f"کمپین #{cid} {result}.",reply_markup=admin_kb())

@dp.message(Flow.referral_captcha)
async def referral_captcha_answer(m:Message,state:FSMContext):
    d=await state.get_data()
    if (m.text or "").strip()==d.get("ref_answer"):
        db.set_referral_valid(m.from_user.id,True)
        referral=db.referral_by_invitee(m.from_user.id)
        await state.clear()
        await m.answer("پاسخ صحیح بود؛ دعوت شما با موفقیت ثبت شد.",reply_markup=home(m.from_user.id))
        if referral:
            await bot.send_message(referral['inviter_id'], f"{custom_emoji('5823698361697440934','✅')} همچین مرحله کپچا را با موفیقت پشت سر گذاشت", parse_mode="HTML")
            await bot.send_message(referral['inviter_id'], f"{custom_emoji('5823678145286382134','🎉')} تبریک میگم به عنوان رفرال تو ثبت شد", parse_mode="HTML")
    else:
        await m.answer("پاسخ صحیح نیست. برای دریافت لینک دعوت، دوباره از دعوت‌کننده لینک را باز کنید.",reply_markup=home(m.from_user.id))
        await state.clear()

@dp.message(F.text=="کمپین")
async def referral_home(m:Message):
    camp=db.active_campaign(); total,valid=db.referral_stats(m.from_user.id)
    link=f"https://t.me/{(await bot.get_me()).username}?start=ref_{m.from_user.id}"
    if camp:
        rich_payload = {
            "is_rtl": True,
            "blocks": [
                {"type": "heading", "size": 1, "text": {"type": "bold", "text": str(camp['title'])}},
                {"type": "paragraph", "text": f"🎁 جایزه کمپین: {camp['prize']}"},
                {"type": "paragraph", "text": "🔗 لینک اختصاصی شما:"},
                {"type": "paragraph", "text": {"type": "code", "text": link}},
                {"type": "paragraph", "text": "👥 دوستانتان را دعوت کنید تا در کمپین شرکت کنید."}
            ]
        }
        try:
            timeout = aiohttp.ClientTimeout(total=25)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(f"https://api.telegram.org/bot{TOKEN}/sendRichMessage", json={"chat_id": m.chat.id, "rich_message": rich_payload, "reply_markup": kb([["وضعیت من","لیدربورد"],["منوی اصلی"]]).model_dump(exclude_none=True)}) as response:
                    result = await response.json(content_type=None)
            if not result.get("ok"):
                raise RuntimeError(result.get("description", "sendRichMessage failed"))
        except Exception as exc:
            log.warning("Campaign rich message failed: %s", exc)
            body=f"🎁 <b>{esc(camp['title'])}</b>\n🤝 {esc(camp['prize'])}\n\n🔗 لینک اختصاصی شما:\n<code>{esc(link)}</code>\n👥 دوستانتان را دعوت کنید تا در کمپین شرکت کنید."
            await m.answer(body,parse_mode="HTML",reply_markup=kb([["وضعیت من","لیدربورد"],["منوی اصلی"]]))
    else:
        body=f"🤝 سیستم دعوت همیشه فعال است؛ ℹ️ در حال حاضر کمپین فعالی نداریم.\n🔗 لینک اختصاصی شما:\n<code>{esc(link)}</code>"
        await m.answer(body,parse_mode="HTML",reply_markup=kb([["وضعیت من","لیدربورد"],["منوی اصلی"]]))

@dp.message(F.text=="وضعیت من")
async def referral_status(m:Message):
    total,valid=db.referral_stats(m.from_user.id); rank=db.referral_rank(m.from_user.id)
    await m.answer(f"{custom_emoji('5823493629196375797','👥')} دعوت‌های ثبت‌شده: {total}\n{custom_emoji('5821293029687825738','✅')} دعوت‌های معتبر کمپین: {valid}\n{custom_emoji('5823612273372959359','🏆')} رتبه فعلی: {rank or '—'}",parse_mode="HTML",reply_markup=kb([["کمپین","لیدربورد"],["منوی اصلی"]]))

@dp.message(F.text=="لیدربورد")
async def referral_board(m:Message):
    rows=db.referral_leaderboard(20)
    if not rows: await m.answer("هنوز دعوت معتبری ثبت نشده.",reply_markup=kb([["کمپین","وضعیت من"],["منوی اصلی"]])); return
    table=[[i,("@"+r['username']) if r['username'] else (r['first_name'] or str(r['inviter_id'])),r['n']] for i,r in enumerate(rows,1)]
    await send_rich_table(m.chat.id,"لیدربورد دعوت‌ها",["رتبه","کاربر","دعوت معتبر"],table,reply_markup=kb([["کمپین","وضعیت من"],["منوی اصلی"]]))

@dp.message(F.text=="جوین اجباری")
async def mandatory_admin(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    channels=db.mandatory_channels()
    status=db.setting("force_join_enabled","0")=="1"
    await m.answer(f"جوین اجباری: {'روشن' if status else 'خاموش'}\nتعداد کانال‌ها: {len(channels)}",reply_markup=kb([["روشن‌کردن جوین اجباری","خاموش‌کردن جوین اجباری"],["افزودن کانال اجباری","فهرست کانال‌های اجباری"],["منوی مدیریت"]]))

@dp.message(F.text.in_({"روشن‌کردن جوین اجباری","خاموش‌کردن جوین اجباری"}))
async def mandatory_toggle(m:Message):
    if not db.is_privileged(m.from_user.id): return
    db.set_setting("force_join_enabled","1" if m.text=="روشن‌کردن جوین اجباری" else "0")
    await m.answer("تنظیم جوین اجباری ذخیره شد.",reply_markup=admin_kb())

@dp.message(F.text=="افزودن کانال اجباری")
async def mandatory_add_start(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    await state.set_state(Flow.mandatory_chat); await m.answer("شناسه عددی یا @username کانال را بفرستید. ربات باید در کانال ادمین باشد:")

@dp.message(Flow.mandatory_chat)
async def mandatory_chat_save(m:Message,state:FSMContext):
    chat_ref=(m.text or "").strip()
    if not (chat_ref.startswith("@") or re.fullmatch(r"-?\d+",chat_ref)):
        await m.answer("شناسه معتبر نیست. لطفاً @username یا شناسه عددی کانال را ارسال کنید:")
        return
    try:
        chat=await bot.get_chat(chat_ref)
        bot_member=await bot.get_chat_member(chat.id,(await bot.get_me()).id)
        if bot_member.status not in ("administrator","creator"):
            await m.answer("ربات باید ابتدا در کانال ادمین شود؛ سپس شناسه را دوباره ارسال کنید:")
            return
    except Exception:
        await m.answer("کانال پیدا نشد یا ربات به آن دسترسی ندارد. شناسه و ادمین‌بودن ربات را بررسی و دوباره ارسال کنید:")
        return
    await state.update_data(m_chat=chat_ref); await state.set_state(Flow.mandatory_title); await m.answer("نام نمایشی کانال را وارد کنید:")

@dp.message(Flow.mandatory_title)
async def mandatory_title_save(m:Message,state:FSMContext):
    await state.update_data(m_title=(m.text or "")[:80]); await state.set_state(Flow.mandatory_url); await m.answer("لینک عضویت کانال را ارسال کنید:")

@dp.message(Flow.mandatory_url)
async def mandatory_url_save(m:Message,state:FSMContext):
    url=(m.text or "").strip()
    if not (url.startswith("https://t.me/") or url.startswith("http://t.me/")): await m.answer("لینک t.me معتبر ارسال کنید."); return
    d=await state.get_data(); cid=db.add_mandatory_channel(d['m_chat'],d['m_title'],url)
    await state.clear(); await m.answer(f"کانال اجباری #{cid} ثبت شد.",reply_markup=admin_kb())

@dp.message(F.text=="فهرست کانال‌های اجباری")
async def mandatory_list(m:Message):
    if not db.is_privileged(m.from_user.id): return
    rows=db.mandatory_channels()
    if not rows: await m.answer("کانال اجباری ثبت نشده."); return
    for x in rows: await m.answer(f"#{x['id']} {esc(x['title'])}\n{esc(x['join_url'])}",parse_mode="HTML",reply_markup=kb([[f"حذف کانال اجباری {x['id']}"]]))

@dp.message(F.text.regexp(r"^حذف کانال اجباری \d+$"))
async def mandatory_remove(m:Message):
    if not db.is_privileged(m.from_user.id): return
    cid=int(m.text.rsplit(" ",1)[1]); db.remove_mandatory_channel(cid); await m.answer("کانال حذف شد.",reply_markup=admin_kb())

@dp.message(F.text=="مدیریت مدیران")
async def manage_admins(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): await m.answer("دسترسی کافی ندارید."); return
    await state.clear(); await m.answer("مدیریت دسترسی مدیران:",reply_markup=kb([["افزودن ادمین","حذف ادمین"],["منوی مدیریت"]]))

@dp.message(F.text=="افزودن ادمین")
async def add_admin_start(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    await state.set_state(Flow.add_admin_id); await m.answer("شناسه عددی تلگرام مدیر جدید را ارسال کنید:")

@dp.message(F.text=="حذف ادمین")
async def remove_admin_button(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    await state.set_state(Flow.remove_admin_id); await m.answer("شناسه عددی مدیر برای غیرفعال‌سازی را ارسال کنید:")

@dp.message(Command("removeadmin"))
async def remove_admin_start(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    await state.set_state(Flow.remove_admin_id); await m.answer("شناسه عددی مدیر برای غیرفعال‌سازی را ارسال کنید:")
@dp.message(Flow.add_admin_id)
async def add_admin_handler(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    try: uid=int(m.text)
    except: await m.answer("شناسه باید عددی باشد."); return
    if uid in (OWNER_ID,DEVELOPER_ID): await m.answer("این شناسه از قبل نقش ویژه دارد."); return
    db.add_admin(uid,"admin"); db.audit(m.from_user.id,"admin_added","user",uid)
    await state.clear(); await m.answer(f"مدیر {uid} اضافه شد.",reply_markup=admin_kb())
@dp.message(Flow.remove_admin_id)
async def remove_admin_handler(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    try: uid=int(m.text)
    except: await m.answer("شناسه باید عددی باشد."); return
    db.remove_admin(uid); db.audit(m.from_user.id,"admin_removed","user",uid)
    await state.clear(); await m.answer(f"مدیر {uid} غیرفعال شد.",reply_markup=admin_kb())

@dp.message(F.text=="مدیریت کاربران")
async def user_admin_start(m:Message,state:FSMContext):
    if not db.is_staff(m.from_user.id): return
    await state.set_state(Flow.user_lookup); await m.answer("شناسه عددی یا نام کاربری کاربر را ارسال کنید:")
@dp.message(Flow.user_lookup)
async def user_admin_lookup(m:Message,state:FSMContext):
    if not db.is_staff(m.from_user.id): return
    u=db.find_user((m.text or '').strip())
    if not u: await m.answer("کاربر با این شناسه یا نام کاربری پیدا نشد."); return
    uid=u['id']
    await state.clear()
    await state.update_data(managed_user_id=uid)
    await send_rich_table(m.chat.id,"مدیریت کاربر",["عنوان","مقدار"],[["شناسه",uid],["نام",u['first_name'] or '-'],["نام کاربری",('@'+u['username']) if u['username'] else '-'],["نقش",u['role']],["موجودی TON",f"{float(u['balance_ton'] or 0):.3f}"],["وضعیت حساب",'مسدود' if u['blocked'] else 'فعال'],["علت مسدودی",u['block_reason'] or '-']],reply_markup=kb([["افزایش موجودی","کاهش موجودی"],["مسدودسازی","رفع مسدودسازی"],["سفارش‌های کاربر","تراکنش‌های کاربر"],["مدیریت کاربران","منوی مدیریت"]]))

@dp.message(Command("add"))
async def command_add_balance(m:Message):
    if not db.is_privileged(m.from_user.id): await m.answer("دسترسی کافی ندارید."); return
    parts=(m.text or "").split()
    if len(parts)!=3: await m.answer("فرمت صحیح: <code>/add 10 5269896</code>",parse_mode="HTML"); return
    try: amount=float(parts[1].replace(",","")); assert amount>0
    except Exception: await m.answer("مبلغ باید عددی و بیشتر از صفر باشد."); return
    target=db.find_user(parts[2])
    if not target: await m.answer("کاربر پیدا نشد. کاربر باید حداقل یک‌بار ربات را Start کرده باشد."); return
    result=db.adjust_ton_balance(target['id'],amount,'adjustment',m.from_user.id,'افزایش موجودی توسط مدیریت')
    db.audit(m.from_user.id,'balance_added','user',target['id'],{'amount':amount,'currency':'TON'})
    await send_report(f"{custom_emoji('5872872125169146997','💎')} <b>شارژ دستی کیف پول</b>\nکاربر: {user_mention(target['id'],target['first_name'],target['username'])}\nمبلغ: <b>+{amount:g} TON</b>\nمدیر: <code>{m.from_user.id}</code>")
    try: await send_wallet_balance_notice(target['id'], amount, added=True)
    except Exception: log.exception("wallet balance increase notification failed")
    await m.answer(f"موجودی کاربر <code>{target['id']}</code> به میزان <b>{amount:g} TON</b> افزایش یافت.",parse_mode="HTML")

@dp.message(Command("sub"))
async def command_sub_balance(m:Message):
    if not db.is_privileged(m.from_user.id): await m.answer("دسترسی کافی ندارید."); return
    parts=(m.text or "").split()
    if len(parts)!=3: await m.answer("فرمت صحیح: <code>/sub 10 5269896</code>",parse_mode="HTML"); return
    try: amount=float(parts[1].replace(",","")); assert amount>0
    except Exception: await m.answer("مبلغ باید عددی و بیشتر از صفر باشد."); return
    target=db.find_user(parts[2])
    if not target: await m.answer("کاربر پیدا نشد."); return
    result=db.adjust_ton_balance(target['id'],amount,'deduction',m.from_user.id,'کاهش موجودی توسط مدیریت')
    if result is False: await m.answer("موجودی TON کاربر برای این کاهش کافی نیست."); return
    db.audit(m.from_user.id,'balance_deducted','user',target['id'],{'amount':amount,'currency':'TON'})
    await send_report(f"{custom_emoji('4990519099055408115','➖')} <b>کسر موجودی کیف پول</b>\nکاربر: {user_mention(target['id'],target['first_name'],target['username'])}\nمبلغ: <b>-{amount:g} TON</b>\nمدیر: <code>{m.from_user.id}</code>")
    try: await send_wallet_balance_notice(target['id'], amount, added=False)
    except Exception: log.exception("wallet balance deduction notification failed")
    await m.answer(f"مبلغ <b>{amount:g} TON</b> از موجودی کاربر کسر شد.",parse_mode="HTML")

@dp.message(Command("block"))
async def command_block_user(m:Message):
    if not db.is_privileged(m.from_user.id): return
    parts=(m.text or "").split(maxsplit=2)
    if len(parts)<2: await m.answer("فرمت: /block 5269896 [علت]"); return
    u=db.find_user(parts[1])
    if not u: await m.answer("کاربر پیدا نشد."); return
    if u['id'] in (OWNER_ID,DEVELOPER_ID): await m.answer("امکان مسدودسازی مالک یا توسعه‌دهنده وجود ندارد."); return
    db.set_user_blocked(u['id'],True,parts[2] if len(parts)>2 else 'مسدودسازی توسط مدیریت')
    db.audit(m.from_user.id,'user_blocked','user',u['id'])
    await m.answer(f"کاربر {u['id']} مسدود شد.")

@dp.message(Command("unblock"))
async def command_unblock_user(m:Message):
    if not db.is_privileged(m.from_user.id): return
    parts=(m.text or "").split()
    if len(parts)!=2: await m.answer("فرمت: /unblock 5269896"); return
    u=db.find_user(parts[1])
    if not u: await m.answer("کاربر پیدا نشد."); return
    db.set_user_blocked(u['id'],False)
    db.audit(m.from_user.id,'user_unblocked','user',u['id'])
    await m.answer(f"کاربر {u['id']} رفع مسدودسازی شد.")

@dp.message(F.text.in_({"افزایش موجودی","کاهش موجودی"}))
async def user_balance_action(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    d=await state.get_data(); uid=d.get('managed_user_id')
    if not uid: await m.answer("ابتدا کاربر را از بخش مدیریت کاربران جست‌وجو کنید."); return
    await state.update_data(balance_action='add' if m.text=='افزایش موجودی' else 'sub')
    await state.set_state(Flow.user_action_amount)
    await m.answer(f"مبلغ به TON را برای {'افزایش' if m.text=='افزایش موجودی' else 'کاهش'} موجودی کاربر {uid} وارد کنید:")

@dp.message(Flow.user_action_amount)
async def user_balance_action_amount(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    d=await state.get_data()
    try: amount=float((m.text or '').replace(',','')); assert amount>0
    except: await m.answer("مبلغ معتبر نیست."); return
    uid=d['managed_user_id']; kind='adjustment' if d['balance_action']=='add' else 'deduction'
    result=db.adjust_ton_balance(uid,amount,kind,m.from_user.id,'تغییر موجودی از پنل مدیریت')
    if result is False: await m.answer("موجودی کاربر کافی نیست."); return
    db.audit(m.from_user.id,'user_balance_changed','user',uid,{'amount':amount,'kind':kind})
    await send_report(f"{custom_emoji('5872872125169146997' if kind=='adjustment' else '4990519099055408115','💎')} <b>تغییر موجودی کیف پول</b>\nکاربر: <code>{uid}</code>\nمبلغ: <b>{'+' if kind=='adjustment' else '-'}{amount:g} TON</b>\nمدیر: <code>{m.from_user.id}</code>")
    await state.clear(); await m.answer("موجودی با موفقیت به‌روزرسانی شد.",reply_markup=admin_kb())
    try: await send_wallet_balance_notice(uid, amount, added=(kind=='adjustment'))
    except Exception: log.exception("wallet adjustment notification failed")

@dp.message(F.text.in_({"مسدودسازی","رفع مسدودسازی"}))
async def user_block_action(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    d=await state.get_data(); uid=d.get('managed_user_id')
    if not uid: await m.answer("ابتدا کاربر را جست‌وجو کنید."); return
    if uid in (OWNER_ID,DEVELOPER_ID): await m.answer("این حساب قابل مسدودسازی نیست."); return
    blocked=m.text=='مسدودسازی'; db.set_user_blocked(uid,blocked,'مسدودسازی از پنل مدیریت' if blocked else '')
    db.audit(m.from_user.id,'user_blocked' if blocked else 'user_unblocked','user',uid)
    await m.answer("کاربر مسدود شد." if blocked else "کاربر رفع مسدودسازی شد.",reply_markup=admin_kb())
    try: await bot.send_message(uid,"دسترسی شما به ربات توسط مدیریت مسدود شد." if blocked else "دسترسی شما به ربات دوباره فعال شد.")
    except Exception: pass

@dp.message(F.text=="سفارش‌های کاربر")
async def admin_user_orders(m:Message,state:FSMContext):
    if not db.is_staff(m.from_user.id): return
    uid=(await state.get_data()).get('managed_user_id')
    if not uid: await m.answer("کاربر انتخاب نشده است."); return
    rows=db.user_order_history(uid)
    if not rows: await m.answer("این کاربر سفارشی ندارد."); return
    await send_rich_table(m.chat.id,f"سفارش‌های کاربر {uid}",["شماره","خدمت","مبلغ","وضعیت"],[[x['order_no'],x['product_title'],f"{x['price']} {x['currency']}",x['status']] for x in rows],reply_markup=admin_kb())

@dp.message(F.text=="تراکنش‌های کاربر")
async def admin_user_wallet(m:Message,state:FSMContext):
    if not db.is_staff(m.from_user.id): return
    uid=(await state.get_data()).get('managed_user_id')
    if not uid: await m.answer("کاربر انتخاب نشده است."); return
    rows=db.wallet_history(uid,50)
    if not rows: await m.answer("تراکنشی ثبت نشده است."); return
    await send_rich_table(m.chat.id,f"تراکنش‌های کاربر {uid}",["شناسه","نوع","مبلغ","واحد","وضعیت"],[[x['id'],x['kind'],x['amount'],x['currency'],x['status']] for x in rows],reply_markup=admin_kb())


async def notify_order_status(order, payment_approved=False):
    order_no=order["order_no"]
    if payment_approved:
        text=(f"{custom_emoji('5823539211684287784','✅')} <b>پرداخت سفارش شما با موفقیت تأیید شد.</b>\n"
              f"{custom_emoji('5823551254772586211','🧾')} شماره سفارش: <code>{esc(order_no)}</code>\n"
              f"{custom_emoji('5823698361697440934','⏳')} وضعیت سفارش: در انتظار اجرا\n"
              f"{custom_emoji('5823664203822536260','❤️')} از اعتماد شما به BoostlyAds سپاسگزاریم.")
        buttons=[[InlineKeyboardButton(text="مشاهده سفارش",callback_data=f"ba:userorder:{order_no}"),InlineKeyboardButton(text="بازگشت به صفحه اصلی",callback_data="ba:userhome")]]
    elif order["status"]=="in_progress":
        text=(f"{custom_emoji('5933702915213496299','⚙️')} <b>سفارش شما وارد مرحله اجرا شد.</b>\n"
              f"{custom_emoji('5823551254772586211','🧾')} شماره سفارش: <code>{esc(order_no)}</code>\n"
              f"{custom_emoji('5823678145286382134','🛠')} تیم ما در حال انجام سفارش شماست.")
        buttons=[[InlineKeyboardButton(text="مشاهده سفارش",callback_data=f"ba:userorder:{order_no}"),InlineKeyboardButton(text="پشتیبانی",url=f"https://t.me/{db.setting('support_username','Parsa_0102').lstrip('@')}")]]
    elif order["status"]=="completed":
        text=(f"{custom_emoji('5461151367559141950','🎉')} <b>سفارش شما با موفقیت تکمیل شد!</b>\n"
              f"{custom_emoji('5823551254772586211','🧾')} شماره سفارش: <code>{esc(order_no)}</code>\n"
              f"{custom_emoji('6007944173703929511','✅')} وضعیت سفارش: تکمیل‌شده\n"
              f"{custom_emoji('5823664203822536260','❤️')} از انتخاب BoostlyAds متشکریم ❤️")
        buttons=[[InlineKeyboardButton(text="مشاهده سفارش",callback_data=f"ba:userorder:{order_no}"),InlineKeyboardButton(text="ثبت سفارش جدید",callback_data="ba:userhome")],[InlineKeyboardButton(text="پشتیبانی",url=f"https://t.me/{db.setting('support_username','Parsa_0102').lstrip('@')}")]]
    else:
        text=f"وضعیت سفارش {esc(order_no)} به‌روزرسانی شد: {esc(order['status'])}"
        buttons=[[InlineKeyboardButton(text="مشاهده سفارش",callback_data=f"ba:userorder:{order_no}")]]
    await bot.send_message(order["user_id"],text,reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),parse_mode="HTML")

@dp.callback_query(F.data.startswith("ba:userorder:"))
async def user_order_button(cq:CallbackQuery):
    order_no=cq.data.split(":",2)[2]; o=db.get_order(order_no)
    if not o or o["user_id"]!=cq.from_user.id:
        await cq.answer("این سفارش متعلق به شما نیست.",show_alert=True); return
    details=json.loads(o["details"] or "{}")
    status_names={"awaiting_payment":"در انتظار پرداخت","payment_under_review":"در انتظار بررسی","queued":"در انتظار اجرا","in_progress":"در حال اجرا","completed":"تکمیل‌شده","cancelled":"لغوشده","payment_rejected":"پرداخت ردشده"}
    body=(f"<b>جزئیات سفارش {esc(order_no)}</b>\nخدمت: {esc(o['product_title'])}\nپکیج: {esc(o['package_title'])}\n"
          f"مبلغ: {esc(o['price'])} {esc(o['currency'])}\nوضعیت: {status_names.get(o['status'],esc(o['status']))}\n"
          f"مقصد: {esc(details.get('target_link','-'))}")
    await cq.message.answer(body,parse_mode="HTML",reply_markup=kb([["سفارش‌های من"],["منوی اصلی"]]))
    await cq.answer()

@dp.callback_query(F.data=="ba:userhome")
async def user_home_button(cq:CallbackQuery):
    await cq.message.answer("منوی اصلی:",reply_markup=home(cq.from_user.id)); await cq.answer()

@dp.message(F.text.startswith("وضعیت "))
async def status_prompt(m:Message,state:FSMContext):
    if not db.is_staff(m.from_user.id): return
    order_no=m.text.replace("وضعیت ","",1).strip()
    if not db.get_order(order_no): await m.answer("سفارش پیدا نشد."); return
    await state.clear()
    await m.answer(f"وضعیت سفارش {order_no} را انتخاب کنید:",reply_markup=kb([[f"شروع اجرای {order_no}"],[f"تکمیل سفارش {order_no}"],[f"لغو سفارش {order_no}"],["منوی مدیریت"]]))
@dp.message(F.text.regexp(r"^(شروع اجرای|تکمیل سفارش|لغو سفارش) BA"))
async def status_change_button(m:Message):
    if not db.is_staff(m.from_user.id): return
    action,order_no=m.text.split(" ",1); new_status={"شروع اجرای":"in_progress","تکمیل سفارش":"completed","لغو سفارش":"cancelled"}[action]
    o=db.set_order_status(order_no,new_status,"لغو توسط مدیریت" if new_status=="cancelled" else None)
    if not o: await m.answer("سفارش پیدا نشد."); return
    await notify_order_status(o)
    db.audit(m.from_user.id,"order_status_changed","order",order_no,{"status":new_status})
    await m.answer("وضعیت سفارش به‌روزرسانی شد.",reply_markup=admin_kb())

@dp.message(F.text=="مدیریت بونوس")
async def bonus_admin(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    await state.clear()
    await m.answer("<b>مدیریت بونوس</b>",parse_mode="HTML",reply_markup=kb([["ایجاد بونوس"],["فهرست بونوس‌ها"],["منوی مدیریت"]]))

@dp.message(F.text=="ایجاد بونوس")
async def bonus_create_start(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    await state.set_state(Flow.bonus_title)
    await m.answer(f"{custom_emoji('4990247536863216681','🎁')} <b>نام بونوس را وارد کنید:</b>",parse_mode="HTML",reply_markup=kb([["لغو","منوی مدیریت"]]))

@dp.message(Flow.bonus_title)
async def bonus_title_input(m:Message,state:FSMContext):
    if m.text in ("لغو","منوی مدیریت"): await state.clear(); await m.answer("لغو شد.",reply_markup=admin_kb()); return
    title=(m.text or "").strip()
    if not title: await m.answer("نام بونوس را وارد کنید."); return
    await state.update_data(bonus_title=title[:100]); await state.set_state(Flow.bonus_amount)
    await m.answer(f"{custom_emoji('5873230707693723886','💰')} <b>مبلغ بونوس به TON را وارد کنید:</b>",parse_mode="HTML")

@dp.message(Flow.bonus_amount)
async def bonus_amount_input(m:Message,state:FSMContext):
    try:
        amount=float((m.text or "").replace(',','.'))
        if not (0 < amount <= 100000000): raise ValueError()
    except Exception: await m.answer("مبلغ معتبر و بزرگ‌تر از صفر وارد کنید."); return
    await state.update_data(bonus_amount=amount); await state.set_state(Flow.bonus_capacity)
    await m.answer(f"{custom_emoji('5823638846335620397','👥')} <b>چند کاربر بتوانند این بونوس را دریافت کنند؟</b>",parse_mode="HTML")

@dp.message(Flow.bonus_capacity)
async def bonus_capacity_input(m:Message,state:FSMContext):
    try:
        capacity=int(m.text)
        if not 1<=capacity<=1000000: raise ValueError()
    except Exception: await m.answer("ظرفیت را به‌صورت عددی بین ۱ تا ۱٬۰۰۰٬۰۰۰ وارد کنید."); return
    await state.update_data(bonus_capacity=capacity); await state.set_state(Flow.bonus_start)
    await m.answer(f"{custom_emoji('4990533856563036953','🗓️')} <b>زمان شروع را به وقت ایران وارد کنید:</b>\nفرمت: <code>YYYY-MM-DD HH:MM</code> یا «اکنون»",parse_mode="HTML",reply_markup=kb([["اکنون"],["لغو"]]))

@dp.message(Flow.bonus_start)
async def bonus_start_input(m:Message,state:FSMContext):
    from zoneinfo import ZoneInfo
    raw=(m.text or "").strip()
    try:
        dt=datetime.now(ZoneInfo("Asia/Tehran")) if raw=="اکنون" else datetime.strptime(raw,"%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("Asia/Tehran"))
        start_utc=dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    except Exception: await m.answer("زمان را با فرمت YYYY-MM-DD HH:MM وارد کنید یا «اکنون» را بزنید."); return
    await state.update_data(bonus_start=start_utc); await state.set_state(Flow.bonus_end)
    await m.answer(f"{custom_emoji('4990533856563036953','⏳')} <b>زمان پایان را به وقت ایران وارد کنید:</b>\nفرمت: <code>YYYY-MM-DD HH:MM</code> یا «بدون انقضا»",parse_mode="HTML",reply_markup=kb([["بدون انقضا"],["لغو"]]))

@dp.message(Flow.bonus_end)
async def bonus_end_input(m:Message,state:FSMContext):
    from zoneinfo import ZoneInfo
    raw=(m.text or "").strip()
    if raw=="لغو": await state.clear(); await m.answer("لغو شد.",reply_markup=admin_kb()); return
    try:
        end_utc="" if raw=="بدون انقضا" else datetime.strptime(raw,"%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("Asia/Tehran")).astimezone(timezone.utc).isoformat(timespec="seconds")
        d=await state.get_data()
        if end_utc and end_utc<=d['bonus_start']: raise ValueError()
    except Exception: await m.answer("زمان پایان معتبر نیست یا باید بعد از زمان شروع باشد."); return
    token=uuid.uuid4().hex[:20]
    bonus=db.create_bonus(d['bonus_title'],d['bonus_amount'],d['bonus_capacity'],d['bonus_start'],end_utc,token)
    me=await bot.get_me(); link=f"https://t.me/{me.username}?start=bonus_{bonus['id']}_{token}"
    await state.clear()
    await m.answer(f"{custom_emoji('4990247536863216681','🎁')} <b>بونوس ساخته شد.</b>\nنام: <b>{esc(bonus['title'])}</b>\n{custom_emoji('5873230707693723886','💰')} مبلغ هر نفر: <b>{bonus['amount']:g} TON</b>\n{custom_emoji('5823638846335620397','👥')} ظرفیت: <b>{bonus['capacity']}</b> نفر\n{custom_emoji('6008124493610885197','🔗')} لینک اختصاصی:\n<code>{link}</code>",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="انتشار لینک بونوس",url=link)]]))

@dp.message(F.text=="فهرست بونوس‌ها")
async def bonus_list(m:Message):
    if not db.is_privileged(m.from_user.id): return
    rows=db.list_bonuses()
    if not rows: await m.answer("هنوز بونوسی ساخته نشده.",reply_markup=admin_kb()); return
    for b in rows:
        active=bool(b['active']) and (not b['end_at'] or b['end_at']>=datetime.now(timezone.utc).isoformat(timespec='seconds'))
        toggle_row=[f"غیرفعال‌کردن بونوس {b['id']}"] if b['active'] else [f"فعال‌کردن بونوس {b['id']}"]
        markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="مشاهده برندگان این بونوس",callback_data=f"ba:bonus:winners:{b['id']}")],
            [InlineKeyboardButton(text=toggle_row[0],callback_data=f"ba:bonus:toggle:{b['id']}:{0 if b['active'] else 1}")]
        ])
        await m.answer(f"{custom_emoji('4990247536863216681','🎁')} <b>{esc(b['title'])}</b>\nمبلغ: <b>{b['amount']:g} TON</b>\nظرفیت: {b['claimed_count']} / {b['capacity']}\nوضعیت: {'فعال' if active else 'غیرفعال/تمام‌شده'}\nشناسه: <code>#{b['id']}</code>",parse_mode="HTML",reply_markup=markup)

@dp.callback_query(F.data.startswith("ba:bonus:winners:"))
async def bonus_winners_callback(cq:CallbackQuery):
    if not db.is_privileged(cq.from_user.id):
        await cq.answer("دسترسی ندارید.",show_alert=True); return
    bid=int(cq.data.rsplit(":",1)[1])
    bonus=db.bonus_by_id(bid)
    if not bonus:
        await cq.answer("بونوس پیدا نشد.",show_alert=True); return
    winners=db.bonus_claimants(bid,100)
    if not winners:
        await cq.message.answer(f"برای بونوس <b>{esc(bonus['title'])}</b> هنوز برنده‌ای ثبت نشده است.",parse_mode="HTML")
    else:
        await cq.message.answer(f"<b>برندگان بونوس: {esc(bonus['title'])}</b>\nتعداد: <b>{len(winners)}</b>",parse_mode="HTML")
        for w in winners:
            who=user_mention(w['user_id'],w['first_name'],w['username'])
            await cq.message.answer(f"{who}\nشناسه: <code>{w['user_id']}</code>\nمبلغ: <b>{float(w['amount']):g} TON</b>\nزمان دریافت: <code>{esc(w['claimed_at'])}</code>",parse_mode="HTML")
    await cq.answer()

@dp.callback_query(F.data.startswith("ba:bonus:toggle:"))
async def bonus_toggle_callback(cq:CallbackQuery):
    if not db.is_privileged(cq.from_user.id):
        await cq.answer("دسترسی ندارید.",show_alert=True); return
    _,_,_,bid,active=cq.data.split(":")
    bonus=db.set_bonus_active(int(bid),int(active)==1)
    if not bonus:
        await cq.answer("بونوس پیدا نشد.",show_alert=True); return
    await cq.message.edit_reply_markup(reply_markup=None)
    await cq.answer("وضعیت بونوس به‌روزرسانی شد.")

@dp.message(F.text.regexp(r"^(فعال‌کردن بونوس|غیرفعال‌کردن بونوس) \d+$"))
async def bonus_toggle(m:Message):
    if not db.is_privileged(m.from_user.id): return
    action,bid=m.text.rsplit(" ",1); b=db.set_bonus_active(int(bid),action=="فعال‌کردن بونوس")
    if not b: await m.answer("بونوس پیدا نشد."); return
    await m.answer("وضعیت بونوس به‌روزرسانی شد.",reply_markup=admin_kb())

@dp.message(Command("backup"))
async def backup(m:Message):
    if not db.is_privileged(m.from_user.id): await m.answer("دسترسی کافی ندارید."); return
    path=db.backup_file()
    try: await m.answer_document(FSInputFile(path,filename="boostly-backup.sqlite3"),caption="نسخه پشتیبان دیتابیس")
    finally:
        try: os.unlink(path)
        except OSError: pass

@dp.message(Flow.channel_reject_reason, F.chat.id==MANAGEMENT_GROUP_ID)
async def channel_reject_reason_input(m:Message,state:FSMContext):
    authorized=db.is_staff(m.from_user.id)
    if not authorized:
        try:
            member=await bot.get_chat_member(MANAGEMENT_GROUP_ID,m.from_user.id)
            authorized=member.status in ("administrator","creator")
        except Exception:
            authorized=False
    if not authorized:
        await state.clear(); return
    reason=(m.text or m.caption or "").strip()
    if len(reason)<3:
        await m.answer("لطفاً دلیل رد را با توضیح کافی ارسال کنید."); return
    d=await state.get_data(); kind=d.get("channel_reject_kind"); rid=int(d.get("channel_reject_id",0))
    if kind=="channel":
        row=db.review_channel(rid,False,m.from_user.id,reason)
        user_id=row['user_id'] if row else None
    else:
        row=db.review_custom_channel(rid,m.from_user.id,"rejected",reason)
        user_id=row['user_id'] if row else None
    if not row:
        await state.clear(); await m.answer("این درخواست قبلاً بررسی شده یا پیدا نشد.",reply_markup=admin_kb()); return
    try:
        await bot.send_message(user_id, f"{custom_emoji('5820953654256997602','❌')} <b>درخواست کانال شما رد شد.</b>\n{custom_emoji('4990182601252668309','📝')} <b>دلیل رد:</b>\n{esc(reason)}",parse_mode="HTML")
    except Exception: log.exception("channel rejection notification failed")
    try:
        await bot.edit_message_reply_markup(MANAGEMENT_GROUP_ID,d.get("channel_reject_group_message_id"),reply_markup=None)
    except Exception: pass
    await send_report(f"{custom_emoji('5820953654256997602','❌')} <b>درخواست کانال رد شد</b>\nکاربر: <code>{user_id}</code>\nشناسه درخواست: <code>#{rid}</code>\n{custom_emoji('4990182601252668309','📝')} دلیل: {esc(reason)}")
    db.audit(m.from_user.id,"channel_rejected_with_reason","channel",rid,{"reason":reason})
    await state.clear(); await m.answer("درخواست رد شد و دلیل برای کاربر ارسال شد.",reply_markup=admin_kb())

# One-tap management actions in the management group (no manual approval text).
@dp.message(F.text=="گیم")
async def game_menu(m:Message):
    if m.chat.type!="private": return
    u=db.user(m.from_user.id)
    score=int(u["game_points"] or 0) if u and "game_points" in u.keys() else 0
    cooldown=int(float(db.setting("game_cooldown_hours","6") or 6))
    await m.answer(f"{custom_emoji('5823698361697440934','🎲')} <b>بخش گیم</b>\n{custom_emoji('5775981206319402773','▶️')} برای شروع بازی دکمه زیر را بزن.\n{custom_emoji('5960608239623082921','🎲')} تاس به‌صورت رایگان پرتاب می‌شود.\nهر کاربر هر <b>{cooldown} ساعت</b> یک‌بار می‌تواند بازی کند.\n\n{custom_emoji('5424767999515040992','⭐')} امتیاز فعلی شما: <b>{score}</b>\nبا ثبت درخواست تبدیل امتیاز، امتیازها برای بررسی مدیر رزرو می‌شوند.",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="شروع بازی",callback_data="ba:game:play")],[InlineKeyboardButton(text="امتیاز من",callback_data="ba:game:score")],[InlineKeyboardButton(text="تبدیل امتیاز به جایزه",callback_data="ba:redeem:create")]]))

@dp.callback_query(F.data.startswith("ba:game:"))
async def game_callback(cq:CallbackQuery):
    if cq.message.chat.type!="private":
        await cq.answer("بازی فقط در گفت‌وگوی خصوصی فعال است.",show_alert=True); return
    if cq.data.endswith(":score"):
        u=db.user(cq.from_user.id); score=int(u["game_points"] or 0) if u else 0
        await cq.answer(f"امتیاز شما: {score}",show_alert=True); return
    wait=db.game_cooldown_remaining(cq.from_user.id)
    if wait>0:
        hours=wait//3600; minutes=(wait%3600)//60
        await cq.answer(f"بازی بعدی شما تا {hours} ساعت و {minutes} دقیقه دیگر فعال می‌شود.",show_alert=True)
        return
    await cq.answer("تاس در حال پرتاب است…")
    try:
        dice=await bot.send_dice(cq.message.chat.id,emoji="🎲")
        face=int(dice.dice.value)
        default={1:0,2:1,3:2,4:3,5:5,6:10}[face]
        reward=int(db.setting(f"game_reward_{face}",str(default)))
        total=db.record_game_play(cq.from_user.id,face,reward)
        if reward>0:
            u=db.user(cq.from_user.id)
            who=esc((u["first_name"] if u else cq.from_user.first_name) or "کاربر")
            username=f"@{esc(u['username'])}" if u and u["username"] else f"<code>{cq.from_user.id}</code>"
            await send_report(f"{custom_emoji('6007844603477106253','🏆')} <b>برنده گیم Boostly</b>\nکاربر: {who} ({username})\nنتیجه تاس: <b>{face}</b>\nامتیاز دریافت‌شده: <b>{reward}</b>\nامتیاز کل: <b>{total}</b>\nزمان: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            result=f"{custom_emoji('5461151367559141950','🎁')} <b>{reward} امتیاز دریافت کردی!</b>"
        else:
            result=f"{custom_emoji('5821003407158154414','🎲')} <b>این بار امتیازی نگرفتی.</b>"
        await bot.send_message(cq.message.chat.id,f"{result}\n{custom_emoji('5424767999515040992','⭐')} امتیاز کل شما: <b>{total}</b>",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="بازی دوباره",callback_data="ba:game:play")],[InlineKeyboardButton(text="امتیاز من",callback_data="ba:game:score")],[InlineKeyboardButton(text="تبدیل امتیاز به جایزه",callback_data="ba:redeem:create")]]))
    except Exception:
        log.exception("game play failed")
        await bot.send_message(cq.message.chat.id,"اجرای بازی با خطا روبه‌رو شد؛ دوباره تلاش کنید.")

@dp.message(F.text=="درخواست تبدیل امتیاز")
async def list_points_redemptions(m:Message):
    if not db.is_privileged(m.from_user.id): return
    rows=db.pending_point_redemptions(40)
    if not rows:
        await m.answer("در حال حاضر درخواست تبدیل امتیازِ در انتظار بررسی وجود ندارد.",reply_markup=admin_kb()); return
    await m.answer(f"<b>درخواست‌های تبدیل امتیاز</b>\nتعداد در انتظار بررسی: <b>{len(rows)}</b>",parse_mode="HTML")
    for r in rows:
        who=user_mention(r['user_id'],r['first_name'],r['username'])
        markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="تأیید و انتخاب جایزه خدماتی",callback_data=f"ba:redeem:approve:{r['id']}")],
            [InlineKeyboardButton(text="رد درخواست",callback_data=f"ba:redeem:reject:{r['id']}")]
        ])
        await m.answer(f"درخواست <code>#{r['id']}</code>\nکاربر: {who}\nشناسه: <code>{r['user_id']}</code>\nامتیاز: <b>{r['points']}</b>\nزمان: {esc(r['created_at'])}",parse_mode="HTML",reply_markup=markup)

@dp.callback_query(F.data == "ba:redeem:create")
async def create_points_redemption(cq:CallbackQuery):
    if cq.message.chat.type != "private":
        await cq.answer("این بخش فقط در گفت‌وگوی خصوصی فعال است.", show_alert=True); return
    req = db.create_point_redemption(cq.from_user.id)
    if not req:
        u=db.user(cq.from_user.id); score=int(u["game_points"] or 0) if u else 0
        await cq.answer(f"برای ثبت درخواست حداقل ۵۰ امتیاز لازم است. امتیاز فعلی شما: {score}", show_alert=True); return
    u = db.user(cq.from_user.id)
    name = user_mention(cq.from_user.id, (u["first_name"] if u else cq.from_user.first_name), (u["username"] if u else cq.from_user.username))
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="تأیید و انتخاب جایزه خدماتی", callback_data=f"ba:redeem:approve:{req['id']}")],
        [InlineKeyboardButton(text="رد درخواست", callback_data=f"ba:redeem:reject:{req['id']}")]
    ])
    group_message=await send_group(f"🎁 <b>درخواست تبدیل امتیاز بازی</b>\nدرخواست: <code>#{req['id']}</code>\nکاربر: {name}\nشناسه: <code>{cq.from_user.id}</code>\nامتیاز رزروشده: <b>{req['points']}</b>\n\nپس از تأیید، نوع/جزئیات جایزه خدماتی را وارد کنید.", reply_markup=markup)
    if not group_message:
        db.review_point_redemption(req['id'],False,OWNER_ID)
        await cq.answer("ارسال درخواست به گروه مدیریت ناموفق بود؛ امتیازها برگشت داده شدند.",show_alert=True); return
    await cq.message.answer(f"درخواست شما با شماره <code>#{req['id']}</code> ثبت شد.\n<b>{req['points']}</b> امتیاز برای بررسی رزرو شد. پس از بررسی مدیریت، نتیجه به شما اطلاع داده می‌شود.", parse_mode="HTML")
    await cq.answer("درخواست ثبت شد.")

@dp.callback_query(F.data.startswith("ba:redeem:approve:"))
async def approve_points_redemption(cq:CallbackQuery, state:FSMContext):
    if not db.is_privileged(cq.from_user.id):
        await cq.answer("دسترسی ندارید.", show_alert=True); return
    rid=int(cq.data.rsplit(":",1)[1])
    row=db.review_point_redemption(rid,True,cq.from_user.id)
    if not row:
        await cq.answer("این درخواست قبلاً بررسی شده یا معتبر نیست.", show_alert=True); return
    await state.clear(); await state.update_data(points_redemption_id=rid,points_redemption_user=row['user_id'])
    await state.set_state(Flow.points_reward)
    await cq.message.edit_reply_markup(reply_markup=None)
    await cq.message.answer(f"درخواست #{rid} تأیید شد.\nحالا جزئیات جایزه خدماتی رایگان را بنویسید تا برای کاربر ارسال شود:")
    await cq.answer("تأیید شد.")

@dp.callback_query(F.data.startswith("ba:redeem:reject:"))
async def reject_points_redemption(cq:CallbackQuery):
    if not db.is_privileged(cq.from_user.id):
        await cq.answer("دسترسی ندارید.", show_alert=True); return
    rid=int(cq.data.rsplit(":",1)[1])
    row=db.review_point_redemption(rid,False,cq.from_user.id)
    if not row:
        await cq.answer("این درخواست قبلاً بررسی شده یا معتبر نیست.", show_alert=True); return
    await cq.message.edit_reply_markup(reply_markup=None)
    try: await bot.send_message(row['user_id'], f"درخواست تبدیل امتیاز #{rid} تأیید نشد؛ <b>{row['points']}</b> امتیاز به حساب شما برگشت داده شد.", parse_mode="HTML")
    except Exception: pass
    await cq.answer("رد شد و امتیازها برگشت داده شدند.")

@dp.message(Flow.points_reward)
async def send_points_reward(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    details=(m.text or "").strip()
    if len(details)<3:
        await m.answer("لطفاً جزئیات جایزه خدماتی را واضح‌تر بنویسید."); return
    data=await state.get_data(); rid=int(data["points_redemption_id"]); uid=int(data["points_redemption_user"])
    row=db.fulfill_point_redemption(rid,details)
    if not row:
        await state.clear(); await m.answer("درخواست در وضعیت قابل تحویل نیست."); return
    try:
        await bot.send_message(uid, f"🎁 <b>درخواست جایزه شما تأیید شد!</b>\nشماره درخواست: <code>#{rid}</code>\nامتیاز مصرف‌شده: <b>{row['points']}</b>\n\n<b>جایزه خدماتی شما:</b>\n{esc(details)}\n\nبرای هماهنگی اجرای خدمت با پشتیبانی در ارتباط باشید.", parse_mode="HTML")
    except Exception:
        await m.answer("جایزه ثبت شد، اما ارسال پیام به کاربر ناموفق بود. شناسه کاربر را بررسی کنید.")
    await send_report(f"🎁 <b>تحویل جایزه امتیازی</b>\nدرخواست: <code>#{rid}</code>\nکاربر: <code>{uid}</code>\nامتیاز: <b>{row['points']}</b>\nجایزه خدماتی: {esc(details)}")
    await state.clear(); await m.answer(f"جایزه درخواست #{rid} ثبت و برای کاربر ارسال شد.")

@dp.message(F.text=="تنظیمات ربات")
async def settings_menu(m:Message):
    if not db.is_privileged(m.from_user.id): return
    enabled=db.setting("bot_enabled","1")=="1"
    await m.answer(f"{random_premium_emoji('⚙️')} <b>تنظیمات ربات</b>",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="دکمه‌های صفحه اصلی",callback_data="ba:cfg:home")],[InlineKeyboardButton(text="سرویس‌ها",callback_data="ba:cfg:services")],[InlineKeyboardButton(text="تنظیمات کیف پول",callback_data="ba:cfg:wallet")],[InlineKeyboardButton(text="تنظیم جوایز گیم",callback_data="ba:cfg:game")],[InlineKeyboardButton(text="فاصله زمانی بازی",callback_data="ba:cfg:cooldown")],[InlineKeyboardButton(text="خاموش کردن ربات" if enabled else "روشن کردن ربات",callback_data="ba:cfg:bot")]]))

@dp.callback_query(F.data.startswith("ba:cfg:"))
async def settings_callback(cq:CallbackQuery):
    if not db.is_privileged(cq.from_user.id): await cq.answer("دسترسی ندارید.",show_alert=True); return
    parts=cq.data.split(":")
    if parts[2]=="bot":
        v="0" if db.setting("bot_enabled","1")=="1" else "1"; db.set_setting("bot_enabled",v)
        await cq.message.edit_text("ربات روشن شد." if v=="1" else "ربات خاموش شد؛ فقط مدیران دسترسی دارند.")
        await send_report(f"وضعیت ربات توسط مدیر {cq.from_user.id} به {'فعال' if v=='1' else 'خاموش'} تغییر کرد.")
    elif parts[2]=="home":
        names={"home_group_ads":"تبلیغات گروه","home_channel_ads":"تبلیغ کانال","home_giveaway":"تبلیغات گیووای","home_submit_channel":"ثبت کانال","home_orders":"سفارش‌های من","home_profile":"حساب کاربری","home_campaign":"کمپین","home_support":"پشتیبانی","home_help":"راهنما","home_withdraw":"برداشت از کیف پول","home_game":"گیم","home_giveaways_menu":"گیووی‌ها"}
        rows=[[InlineKeyboardButton(text=("🟢 " if db.setting(k,"1")=="1" else "⚫ ")+v,callback_data="ba:cfg:toggle:"+k)] for k,v in names.items()]
        rows.append([InlineKeyboardButton(text="بازگشت",callback_data="ba:cfg:back")]); await cq.message.edit_text("نمایش دکمه‌های صفحه اصلی:",reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    elif parts[2]=="toggle":
        k=parts[3]; v="0" if db.setting(k,"1")=="1" else "1"; db.set_setting(k,v); db.audit(cq.from_user.id,"home_button_toggle","settings",k,{"enabled":v})
        await cq.answer("ذخیره شد."); await cq.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=("🟢 " if db.setting(key,"1")=="1" else "⚫ ")+label,callback_data="ba:cfg:toggle:"+key)] for key,label in {"home_group_ads":"تبلیغات گروه","home_channel_ads":"تبلیغ کانال","home_giveaway":"تبلیغات گیووای","home_submit_channel":"ثبت کانال","home_orders":"سفارش‌های من","home_profile":"حساب کاربری","home_campaign":"کمپین","home_support":"پشتیبانی","home_help":"راهنما","home_withdraw":"برداشت از کیف پول","home_game":"گیم","home_giveaways_menu":"گیووی‌ها"}.items()]+[[InlineKeyboardButton(text="بازگشت",callback_data="ba:cfg:back")]])); return
    elif parts[2]=="wallet":
        md=db.setting("wallet_min_deposit","0.1"); mw=db.setting("wallet_min_withdrawal","0.1")
        await cq.message.edit_text(f"{custom_emoji('5823698361697440934','💼')} <b>تنظیمات کیف پول</b>\n{custom_emoji('5443127283898405358','📥')} حداقل واریز: <b>{esc(md)} TON</b>\n\n{custom_emoji('5445355530111437729','📤')} حداقل برداشت: <b>{esc(mw)} TON</b>",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="تغییر حداقل واریز",callback_data="ba:cfg:setdeposit")],[InlineKeyboardButton(text="تغییر حداقل برداشت",callback_data="ba:cfg:setwithdraw")],[InlineKeyboardButton(text="بازگشت",callback_data="ba:cfg:back")]]))
    elif parts[2] in ("setdeposit","setwithdraw"):
        target="wallet_min_deposit" if parts[2]=="setdeposit" else "wallet_min_withdrawal"
        await cq.message.answer("مقدار حداقل را به TON و به‌صورت عدد مثبت ارسال کنید:")
        await cq.message.answer("پس از ارسال مقدار، ذخیره می‌شود.")
        await cq.message.edit_reply_markup(reply_markup=None)
        # The next private/admin message is collected through the matching FSM state.
        await dp.fsm.get_context(bot, cq.message.chat.id, cq.from_user.id).set_state(Flow.wallet_min_deposit if target=="wallet_min_deposit" else Flow.wallet_min_withdrawal)
    elif parts[2]=="game":
        rows=[]
        for face in range(1,7):
            reward=db.setting(f"game_reward_{face}",str({1:0,2:1,3:2,4:3,5:5,6:10}[face]))
            rows.append([InlineKeyboardButton(text=f"تاس {face} ← {reward} امتیاز",callback_data=f"ba:cfg:reward:{face}")])
        rows.append([InlineKeyboardButton(text="آمار بازی",callback_data="ba:cfg:gamestats")])
        rows.append([InlineKeyboardButton(text="بازگشت",callback_data="ba:cfg:back")])
        await cq.message.edit_text("<b>جوایز گیم</b>\nبرای تغییر امتیاز هر نتیجه تاس، آن را انتخاب کنید. امتیازها به‌صورت خودکار پولی نمی‌شوند؛ درخواست جایزه خدماتی از پنل مدیریت بررسی می‌شود.",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    elif parts[2]=="cooldown":
        current=db.setting("game_cooldown_hours","6")
        await cq.message.answer(f"فاصله فعلی بین بازی‌ها: {current} ساعت\nعدد ساعت (۱ تا ۷۲۰) را ارسال کنید:")
        await dp.fsm.get_context(bot, cq.message.chat.id, cq.from_user.id).set_state(Flow.game_cooldown)
        await cq.message.edit_reply_markup(reply_markup=None)
    elif parts[2]=="gamestats":
        stats=db.game_stats()
        await cq.message.answer(f"<b>آمار گیم</b>\nتعداد بازی‌ها: {stats['plays']}\nبردهای امتیازی: {stats['winners']}\nکل امتیازهای توزیع‌شده: {stats['points']}",parse_mode="HTML")
    elif parts[2]=="reward":
        face=int(parts[3])
        await cq.message.answer(f"تعداد امتیاز نتیجه تاس {face} را به‌صورت عدد صحیح صفر یا بیشتر ارسال کنید:")
        ctx=dp.fsm.get_context(bot, cq.message.chat.id, cq.from_user.id)
        await ctx.update_data(game_reward_face=face)
        await ctx.set_state(Flow.game_reward)
        await cq.message.edit_reply_markup(reply_markup=None)
    elif parts[2]=="services":
        with db.conn() as c: cats=c.execute("SELECT * FROM categories ORDER BY id").fetchall(); prods=c.execute("SELECT p.*,c.title cat FROM products p JOIN categories c ON c.id=p.category_id ORDER BY p.id").fetchall()
        rows=[[InlineKeyboardButton(text=("🟢 " if x['active'] else "⚫ ")+x['title'],callback_data=f"ba:cfg:cat:{x['id']}")] for x in cats]
        rows += [[InlineKeyboardButton(text=("🟢 " if x['active'] else "⚫ ")+x['cat']+" / "+x['title'],callback_data=f"ba:cfg:prod:{x['id']}")] for x in prods]
        rows.append([InlineKeyboardButton(text="بازگشت",callback_data="ba:cfg:back")]); await cq.message.edit_text("دسته یا سرویس را برای تغییر وضعیت انتخاب کنید:",reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    elif parts[2] in ("cat","prod"):
        table="categories" if parts[2]=="cat" else "products"; ident=int(parts[3])
        with db.conn() as c:
            r=c.execute(f"SELECT active FROM {table} WHERE id=?",(ident,)).fetchone()
            if r: c.execute(f"UPDATE {table} SET active=? WHERE id=?",(0 if r['active'] else 1,ident))
        with db.conn() as c:
            cats=c.execute("SELECT * FROM categories ORDER BY id").fetchall()
            prods=c.execute("SELECT p.*,c.title cat FROM products p JOIN categories c ON c.id=p.category_id ORDER BY p.id").fetchall()
        rows=[[InlineKeyboardButton(text=("🟢 " if x['active'] else "⚫ ")+x['title'],callback_data=f"ba:cfg:cat:{x['id']}")] for x in cats]
        rows += [[InlineKeyboardButton(text=("🟢 " if x['active'] else "⚫ ")+x['cat']+" / "+x['title'],callback_data=f"ba:cfg:prod:{x['id']}")] for x in prods]
        rows.append([InlineKeyboardButton(text="بازگشت",callback_data="ba:cfg:back")])
        await cq.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)); await cq.answer("وضعیت ذخیره شد.")
    elif parts[2]=="back":
        await cq.message.edit_text("تنظیمات ربات",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="دکمه‌های صفحه اصلی",callback_data="ba:cfg:home")],[InlineKeyboardButton(text="سرویس‌ها",callback_data="ba:cfg:services")],[InlineKeyboardButton(text="تنظیمات کیف پول",callback_data="ba:cfg:wallet")],[InlineKeyboardButton(text="تنظیم جوایز گیم",callback_data="ba:cfg:game")],[InlineKeyboardButton(text="فاصله زمانی بازی",callback_data="ba:cfg:cooldown")],[InlineKeyboardButton(text="خاموش/روشن کردن ربات",callback_data="ba:cfg:bot")]]))
    await cq.answer()

@dp.message(Flow.wallet_min_deposit)
async def save_wallet_min_deposit(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): await state.clear(); return
    try: value=float((m.text or "").replace(",", ".")); assert value>0
    except Exception: await m.answer("عدد معتبر و بزرگ‌تر از صفر وارد کنید."); return
    db.set_setting("wallet_min_deposit",value); await state.clear()
    await m.answer(f"حداقل واریز روی {value:g} TON ذخیره شد.",reply_markup=admin_kb())

@dp.message(Flow.wallet_min_withdrawal)
async def save_wallet_min_withdrawal(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): await state.clear(); return
    try: value=float((m.text or "").replace(",", ".")); assert value>0
    except Exception: await m.answer("عدد معتبر و بزرگ‌تر از صفر وارد کنید."); return
    db.set_setting("wallet_min_withdrawal",value); await state.clear()
    await m.answer(f"حداقل برداشت روی {value:g} TON ذخیره شد.",reply_markup=admin_kb())

@dp.message(Flow.game_cooldown)
async def save_game_cooldown(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): await state.clear(); return
    try:
        value=int((m.text or "").strip())
        if not 1 <= value <= 720: raise ValueError
    except Exception:
        await m.answer("عدد صحیح بین ۱ تا ۷۲۰ ساعت وارد کنید."); return
    db.set_setting("game_cooldown_hours",value); await state.clear()
    await m.answer(f"فاصله بین بازی‌ها روی {value} ساعت تنظیم شد.",reply_markup=admin_kb())

@dp.message(Flow.game_reward)
async def save_game_reward(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): await state.clear(); return
    try: value=int((m.text or "").strip()); assert value>=0
    except Exception: await m.answer("فقط عدد صحیح صفر یا بیشتر وارد کنید."); return
    data=await state.get_data(); face=int(data["game_reward_face"])
    db.set_setting(f"game_reward_{face}",value); await state.clear()
    await m.answer(f"جایزه تاس {face} روی {value} امتیاز ذخیره شد.",reply_markup=admin_kb())

@dp.message(F.text.regexp(r"(?i)^/view(?:@\w+)?(?:\s+.+)?$"))
async def command_view(m:Message):
    if not db.is_privileged(m.from_user.id): return
    a=(m.text or "").split(maxsplit=1)
    if len(a)<2: await m.answer("فرمت: /view آیدی یا یوزرنیم"); return
    u=db.find_user(a[1]);
    if not u: await m.answer("کاربر پیدا نشد."); return
    with db.conn() as c:
        orders=c.execute("SELECT COUNT(*) n FROM orders WHERE user_id=?",(u['id'],)).fetchone()['n']; paid=c.execute("SELECT COALESCE(SUM(CAST(price AS REAL)),0) n FROM orders WHERE user_id=? AND payment_status='paid'",(u['id'],)).fetchone()['n']; ledger=c.execute("SELECT COUNT(*) n FROM wallet_ledger WHERE user_id=?",(u['id'],)).fetchone()['n']; refs=c.execute("SELECT COUNT(*) n FROM referrals WHERE inviter_id=?",(u['id'],)).fetchone()['n']; bonus=c.execute("SELECT COUNT(*) n FROM bonus_claims WHERE user_id=?",(u['id'],)).fetchone()['n']; wd=c.execute("SELECT COALESCE(SUM(amount),0) n FROM wallet_ledger WHERE user_id=? AND kind='withdrawal' AND status='approved'",(u['id'],)).fetchone()['n']
    await m.answer(f"<b>پرونده کاربر</b>\nشناسه: <code>{u['id']}</code>\nنام: {esc(u['first_name'])}\nیوزرنیم: @{esc(u['username'] or '-')}\nنقش: {esc(u['role'])}\nعضویت: {esc(u['created_at'])}\nوضعیت: {'مسدود' if u['blocked'] else 'فعال'}\nموجودی TON: {float(u['balance_ton'] or 0):g}\nسفارش‌ها: {orders}\nپرداخت‌ها: {paid:g}\nبرداشت تأییدشده: {wd:g} TON\nتراکنش‌ها: {ledger}\nدعوت‌شدگان: {refs}\nبونوس‌ها: {bonus}",parse_mode="HTML")

@dp.message(F.text.regexp(r"(?i)^/Rem(?:@\w+)?\s+\S+\s+\S+$"))
async def command_rem(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    a=(m.text or "").split()
    u=db.find_user(a[1])
    try: amount=float(a[2].replace(',','.')); assert amount>0
    except Exception: await m.answer("فرمت: /Rem آیدی مبلغ"); return
    if not u: await m.answer("کاربر پیدا نشد."); return
    await state.update_data(rem_uid=u['id'],rem_amount=amount); await state.set_state(Flow.rem_reason); await m.answer("دلیل کسر موجودی را ارسال کنید:")

@dp.message(Flow.rem_reason)
async def rem_reason(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    d=await state.get_data(); reason=(m.text or '').strip()
    if len(reason)<3: await m.answer("دلیل معتبر وارد کنید."); return
    r=db.adjust_ton_balance(d['rem_uid'],d['rem_amount'],'deduction',m.from_user.id,reason)
    if r is False: await m.answer("موجودی کاربر کافی نیست."); await state.clear(); return
    db.audit(m.from_user.id,'balance_deducted','user',d['rem_uid'],{'amount':d['rem_amount'],'reason':reason})
    await send_report(f"کسر موجودی کاربر <code>{d['rem_uid']}</code> به مبلغ {d['rem_amount']:g} TON\nدلیل: {esc(reason)}")
    try: await send_wallet_balance_notice(d['rem_uid'],d['rem_amount'],False)
    except Exception: pass
    await state.clear(); await m.answer("موجودی با موفقیت کسر و دلیل ثبت شد.")

@dp.message(F.text.regexp(r"(?i)^/User(?:@\w+)?$"))
async def command_users(m:Message):
    if not db.is_privileged(m.from_user.id): return
    await send_users_page(m.chat.id,0)
async def send_users_page(chat_id,page):
    limit=10; total=db.users_count(); users=db.users_recent(limit,page*limit); rows=[[InlineKeyboardButton(text=f"{u['first_name'] or 'کاربر'} | {u['id']}",callback_data=f"ba:usr:{u['id']}")] for u in users]; nav=[]
    if page: nav.append(InlineKeyboardButton(text="قبلی",callback_data=f"ba:users:{page-1}"))
    if (page+1)*limit<total: nav.append(InlineKeyboardButton(text="بعدی",callback_data=f"ba:users:{page+1}"))
    if nav: rows.append(nav)
    await bot.send_message(chat_id,f"<b>کاربران</b>\nتعداد کل: {total}\nصفحه: {page+1}",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
@dp.callback_query(F.data.startswith("ba:users:"))
async def users_page(cq:CallbackQuery):
    if not db.is_privileged(cq.from_user.id): await cq.answer("دسترسی ندارید.",show_alert=True); return
    await cq.message.delete(); await send_users_page(cq.message.chat.id,int(cq.data.split(':')[-1])); await cq.answer()
@dp.callback_query(F.data.startswith("ba:usr:"))
async def user_selected(cq:CallbackQuery):
    if not db.is_privileged(cq.from_user.id): await cq.answer("دسترسی ندارید.",show_alert=True); return
    uid=int(cq.data.split(':')[-1]); u=db.user(uid)
    if not u: await cq.answer("کاربر یافت نشد.",show_alert=True); return
    await cq.message.answer(f"کاربر <code>{uid}</code>\nنام: {esc(u['first_name'])}\nیوزرنیم: @{esc(u['username'] or '-')}\nموجودی: {float(u['balance_ton'] or 0):g} TON\nبرای پرونده کامل: <code>/view {uid}</code>",parse_mode="HTML"); await cq.answer()

@dp.message(F.text.regexp(r"(?i)^/Bon(?:@\w+)?$"))
async def command_bon(m:Message):
    if not db.is_privileged(m.from_user.id): return
    rows=db.list_bonuses(100); claims=sum(int(x['claimed_count']) for x in rows); paid=sum(float(x['amount'])*int(x['claimed_count']) for x in rows)
    await m.answer(f"<b>آمار بونوس</b>\nتعداد بونوس‌ها: {len(rows)}\nدریافت‌ها: {claims}\nمجموع پرداخت‌شده: {paid:g} TON",parse_mode="HTML",reply_markup=kb([["مدیریت بونوس"],["فهرست بونوس‌ها"],["منوی مدیریت"]]))
    for x in rows: await m.answer(f"#{x['id']} {esc(x['title'])} | {float(x['amount']):g} TON | {x['claimed_count']}/{x['capacity']} | {'فعال' if x['active'] else 'غیرفعال'}")

@dp.message(F.text.regexp(r"(?i)^/Sup(?:@\w+)?$"))
async def command_sup(m:Message):
    if not db.is_privileged(m.from_user.id): return
    u=db.setting('support_username','Parsa_0102'); f=db.setting('support_forward_enabled','0')=='1'
    await m.answer(f"<b>تنظیمات پشتیبانی</b>\nآیدی فعلی: @{esc(u)}\nارسال پیام به گروه مدیریت: {'روشن' if f else 'خاموش'}",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="تغییر آیدی",callback_data="ba:sup:username")],[InlineKeyboardButton(text="تغییر وضعیت دریافت پیام",callback_data="ba:sup:toggle")]]))
@dp.callback_query(F.data.startswith("ba:sup:"))
async def sup_callback(cq:CallbackQuery,state:FSMContext):
    if not db.is_privileged(cq.from_user.id): await cq.answer("دسترسی ندارید.",show_alert=True); return
    if cq.data.endswith('username'): await state.set_state(Flow.support_username); await cq.message.answer("یوزرنیم جدید پشتیبانی را ارسال کنید:")
    else:
        v='0' if db.setting('support_forward_enabled','0')=='1' else '1'; db.set_setting('support_forward_enabled',v); await cq.message.answer("ارسال پیام به گروه مدیریت: "+("روشن" if v=='1' else "خاموش"))
    await cq.answer()
@dp.message(Flow.support_username)
async def sup_username_save(m:Message,state:FSMContext):
    if not db.is_privileged(m.from_user.id): return
    u=(m.text or '').strip().lstrip('@')
    if not u.replace('_','').isalnum(): await m.answer("یوزرنیم معتبر نیست."); return
    db.set_setting('support_username',u); await state.clear(); await m.answer("آیدی پشتیبانی ذخیره شد.")

@dp.message(F.text.regexp(r"(?i)^/Cha(?:@\w+)?$"))
async def command_cha(m:Message):
    if not db.is_privileged(m.from_user.id): return
    rows=db.mandatory_channels(active_only=False)
    await m.answer(f"مدیریت کانال‌ها\nکانال‌های اجباری: {len(rows)}",reply_markup=kb([["جوین اجباری"],["افزودن کانال اجباری"],["فهرست کانال‌های اجباری"],["کانال‌های تأییدشده"],["درخواست‌های کانال"],["منوی مدیریت"]]))

@dp.message(F.text=="برداشت از کیف پول")
async def withdraw_start(m:Message,state:FSMContext):
    if m.chat.type!='private': return
    u=db.user(m.from_user.id)
    await state.clear(); await state.set_state(Flow.withdrawal_amount)
    await m.answer(f"{random_premium_emoji('💎')} <b>برداشت از کیف پول</b>\nموجودی شما: {float(u['balance_ton'] or 0):g} TON\nحداقل برداشت: <b>{float(db.setting('wallet_min_withdrawal','0.1')):g} TON</b>\nمبلغ برداشت را به TON وارد کنید.",parse_mode="HTML")
@dp.message(Flow.withdrawal_amount)
async def withdraw_amount(m:Message,state:FSMContext):
    try: a=float((m.text or '').replace(',','.')); assert a>0
    except Exception: await m.answer("مبلغ معتبر نیست."); return
    minimum=float(db.setting("wallet_min_withdrawal","0.1"))
    if a < minimum: await m.answer(f"حداقل مبلغ برداشت {minimum:g} TON است."); return
    await state.update_data(withdrawal_amount=a); await state.set_state(Flow.withdrawal_address); await m.answer("آدرس کیف پول TON مقصد را ارسال کنید:")
@dp.message(Flow.withdrawal_address)
async def withdraw_address(m:Message,state:FSMContext):
    address=(m.text or '').strip()
    if len(address)<20 or len(address)>128: await m.answer("آدرس کیف پول معتبر نیست؛ دوباره ارسال کنید."); return
    d=await state.get_data(); ok,eid=db.create_withdrawal(m.from_user.id,d['withdrawal_amount'],address)
    if not ok:
        await state.clear()
        await m.answer("موجودی کافی نیست." if eid=="balance" else ("مبلغ کمتر از حداقل برداشت تنظیم‌شده است." if eid=="minimum" else "درخواست برداشت ثبت نشد."),reply_markup=home(m.from_user.id)); return
    await state.clear(); await m.answer(f"{random_premium_emoji('💸')} درخواست برداشت ثبت شد؛ مبلغ تا زمان بررسی مدیریت از موجودی قابل برداشت کنار گذاشته شد.",reply_markup=home(m.from_user.id))
    markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="تأیید پس از انتقال وجه",callback_data=f"ba:withdraw:yes:{eid}"),InlineKeyboardButton(text="رد برداشت",callback_data=f"ba:withdraw:no:{eid}")]])
    await send_group(f"<b>درخواست برداشت #{eid}</b>\nکاربر: <code>{m.from_user.id}</code>\nمبلغ: {d['withdrawal_amount']:g} TON\nآدرس: <code>{esc(address)}</code>",markup)
    await send_report(f"درخواست برداشت #{eid} از کاربر {m.from_user.id} به مبلغ {d['withdrawal_amount']:g} TON")
@dp.callback_query(F.data.startswith("ba:withdraw:"))
async def withdraw_review(cq:CallbackQuery):
    if not db.is_privileged(cq.from_user.id): await cq.answer("دسترسی ندارید.",show_alert=True); return
    _,_,act,eid=cq.data.split(':'); row=db.review_wallet_entry(int(eid),act=='yes',cq.from_user.id)
    if not row: await cq.answer("قبلاً بررسی شده است.",show_alert=True); return
    addr=(row['description'] or '').replace('RESERVED: withdrawal to ','')
    if act=='yes':
        await bot.send_message(row['user_id'],f"✅ <b>پرداخت برداشت شما با موفقیت انجام شد.</b>\nمبلغ پرداخت‌شده: <b>{float(row['amount']):g} TON</b>\nآدرس مقصد: <code>{esc(addr)}</code>",parse_mode='HTML')
        result='پرداخت انجام و برداشت تأیید شد'
    else: await bot.send_message(row['user_id'],f"درخواست برداشت رد شد و مبلغ {float(row['amount']):g} TON به کیف پول شما بازگشت."); result='رد شد و مبلغ برگشت خورد'
    db.audit(cq.from_user.id,'withdrawal_reviewed','wallet',eid,{'result':result}); await cq.message.edit_reply_markup(reply_markup=None); await cq.message.reply(f"برداشت #{eid} {result}."); await send_report(f"برداشت #{eid}: {result} | کاربر {row['user_id']} | {float(row['amount']):g} TON"); await cq.answer("ثبت شد.")

@dp.callback_query(F.data.startswith("ba:") & ~F.data.startswith("ba:user") & (F.data != "ba:joincheck"))
async def management_action_button(cq:CallbackQuery, state:FSMContext):
    if not cq.message or cq.message.chat.id != MANAGEMENT_GROUP_ID:
        await cq.answer("این دکمه فقط در گروه مدیریت قابل استفاده است.",show_alert=True); return
    if not db.is_staff(cq.from_user.id):
        try:
            member=await bot.get_chat_member(MANAGEMENT_GROUP_ID,cq.from_user.id)
            if member.status not in ("administrator","creator"):
                await cq.answer("دسترسی مدیریت ندارید.",show_alert=True); return
        except Exception:
            await cq.answer("بررسی دسترسی ممکن نشد.",show_alert=True); return
    try:
        _, kind, action, raw_id = cq.data.split(":",3)
        ref_id = raw_id if kind in ("payment", "order") else int(raw_id)
    except Exception:
        await cq.answer("درخواست نامعتبر است.",show_alert=True); return
    if kind=="channel" and action=="no":
        await state.update_data(channel_reject_kind="channel",channel_reject_id=ref_id,channel_reject_group_message_id=cq.message.message_id)
        await state.set_state(Flow.channel_reject_reason)
        try:
            await cq.message.reply(f"{custom_emoji('5823393706782232983','📝')} <b>دلیل رد درخواست کانال #{ref_id} را در پاسخ به همین پیام بنویسید:</b>\nاین متن برای کاربر ارسال می‌شود.",parse_mode="HTML")
            await cq.answer("منتظر دلیل رد در همین گروه هستم.")
        except Exception:
            await state.clear()
            await cq.answer("ارسال پیام برای دریافت دلیل رد ناموفق بود.",show_alert=True)
        return
    if kind=="custom" and action=="no":
        await state.update_data(channel_reject_kind="custom",channel_reject_id=ref_id,channel_reject_group_message_id=cq.message.message_id)
        await state.set_state(Flow.channel_reject_reason)
        try:
            await cq.message.reply(f"{custom_emoji('5823393706782232983','📝')} <b>دلیل رد درخواست کانال #{ref_id} را در پاسخ به همین پیام بنویسید:</b>\nاین متن برای کاربر ارسال می‌شود.",parse_mode="HTML")
            await cq.answer("منتظر دلیل رد در همین گروه هستم.")
        except Exception:
            await state.clear()
            await cq.answer("ارسال پیام برای دریافت دلیل رد ناموفق بود.",show_alert=True)
        return
    if kind=="channel":
        row=db.review_channel(ref_id,action=="yes",cq.from_user.id)
        if not row: await cq.answer("این درخواست قبلاً بررسی شده است.",show_alert=True); return
        result="تأیید شد" if action=="yes" else "رد شد"
        try: await bot.send_message(row['user_id'],f"درخواست ثبت کانال/گروه شما {result}.")
        except Exception: pass
        await cq.message.edit_reply_markup(reply_markup=None)
        await cq.message.reply(f"درخواست کانال #{ref_id} {result}.")
        db.audit(cq.from_user.id,"channel_reviewed","channel",ref_id,{"result":result})
    elif kind=="custom":
        row=db.review_custom_channel(ref_id,cq.from_user.id,"rejected" if action=="no" else ("approved" if action=="public" else "contacted"),action)
        if not row: await cq.answer("این درخواست قبلاً بررسی شده است.",show_alert=True); return
        text="درخواست کانال شما رد شد." if action=="no" else ("کانال شما برای استفاده شخصی تأیید شد." if action=="private" else ("کانال شما به فهرست عمومی مقصدها اضافه شد." if action=="public" else "درخواست شما دریافت شد."))
        if action=="private": db.add_private_channel(row['user_id'],row['channel_link'])
        if action=="public":
            db.submit_channel(row['user_id'],"channel/group",row['channel_link'])
            with db.conn() as con: con.execute("UPDATE channel_submissions SET status='approved',reviewer_id=?,reviewed_at=? WHERE id=(SELECT MAX(id) FROM channel_submissions WHERE user_id=? AND invite_link=?)",(cq.from_user.id,db.now(),row['user_id'],row['channel_link']))
        try: await bot.send_message(row['user_id'],text)
        except Exception: pass
        await cq.message.edit_reply_markup(reply_markup=None)
        await cq.message.reply("وضعیت درخواست کانال به‌روزرسانی شد.")
    elif kind in ("payment","wallet"):
        if kind=="wallet" and not db.is_privileged(cq.from_user.id):
            await cq.answer("فقط مالک یا توسعه‌دهنده می‌تواند شارژ کیف پول را تأیید کند.",show_alert=True); return
        if kind=="payment":
            with db.conn() as con: pay=con.execute("SELECT id FROM payments WHERE order_id=(SELECT id FROM orders WHERE order_no=?) AND status='under_review' ORDER BY id DESC LIMIT 1",(str(ref_id),)).fetchone()
            if not pay: await cq.answer("پرداخت در انتظار بررسی پیدا نشد.",show_alert=True); return
            order=db.review_payment(pay['id'],action=="yes",cq.from_user.id)
            if not order: await cq.answer("پرداخت قبلاً بررسی شده است.",show_alert=True); return
            try:
                if action=="yes":
                    await notify_order_status(order, payment_approved=True)
                    await send_report(f"{custom_emoji('6007944173703929511','✅')} <b>خرید موفق</b>\nکاربر: {user_mention(order['user_id'])}\nخدمت: <b>{esc(order['product_title'])}</b>\nپکیج: <b>{esc(order['package_title'])}</b>\nمبلغ: <b>{esc(order['price'])} {esc(order['currency'])}</b>\nسفارش: <code>{esc(order['order_no'])}</code>")
                    await send_report(f"{custom_emoji('6007944173703929511','💳')} <b>پرداخت تأیید شد</b>\nکاربر: {user_mention(order['user_id'])}\nمبلغ: <b>{esc(order['price'])} {esc(order['currency'])}</b>\nسفارش: <code>{esc(order['order_no'])}</code>")
                else:
                    await bot.send_message(order['user_id'],f"پرداخت سفارش {order['order_no']} رد شد. برای پشتیبانی از @Parsa_0102 کمک بگیرید.")
                    await send_report(f"{custom_emoji('4990519099055408115','❌')} <b>پرداخت رد شد</b>\nکاربر: {user_mention(order['user_id'])}\nمبلغ: <b>{esc(order['price'])} {esc(order['currency'])}</b>\nسفارش: <code>{esc(order['order_no'])}</code>")
            except Exception: log.exception("payment status notification failed")
        else:
            row=db.review_wallet_entry(ref_id,action=="yes",cq.from_user.id)
            if not row: await cq.answer("این درخواست قبلاً بررسی شده است.",show_alert=True); return
            try:
                if action=="yes":
                    amount=float(row['amount'])
                    await send_wallet_balance_notice(row['user_id'], amount, added=True)
                    await send_report(f"{custom_emoji('5872872125169146997','💎')} <b>شارژ کیف پول تأیید شد</b>\nکاربر: {user_mention(row['user_id'])}\nمبلغ شارژ: <b>+{amount:g} TON</b>\nشناسه شارژ: <code>#{ref_id}</code>")
                else:
                    await bot.send_message(row['user_id'],"درخواست شارژ کیف پول شما تأیید نشد. برای راهنمایی با پشتیبانی تماس بگیرید.")
                    await send_report(f"{custom_emoji('4990519099055408115','❌')} <b>شارژ کیف پول رد شد</b>\nکاربر: {user_mention(row['user_id'])}\nمبلغ: <b>{float(row['amount']):g} TON</b>\nشناسه شارژ: <code>#{ref_id}</code>")
            except Exception: pass
        await cq.message.edit_reply_markup(reply_markup=None)
        await cq.message.reply("نتیجه بررسی برای کاربر ارسال شد.")
    elif kind=="order":
        status={"doing":"in_progress","done":"completed","cancel":"cancelled"}.get(action)
        if not status: await cq.answer("وضعیت نامعتبر است.",show_alert=True); return
        order=db.set_order_status(str(ref_id),status,"لغو توسط مدیریت" if status=="cancelled" else None)
        if not order: await cq.answer("سفارش پیدا نشد.",show_alert=True); return
        try: await notify_order_status(order)
        except Exception: log.exception("order status notification failed")
        await cq.message.edit_reply_markup(reply_markup=None)
        await cq.message.reply("وضعیت سفارش تغییر کرد و به مشتری اطلاع داده شد.")
    await cq.answer("انجام شد.")

# Reply-to workflows inside the management group: channel review, customer support, order follow-up.
@dp.message(F.chat.id==MANAGEMENT_GROUP_ID, F.text.regexp(r"(?i)^/notif(?:@\w+)?(?:\s|$)"))
async def broadcast_replied_message(m:Message):
    if not m.from_user or m.from_user.is_bot:
        return
    if m.from_user.id not in (OWNER_ID, DEVELOPER_ID) and not db.is_staff(m.from_user.id):
        await m.reply("دسترسی اجرای اعلان همگانی را ندارید.")
        return
    if not m.reply_to_message:
        await m.reply("برای ارسال اعلان همگانی، روی پیام متنی یا رسانه‌ای موردنظر ریپلای کنید و سپس دستور /Notif را بفرستید.")
        return
    recipients=db.users_all_ids()
    await m.reply(f"📣 ارسال اعلان برای {len(recipients)} کاربر آغاز شد...")
    sent=failed=0
    for uid in recipients:
        try:
            await bot.copy_message(chat_id=int(uid),from_chat_id=m.chat.id,message_id=m.reply_to_message.message_id)
            sent+=1
        except Exception as exc:
            retry_after=getattr(exc,"retry_after",None)
            if retry_after:
                await asyncio.sleep(float(retry_after)+0.5)
                try:
                    await bot.copy_message(chat_id=int(uid),from_chat_id=m.chat.id,message_id=m.reply_to_message.message_id)
                    sent+=1
                except Exception:
                    failed+=1
            else:
                failed+=1
        await asyncio.sleep(0.05)
    await m.reply(f"✅ <b>ارسال اعلان همگانی تمام شد.</b>\n👥 کل کاربران: <b>{len(recipients)}</b>\\n📨 ارسال موفق: <b>{sent}</b>\\n⚠️ ناموفق: <b>{failed}</b>",parse_mode="HTML")
    await send_report(f"اعلان همگانی توسط {m.from_user.id} انجام شد | کل: {len(recipients)} | موفق: {sent} | ناموفق: {failed}")


@dp.message(F.chat.id==MANAGEMENT_GROUP_ID, F.reply_to_message)
async def management_group_reply(m:Message):
    # Operational decisions are made only through inline buttons attached to the original notice.
    if not m.from_user or m.from_user.is_bot: return
    link=db.group_link(m.reply_to_message.message_id)
    if link and link["kind"]=="support":
        try:
            await bot.send_message(int(link["ref_id"]),f"<b>پاسخ پشتیبانی:</b>\n{esc(m.text or m.caption or '[پیام دریافت شد]')}",parse_mode="HTML")
            await m.reply("پاسخ برای کاربر ارسال شد.")
        except Exception: await m.reply("ارسال پاسخ به کاربر ناموفق بود.")
        return
    if link and link["kind"] in ("payment","wallet","order","channel","custom"):
        await m.reply("برای این عملیات از دکمه‌های زیر پیام اصلی استفاده کنید؛ اجرای دستوری غیرفعال است.")


async def hourly_backup():
    while True:
        await asyncio.sleep(3600)
        path=None
        try:
            path=db.backup_file()
            await bot.send_document(REPORT_GROUP_ID,FSInputFile(path,filename=f"boostly-backup-hourly-{datetime.now().strftime('%Y%m%d-%H%M')}.sqlite3"),caption="بکاپ خودکار ساعتی دیتابیس BoostlyAds")
        except Exception: log.exception("hourly backup failed")
        finally:
            if path:
                try: os.unlink(path)
                except OSError: pass

async def daily_backup():
    while True:
        await asyncio.sleep(24*60*60)
        path=None
        try:
            path=db.backup_file()
            await bot.send_document(MANAGEMENT_GROUP_ID,FSInputFile(path,filename=f"boostly-backup-daily-{datetime.now().strftime('%Y%m%d')}.sqlite3"),caption="بکاپ خودکار روزانه دیتابیس BoostlyAds")
        except Exception: log.exception("daily backup failed")
        finally:
            if path:
                try: os.unlink(path)
                except OSError: pass

async def hourly_report():
    while True:
        await asyncio.sleep(3600)
        try:
            s=db.stats(); r=db.report_snapshot()
            await send_group(f"<b>گزارش یک‌ساعته Boostly Ads</b>\nکاربران: {s['users']}\nکل سفارش‌ها: {s['orders']}\nسفارش‌های ثبت‌شده در ساعت اخیر: {r['orders']}\nتکمیل‌شده در ساعت اخیر: {r['completed']}\nدرخواست‌های پشتیبانی جدید: {r['tickets']}\nواریزی تأییدشده ساعت اخیر: {r['deposits']} TON\nبرداشت تأییدشده ساعت اخیر: {r['withdrawals']} TON\nپرداخت‌های در انتظار: {s['pending']}")
        except Exception: log.exception("Hourly report failed")

@dp.errors()
async def global_error_handler(event):
    exc=event.exception
    log.error("Unhandled bot error",exc_info=exc)
    short=esc(str(exc))[:1200]
    await send_group(f"<b>خطای سیستمی Boostly Ads</b>\n<code>{short}</code>\nمسئول پیگیری: @ircryptoking")
    return True




# ===================== Giveaway feature: chat UI =====================
# (The Mini App has its own API in webapp.py; this section covers joining a
# giveaway, the captcha, and the admin panel entirely inside the chat, for
# people who open a giveaway link without using the Mini App.)

class GFlow(StatesGroup):
    gw_captcha=State(); gw_banner_text=State(); gw_banner_photo=State()
    gw_admin_chances_user=State(); gw_admin_chances_amount=State(); gw_admin_ban_reason=State()
    gw_delivery_wallet=State(); gw_delivery_bank=State()
    gw_delivery_rate=State(); gw_delivery_prem=State()
    gw_gift_name=State(); gw_gift_field=State()
    gw_onboard=State(); claim_dest=State()
    cw_step=State()  # generic text-input step for the chat giveaway-creation wizard; branches on FSM data["step"]

GW_REMINDED=set()  # in-memory 5-minute-left flag; fine to lose on restart (worst case: one repeat)

def gw_status_label(status):
    return {
        gdb.STATUS_ACTIVE: "🟢 فعال", gdb.STATUS_PAUSED: "🟡 متوقف‌شده",
        gdb.STATUS_PENDING: f"{ge('pending','📨')} در انتظار تأیید",
        gdb.STATUS_AWAITING_PAYMENT: f"{ge('awaiting_payment','💳')} در انتظار پرداخت",
        gdb.STATUS_REJECTED: "❌ ردشده", gdb.STATUS_BANNED: "🚫 بن‌شده", gdb.STATUS_ENDED: "🏁 پایان‌یافته",
    }.get(status, status)

def gw_category_label(cat):
    return {"gifts":"🎁 گیفت استارزی","stars":"⭐ استارز","prem":"💎 پریمیوم","nft":"🖼 NFT",
            "gram":"💠 GRAM","tgi":"📣 آیتم تلگرامی","oth":"✨ سایر موارد"}.get(cat, cat or "—")

async def giveaway_card_text(g):
    lines=[f"{ge('trophy','🎰')} <b>قرعه‌کشی {esc(g['title'])}</b>", ""]
    lines.append(f"🏆 جایزه  ›  {esc(g['prize_text'])}")
    lines.append(f"{ge('trophy','🥇')} برنده‌ها  ›  {g['winners_count']}")
    lines.append(f"{ge('capacity','📦')} ظرفیت  ›  {g['capacity'] or 'نامحدود'}")
    access = f"{ge('premium_req','💎')} فقط کاربران پریمیوم" if g["requires_premium"] else "🌍 همه کاربران"
    lines.append(f"{ge('lock','🔐')} دسترسی  ›  {access}")
    if g["requires_boost_channel"]:
        lines.append(f"{ge('boost_req','🚀')} بوست موردنیاز  ›  حداقل {g['requires_boost_count']} بوست")
    lines.append(f"{ge('owner','🧑‍💼')} برگزارکننده  ›  <code>{g['owner_id']}</code>")
    ch_line = f"{len(g['channels'])} کانال" if g["channels"] else "ندارد"
    lines.append(f"{ge('req_channel','📢')} کانال اجباری  ›  {ch_line}")
    lines.append("")
    lines.append(f"{ge('participants','👥')} {g['entries_count']} نفر شرکت کرده‌اند")
    time_str = "—"
    try:
        from datetime import datetime, timezone
        remain = datetime.fromisoformat(g["ends_at"]) - datetime.now(timezone.utc)
        secs = max(0, int(remain.total_seconds()))
        if g["status"]==gdb.STATUS_ACTIVE:
            h, rem = divmod(secs, 3600); time_str = f"{h}h {rem//60}m"
    except Exception:
        pass
    lines.append(f"{ge('time_left','⏳')} زمان باقی‌مانده: {time_str}")
    lines.append("")
    lines.append(gw_status_label(g["status"]))
    return "\n".join(lines)

def giveaway_card_markup(g):
    rows=[]
    if g["status"]==gdb.STATUS_ACTIVE:
        rows.append([ibtn("شرکت در قرعه‌کشی", style="success", icon="5821017653564675773", callback_data=f"gw:join:{g['public_id']}")])
    rows.append([ibtn("وضعیت من", style="primary", icon="5823229170880093229", callback_data=f"gw:status:{g['public_id']}"),
                 ibtn("لغو شرکت", style="danger", icon="5823701771901473930", callback_data=f"gw:cancel:{g['public_id']}"),
                 ibtn("برترین‌ها", style="success", icon=GW_EMOJI["top"], callback_data=f"gw:top:{g['public_id']}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

async def giveaway_required_channels_missing(user_id, g):
    missing=[]
    for ch in g["channels"]:
        try:
            member = await bot.get_chat_member(ch, user_id)
            if member.status not in ("member","administrator","creator"):
                missing.append(ch)
        except Exception as e:
            log.info("giveaway channel check failed %s/%s: %s", ch, user_id, e)
            missing.append(ch)
    return missing

def giveaway_join_markup(g, missing):
    rows=[[InlineKeyboardButton(text=ch, url=f"https://t.me/{ch.lstrip('@')}")] for ch in missing]
    rows.append([InlineKeyboardButton(text="✅ عضو شدم", callback_data=f"gw:joincheck:{g['public_id']}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

async def finalize_join(answerer, state:FSMContext, g, user):
    data = await state.get_data()
    ref = data.get("gw_pending_ref") if data.get("gw_pending_ref_pid")==g["public_id"] else None
    code, err = gdb.join(g["id"], user, ref_code_used=ref)
    await state.update_data(gw_pending_ref=None, gw_pending_ref_pid=None)
    if err == "already_joined":
        await answerer.answer("قبلاً در این قرعه‌کشی شرکت کرده‌اید.", parse_mode="HTML"); return
    if err:
        await answerer.answer("امکان شرکت در این قرعه‌کشی وجود ندارد."); return
    me = await bot.get_me()
    ref_link = f"https://t.me/{me.username}?start=drawref_{g['public_id']}_{user.id}"
    entry = gdb.my_entry(g["id"], user.id)
    tickets = 1 + (entry["extra_chances"] if entry else 0)
    if entry and entry.get("invited_by"):
        try:
            inviter = gdb.my_entry(g["id"], entry["invited_by"])
            inv_tickets = 1 + (inviter["extra_chances"] if inviter else 0) + gdb.referral_counts(g["id"]).get(entry["invited_by"], 0)
            who = user_mention(user.id, getattr(user, "first_name", "") or "کاربر",
                               getattr(user, "username", "") or "", bool(getattr(user, "is_premium", False)))
            await bot.send_message(entry["invited_by"],
                f"{ge('congrats','🎉')} <b>تبریک!</b>\n"
                f"{ge('ref_user','👤')} {who} {ge('ref_entered','🎯')} با لینک رفرال شما وارد قرعه شد\n"
                f"{ge('tickets_count','🎟')} تعداد تیکت‌های شما: <b>{inv_tickets}</b>", parse_mode="HTML")
        except Exception:
            log.exception("couldn't notify the inviter")
    text = (f"{ge('won','🎉')} <b>تبریک! در قرعه‌کشی {esc(g['title'])} شرکت کردی</b>\n\n"
            f"{ge('your_invites','🎟')} تیکت‌های تو: {tickets}\n"
            f"{ge('ref_link','🔗')} لینک رفرال اختصاصی:\n{ref_link}\n\n"
            f"هر دعوت معتبر = +1 تیکت اضافه")
    await answerer.answer(text, parse_mode="HTML")

@dp.callback_query(F.data.startswith("gw:join:"))
async def gw_join_cb(cq:CallbackQuery, state:FSMContext):
    pid = cq.data.split(":",2)[2]
    g = gdb.get_giveaway(public_id=pid)
    if not g or g["status"] != gdb.STATUS_ACTIVE:
        await cq.answer("این قرعه‌کشی دیگر فعال نیست.", show_alert=True); return
    missing = await giveaway_required_channels_missing(cq.from_user.id, g)
    if missing:
        await cq.message.answer(
            f"{ge('lock','🔒')} <b>عضویت اجباری</b>\n\nبرای شرکت در این قرعه‌کشی ابتدا عضو کانال‌های زیر شو:\n\n"
            + "\n".join(f"▫️ {c}" for c in missing) + "\n\nبعد از عضویت، دکمه زیر رو بزن.",
            parse_mode="HTML", reply_markup=giveaway_join_markup(g, missing))
        await cq.answer(); return
    if g["requires_premium"] and not bool(getattr(cq.from_user,"is_premium",False)):
        await cq.answer("این قرعه‌کشی فقط برای کاربران تلگرام پریمیومه.", show_alert=True); return
    if g["requires_boost_channel"]:
        try:
            boosts = await bot.get_user_chat_boosts(g["requires_boost_channel"], cq.from_user.id)
            if len(boosts.boosts or []) < g["requires_boost_count"]:
                await cq.answer(f"باید حداقل {g['requires_boost_count']} بوست روی {g['requires_boost_channel']} داشته باشی.", show_alert=True); return
        except Exception:
            await cq.answer("بررسی بوست ممکن نشد؛ بعداً دوباره امتحان کن.", show_alert=True); return
    if g["captcha_enabled"]:
        a, b = random.randint(10,40), random.randint(1,9)
        correct = a - b
        options = list({correct, correct+1, max(0,correct-1), correct+2})
        random.shuffle(options)
        await state.update_data(gw_captcha_pid=pid, gw_captcha_answer=correct)
        await state.set_state(GFlow.gw_captcha)
        await cq.message.answer(
            f"{ge('captcha_label','⚠️')} برای تأیید این که ربات نیستین لطفا به سوال ریاضی زیر جواب بدید\n\n🧮 {a} - {b}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=str(o), callback_data=f"gw:captcha:{pid}:{o}")] for o in options]))
        await cq.answer(); return
    await finalize_join(cq.message, state, g, cq.from_user)
    await cq.answer()

@dp.callback_query(F.data.startswith("gw:joincheck:"))
async def gw_joincheck_cb(cq:CallbackQuery, state:FSMContext):
    pid = cq.data.split(":",2)[2]
    g = gdb.get_giveaway(public_id=pid)
    if not g: await cq.answer("یافت نشد.", show_alert=True); return
    missing = await giveaway_required_channels_missing(cq.from_user.id, g)
    if missing:
        await cq.answer("هنوز عضو همه کانال‌ها نشدی.", show_alert=True); return
    await cq.message.edit_text(f"{ge('member_ok','✅')} عضویت تأیید شد.")
    await gw_join_cb(cq, state)

@dp.callback_query(F.data.startswith("gw:captcha:"))
async def gw_captcha_cb(cq:CallbackQuery, state:FSMContext):
    _,_,pid,val = cq.data.split(":",3)
    data = await state.get_data()
    if data.get("gw_captcha_pid") != pid:
        await cq.answer(); return
    if str(data.get("gw_captcha_answer")) != val:
        await cq.answer("پاسخ اشتباه بود، دوباره تلاش کن.", show_alert=True); return
    await state.set_state(None)
    g = gdb.get_giveaway(public_id=pid)
    await cq.message.edit_text(f"{ge('member_ok','✅')} تأیید شد.")
    await finalize_join(cq.message, state, g, cq.from_user)
    await cq.answer()

@dp.callback_query(F.data.startswith("gw:status:"))
async def gw_status_cb(cq:CallbackQuery):
    pid = cq.data.split(":",2)[2]
    g = gdb.get_giveaway(public_id=pid)
    entry = gdb.my_entry(g["id"], cq.from_user.id) if g else None
    if not entry:
        await cq.answer("شما در این قرعه‌کشی شرکت نکرده‌اید.", show_alert=True); return
    await cq.answer(f"🎟 تیکت‌های تو: {1+entry['extra_chances']}", show_alert=True)

async def send_rich_table(chat_id, title, headers, rows, reply_markup=None, fallback_text=None, footer=""):
    """Same call shape as before, plus an optional footer sent as a normal message after the table."""
    result = await _send_rich_table_core(chat_id, title, headers, rows, reply_markup=reply_markup, fallback_text=fallback_text)
    if footer:
        try:
            await bot.send_message(chat_id, footer)
        except Exception:
            log.exception("couldn't send the table footer")
    return result

@dp.callback_query(F.data.startswith("gw:top:"))
async def gw_top_cb(cq:CallbackQuery):
    pid = cq.data.split(":",2)[2]
    g = gdb.get_giveaway(public_id=pid)
    if not g: await cq.answer("یافت نشد.", show_alert=True); return
    counts = gdb.referral_counts(g["id"])
    top = sorted(gdb.list_entries(g["id"], limit=5000), key=lambda e: (-counts.get(e["user_id"],0), e["joined_at"]))[:10]
    rows=[]
    for i,e in enumerate(top, start=1):
        who = ("@"+e["username"]) if e.get("username") else (e.get("first_name") or str(e["user_id"]))
        rows.append([str(i), who, str(counts.get(e["user_id"],0))])
    if not rows:
        await cq.answer("هنوز کسی شرکت نکرده.", show_alert=True); return
    await send_rich_table(cq.from_user.id, f"🏆 برترین‌های «{g['title']}»", ["#","کاربر","دعوت"], rows)
    await cq.answer()

@dp.callback_query(F.data.startswith("gw:cancel:"))
async def gw_cancel_cb(cq:CallbackQuery):
    pid = cq.data.split(":",2)[2]
    g = gdb.get_giveaway(public_id=pid)
    if g: gdb.cancel_join(g["id"], cq.from_user.id)
    await cq.answer("شرکتت لغو شد.", show_alert=True)

@dp.callback_query(F.data.startswith("ob:lang:"))
async def ob_lang_cb(cq:CallbackQuery, state:FSMContext):
    lang = cq.data.split(":",2)[2]
    gdb.set_user_pref(cq.from_user.id, lang=lang)
    await cq.message.edit_text("🎨 حالا یه رنگ برای تم مینی‌اپ انتخاب کن:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔵 آبی", callback_data="ob:theme:blue"),
             InlineKeyboardButton(text="🟣 بنفش", callback_data="ob:theme:purple")],
            [InlineKeyboardButton(text="🟢 سبز", callback_data="ob:theme:green"),
             InlineKeyboardButton(text="🟠 نارنجی", callback_data="ob:theme:orange")]]))
    await cq.answer()

@dp.callback_query(F.data.startswith("ob:theme:"))
async def ob_theme_cb(cq:CallbackQuery, state:FSMContext):
    theme = cq.data.split(":",2)[2]
    gdb.set_user_pref(cq.from_user.id, theme=theme)
    await state.set_state(None)
    await cq.message.edit_text("✅ تنظیم شد! هر وقت خواستی از پروفایل داخل مینی‌اپ می‌تونی عوضش کنی.")
    await cq.message.answer("منوی اصلی:", reply_markup=home(cq.from_user.id))
    await cq.answer()

@dp.message(GFlow.gw_onboard)
async def gw_onboard_text_guard(m:Message):
    await m.answer("لطفاً از دکمه‌های بالا یکی رو انتخاب کن 🙂")

@dp.message(GFlow.gw_captcha)
async def gw_captcha_text_guard(m:Message):
    await m.answer("لطفاً از دکمه‌های بالا برای پاسخ به کپچا استفاده کن.")

async def open_giveaway_card(m:Message, pid:str):
    g = gdb.get_giveaway(public_id=pid)
    if not g:
        await m.answer("این قرعه‌کشی پیدا نشد یا حذف شده."); return
    await m.answer(await giveaway_card_text(g), parse_mode="HTML", reply_markup=giveaway_card_markup(g))

async def handle_giveaway_deeplink(m:Message, state:FSMContext, payload:str) -> bool:
    """Handles the 4 giveaway deep-link kinds; returns True if it handled the
    /start (caller should stop processing in that case)."""
    if payload.startswith("giveaway_"):
        await open_giveaway_card(m, payload.split("_",1)[1]); return True
    if payload.startswith("drawref_"):
        rest = payload.split("_",1)[1]
        pid, _, inviter = rest.rpartition("_")
        if pid and inviter.isdigit():
            await state.update_data(gw_pending_ref=inviter, gw_pending_ref_pid=pid)
            await open_giveaway_card(m, pid)
        return True
    if payload.startswith("bt_") or payload.startswith("bi_"):
        kind, draft_id = payload.split("_",1)
        gdb.get_or_create_draft(draft_id, m.from_user.id)
        await state.update_data(gw_draft_id=draft_id)
        if kind == "bt":
            await state.set_state(GFlow.gw_banner_text)
            await m.answer("📝 متن بنر گیووی رو برام بفرست (ایموجی پریمیوم هم مجازه). بعد از ارسال، به مینی‌اپ برگرد و «بروزرسانی» رو بزن.")
        else:
            await state.set_state(GFlow.gw_banner_photo)
            await m.answer("🖼 عکس بنر گیووی رو برام بفرست. بعد از ارسال، به مینی‌اپ برگرد و «بروزرسانی» رو بزن.")
        return True
    return False

@dp.message(GFlow.gw_banner_text)
async def gw_banner_text_in(m:Message, state:FSMContext):
    data = await state.get_data(); did = data.get("gw_draft_id")
    if not did or not m.text: return
    gdb.set_draft_banner_text(did, m.text[:500])
    await state.clear()
    await m.answer(f"{ge('saved','✅')} متن بنر ذخیره شد. به مینی‌اپ برگرد و «بروزرسانی» رو بزن.", reply_markup=home(m.from_user.id))

@dp.message(GFlow.gw_banner_photo, F.photo)
async def gw_banner_photo_in(m:Message, state:FSMContext):
    data = await state.get_data(); did = data.get("gw_draft_id")
    if not did: return
    gdb.set_draft_banner_photo(did, m.photo[-1].file_id)
    await state.clear()
    await m.answer(f"{ge('saved','✅')} عکس بنر ذخیره شد. به مینی‌اپ برگرد و «بروزرسانی» رو بزن.", reply_markup=home(m.from_user.id))

@dp.callback_query(F.data.startswith("claim:"))
async def claim_start_cb(cq:CallbackQuery, state:FSMContext):
    wid = cq.data.split(":",1)[1]
    w = gdb.winner_by_id(wid)
    if not w or w["user_id"] != cq.from_user.id:
        await cq.answer(); return
    if w["claim_status"] != "ready":
        await cq.answer("قبلاً درخواست دادی؛ منتظر بمون تا مدیر هماهنگ کنه." if w["claim_status"]=="requested" else "قبلاً تحویل داده شده.", show_alert=True)
        return
    g = gdb.get_giveaway(gid=w["giveaway_id"])
    if g and (g["pay_mode"] == gdb.PAY_ORG or g["category"] in ("oth", "")):
        # manual prize: the team handles it by hand, the bot asks for nothing
        gdb.request_claim(wid, "manual")
        await cq.message.answer(f"✅ درخواستت ثبت شد. تیم دستی جایزه‌ت رو هماهنگ می‌کنه.\n🎁 {esc(w['prize_text'])}")
        try:
            await bot.send_message(MANAGEMENT_GROUP_ID,
                f"{ge('claim','💰')} <b>درخواست دریافت جایزه (دستی)</b>\n🎰 {esc(g['title'])}\n🎁 {esc(w['prize_text'])}\n"
                f"👤 <code>{w['user_id']}</code>\nwinner_id: <code>{wid}</code>", parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[ibtn("✅ پرداخت شد (دستی انجام دادم)", style="success", callback_data=f"gwa:paidwin:{wid}")]]))
        except Exception:
            log.exception("couldn't notify management about a manual claim")
        await cq.answer(); return
    await state.update_data(claim_wid=wid)
    await state.set_state(GFlow.claim_dest)
    await cq.message.answer("برای دریافت جایزه، آیدی/یوزرنیم تلگرام یا آدرس ولتت (بسته به نوع جایزه) رو بفرست — تیم باهات هماهنگ می‌کنه:")
    await cq.answer()

@dp.message(GFlow.claim_dest)
async def claim_dest_in(m:Message, state:FSMContext):
    data = await state.get_data(); wid = data.get("claim_wid")
    dest = (m.text or "").strip()
    if len(dest) < 3:
        await m.answer("یه مقدار معتبرتر بفرست."); return
    w = gdb.winner_by_id(wid)
    if not w:
        await state.clear(); return
    g = gdb.get_giveaway(gid=w["giveaway_id"])
    gdb.request_claim(wid, dest)
    await state.clear()
    await m.answer(f"✅ درخواستت ثبت شد. تیم به‌زودی باهات هماهنگ می‌کنه.\n🎁 {esc(w['prize_text'])}")
    try:
        await bot.send_message(MANAGEMENT_GROUP_ID,
            f"{ge('claim','💰')} <b>درخواست دریافت جایزه</b>\n\n"
            f"🎰 {esc(g['title'])}\n🎁 {esc(w['prize_text'])}\n"
            f"👤 برنده: <code>{w['user_id']}</code>\n"
            f"📬 مقصد: <code>{esc(dest)}</code>\n"
            f"winner_id: <code>{wid}</code>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="✅ پرداخت شد (دستی انجام دادم)", callback_data=f"gwa:paidwin:{wid}")]]))
    except Exception:
        log.exception("couldn't notify management group about a claim")

@dp.callback_query(F.data.startswith("gwa:paidwin:"))
async def gwa_paidwin_cb(cq:CallbackQuery):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    wid = cq.data.split(":",2)[2]
    w = gdb.winner_by_id(wid)
    if w:
        gdb.mark_paid(wid)
        try: await bot.send_message(w["user_id"], "✅ جایزه‌ات تحویل داده شد. برای گیووی‌های بعدی، بخش «گیووی‌ها» رو چک کن.")
        except Exception: pass
    try: await cq.message.edit_text(cq.message.html_text + "\n\n✅ <b>پرداخت‌شده</b>", parse_mode="HTML")
    except Exception: pass
    await cq.answer("ثبت شد.")

from aiogram.types import ErrorEvent, InlineQuery, InlineQueryResultArticle, InlineQueryResultPhoto, InputTextMessageContent

TTT_LINES=[(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]

def _ttt_winner(board):
    for a,b_,c in TTT_LINES:
        if board[a] != "-" and board[a] == board[b_] == board[c]:
            return board[a]
    return "draw" if "-" not in board else None

def _ttt_text(board, turn, xid, oid):
    sym = {"x":"❌","o":"⭕"}
    won = _ttt_winner(board)
    if won == "x": status = "🏆 ❌ برد!"
    elif won == "o": status = "🏆 ⭕ برد!"
    elif won == "draw": status = "🤝 مساوی شد"
    else:
        status = f"نوبت {sym[turn]}"
    oppo = f"<code>{oid}</code>" if oid else "منتظر حریف..."
    return f"🎮 <b>بازی دوز</b>\n❌ <code>{xid}</code> vs ⭕ {oppo}\n\n{status}"

def _ttt_markup(board, turn, xid, oid):
    rows=[]
    done = _ttt_winner(board) is not None
    for r in range(3):
        row=[]
        for c in range(3):
            i=r*3+c
            ch = {"x":"❌","o":"⭕"}.get(board[i], "·")
            cb = "ttt:noop" if (board[i] != "-" or done) else f"ttt:{i}:{board}:{turn}:{xid}:{oid}"
            row.append(InlineKeyboardButton(text=ch, callback_data=cb))
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)

@dp.callback_query(F.data.startswith("ttt:"))
async def ttt_move_cb(cq:CallbackQuery):
    if cq.data == "ttt:noop":
        await cq.answer(); return
    _,idx,board,turn,xid,oid = cq.data.split(":")
    idx=int(idx); xid=int(xid); oid=int(oid); u=cq.from_user.id
    if turn == "x" and u != xid:
        await cq.answer("نوبت تو نیست.", show_alert=True); return
    if turn == "o":
        if oid == 0:
            if u == xid:
                await cq.answer("منتظر حریف باش.", show_alert=True); return
            oid = u
        elif u != oid:
            await cq.answer("نوبت تو نیست.", show_alert=True); return
    if board[idx] != "-":
        await cq.answer("این خونه پره."); return
    board = board[:idx] + ("x" if turn=="x" else "o") + board[idx+1:]
    turn = "o" if turn=="x" else "x"
    if _ttt_winner(board) is not None:
        turn = turn  # game over; the markup below is non-clickable
    await bot.edit_message_text(text=_ttt_text(board, turn, xid, oid), parse_mode="HTML",
        inline_message_id=cq.inline_message_id, reply_markup=_ttt_markup(board, turn, xid, oid))
    await cq.answer()

@dp.inline_query()
async def inline_menu(iq: InlineQuery):
    """@BoostlyAdsTGbot in any chat -> ready-made results. Needs inline mode on (BotFather /setinline)."""
    from datetime import datetime as _dt, timezone as _tz, timedelta as _td
    me = await bot.get_me()
    uid = iq.from_user.id
    q = (iq.query or "").strip()
    qn = q.lower()
    def want(*keys):
        return (not q) or any(k in qn for k in keys)
    def article(rid, title, desc, text, markup=None):
        return InlineQueryResultArticle(id=rid, title=title[:64], description=(desc or "")[:200],
            input_message_content=InputTextMessageContent(message_text=text[:3900], parse_mode="HTML",
                                                          disable_web_page_preview=True),
            reply_markup=markup)
    results = []
    if want("پروفایل", "profile", "من"):
        from profile_card import sign_card
        created = len(gdb.list_giveaways(owner_id=uid))
        won = len(gdb.my_wins(uid))
        joined = gdb.user_joined_count(uid)
        name = iq.from_user.first_name or "کاربر"
        prem = bool(getattr(iq.from_user, "is_premium", False))
        if PUBLIC_BASE_URL:
            sig = sign_card(bot.token, uid, name[:40], prem, created, won, joined)
            url = (f"{PUBLIC_BASE_URL}/card/{uid}?n={quote(name[:40])}&p={1 if prem else 0}"
                   f"&c={created}&w={won}&j={joined}&s={sig}")
            results.append(InlineQueryResultPhoto(id="profile", photo_url=url, thumbnail_url=url,
                                                  title="👤 پروفایل من"))
        else:
            badge = " <b>TGP</b>" if prem else ""
            card = (f"👤 <b>{esc(name)}</b>{badge}\n━━━━━━━━━━━━\n"
                    f"{ge('trophy','🎰')} ساخته‌شده: <b>{created}</b>\n"
                    f"{ge('won','🏆')} برنده: <b>{won}</b>\n"
                    f"{ge('participants','👥')} شرکت‌کرده: <b>{joined}</b>")
            results.append(article("profile", "👤 پروفایل من", f"{created} ساخته · {won} برد · {joined} شرکت", card))
    if want("برترین", "top", "دعوت"):
        tops = gdb.global_top_referrers(10)
        lines = [f"{ge('num_'+str(i), chr(0x31+i-1)+'️⃣') if i<=5 else str(i)+'.'} {esc(('@'+t['username']) if t.get('username') else (t.get('first_name') or str(t['user_id'])))} — {t['n']} دعوت"
                 for i,t in enumerate(tops, start=1)]
        results.append(article("top", "🏆 برترین‌های دعوت", f"{len(tops)} نفر اول", "🏆 <b>برترین‌های دعوت</b>\n\n" + ("\n".join(lines) or "هنوز دعوتی ثبت نشده.")))
    if want("تیکت", "ticket"):
        tk = gdb.my_tickets(uid)
        results.append(article("tickets", "🎟 تیکت‌های من", f"{tk} تیکت در گیووی‌های فعال", f"🎟 تیکت‌های تو در گیووی‌های فعال: <b>{tk}</b>"))
    if want("نزدیک", "زود", "soon", "پایان"):
        now = _dt.now(_tz.utc)
        soon = []
        for g in gdb.list_giveaways(status=gdb.STATUS_ACTIVE, limit=200):
            try:
                if now < _dt.fromisoformat(g["ends_at"]) <= now + _td(hours=1): soon.append(g)
            except Exception: pass
        text = "⏰ <b>گیووی‌های نزدیک پایان (کمتر از یک ساعت)</b>\n\n" + ("\n".join(f"• {esc(g['title'])}" for g in soon) or "چیزی نیست.")
        results.append(article("soon", "⏰ نزدیک پایان", f"{len(soon)} گیووی", text))
    if want("آمار", "stats"):
        s = gdb.platform_stats()
        text = (f"📊 <b>آمار بات</b>\n━━━━━━━━━━━━\n"
                f"🎰 گیووی فعال: <b>{s['active']}</b> از {s['total']}\n"
                f"👥 شرکت‌کننده‌ها: <b>{s['entries']}</b>\n"
                f"🙋 افراد یکتا: <b>{s['people']}</b>")
        results.append(article("stats", "📊 آمار کل بات", f"{s['active']} فعال · {s['people']} نفر", text))
    if want("دوز", "بازی", "tic", "game"):
        import random as _rnd
        results.append(InlineQueryResultArticle(
            id=f"ttt_{uid}_{_rnd.randint(0,10**9)}", title="🎮 بازی دوز", description="با یه نفر دیگه بازی کن",
            input_message_content=InputTextMessageContent(message_text=_ttt_text("---------", "x", uid, 0), parse_mode="HTML"),
            reply_markup=_ttt_markup("---------", "x", uid, 0)))
    if want("ساخت", "create", "جدید"):
        results.append(article("create", "➕ ساخت گیووی", "از داخل ربات گیووی بساز",
            f"➕ برای ساخت گیووی وارد ربات شو:\nhttps://t.me/{me.username}"))
    if want("پشتیبانی", "support", "کمک"):
        results.append(article("support", "🆘 پشتیبانی", "ارتباط با مدیر", f"🆘 پشتیبانی: @{OWNER_NOTIFY_USERNAME.lstrip('@')}"))
    await iq.answer(results[:20], cache_time=5, is_personal=True)

@dp.message(Command("acc"))
async def acc_status_cmd(m:Message):
    """/acc -- owner-only status view of the bank account. It never asks for a
    phone number, login code or 2FA password in chat; the account session is
    created once, offline, and stored in the BANK_STRING_SESSION variable."""
    if m.from_user.id != DEVELOPER_ID: return
    import os as _os
    session = _os.getenv("BANK_STRING_SESSION")
    if not session:
        await m.answer("ℹ️ اکانت بانک هنوز متصل نیست.\n\nیه بار نشست رو روی سیستم خودت بساز و توی Railway → Variables به اسم <code>BANK_STRING_SESSION</code> بذار. "
                       "(راهنما: GIVEAWAY_README.md، بخش BANK_STRING_SESSION)", parse_mode="HTML")
        return
    try:
        from telethon import TelegramClient
        from telethon.sessions import StringSession
        import stars_watch
        client = TelegramClient(StringSession(session),
                                int(_os.getenv("BANK_API_ID", stars_watch.DEFAULT_BANK_API_ID)),
                                _os.getenv("BANK_API_HASH", stars_watch.DEFAULT_BANK_API_HASH))
        await client.connect()
        if not await client.is_user_authorized():
            await client.disconnect()
            await m.answer("❌ نشست اکانت بانک منقضی شده یا نامعتبره. یه نشست جدید بساز و دوباره تنظیمش کن.")
            return
        me = await client.get_me()
        await client.disconnect()
        await m.answer(f"✅ اکانت بانک متصله\n👤 {esc(me.first_name or '')} (@{esc(me.username or '—')})\n🆔 <code>{me.id}</code>",
                       parse_mode="HTML")
    except Exception:
        log.exception("/acc status check failed")
        await m.answer("⚠️ وضعیت اکانت بانک گرفته نشد. لاگ سرور رو ببین.")

@dp.error()
async def global_error_handler(event: ErrorEvent):
    log.exception("unhandled bot error: %s", getattr(event, "exception", event))

@dp.message(F.text=="گیووی‌ها")
async def gw_menu(m:Message, state:FSMContext):
    await state.clear()
    await m.answer(f"{ge('join','🎰')} <b>بخش گیووی‌ها</b>\n\nساخت گیووی از طریق مینی‌اپ ربات انجام می‌شه؛ از دکمه مینی‌اپ پایین صفحه وارد شو.",
                    parse_mode="HTML", reply_markup=kb([["ساخت گیووی","گیووی‌های من"],["منوی اصلی"]]))

CW_CATS=[("gifts","🎁 گیفت استارزی"),("stars","⭐ استارز"),("prem","💎 پریمیوم"),("nft","🖼 NFT"),
         ("gram","💠 GRAM"),("tgi","📣 آیتم تلگرامی (کانال/اکانت)"),("oth","✨ سایر موارد")]
CW_DIST=[("rand","🎲 قرعه‌کشی تصادفی"),("first","⚡ نفر اول (ترتیب ورود)"),("ref","👥 بیشترین رفرال")]

def CW0(): return {"title":"","prize":"","winners":1,"days":1,"channels":[],"reqPrem":False,
                    "boostCh":"","boostN":0,"pay":"org","cat":"","detail_amt":0.0,"detail_txt":"",
                    "dist":"rand","ranks":[],"captcha":False,"banner":""}

async def cw_ask(m_or_cq, state:FSMContext, step):
    await state.update_data(step=step)
    send = m_or_cq.message.answer if isinstance(m_or_cq, CallbackQuery) else m_or_cq.answer
    if step=="title": await send(f"{ge('cw_title','🎰')} عنوان گیووی رو بفرست:")
    elif step=="prize": await send(f"{ge('cw_prize','🎁')} توضیح کوتاه جایزه رو بفرست (مثلاً «۱ سال پریمیوم»):")
    elif step=="winners": await send(f"{ge('cw_winners','🏆')} چند نفر برنده داریم؟")
    elif step=="combo":
        await send("🧩 جایزه ساده‌ست یا ترکیبی؟ (ترکیبی یعنی چند گروه برنده با روش‌ها و جایزه‌های مختلف، مثلاً ۵ نفر رندوم + ۴ نفر برتر رفرال)",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[ibtn("ساده",style="primary",callback_data="cw:combo:0"),ibtn("ترکیبی",style="success",callback_data="cw:combo:1")]]))
    elif step=="grp_method":
        await send("🎲 روش انتخاب این گروه؟", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("🎲 رندوم",style="primary",callback_data="cw:gm:rand")],
            [ibtn("⚡ نفر اول (ترتیب ورود)",style="primary",callback_data="cw:gm:first")],
            [ibtn("👥 برترین رفرال",style="primary",callback_data="cw:gm:ref")]]))
    elif step=="grp_count": await send("چند نفر تو این گروه برنده بشن؟ (عدد)")
    elif step=="grp_prize": await send("🎁 جایزه‌ی این گروه چیه؟ (مثلاً ۵ تون)")
    elif step=="grp_more":
        await send("گروه دیگه‌ای اضافه کنم؟", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            ibtn("➕ گروه دیگه",style="primary",callback_data="cw:gmore:1"),
            ibtn("✅ کافیه",style="success",callback_data="cw:gmore:0")]]))
    elif step=="when": await cw_when_ask_target(m_or_cq,state,"start")
    elif step=="channels":
        data=await state.get_data(); cw=data["cw"]
        ch_list="\n".join(f"▫️ {c}" for c in cw["channels"]) or f"{ge('cw_empty','📭')} فعلا هیچی ثبت نکردی"
        await send(f"{ge('req_channel','📢')} کانال‌های اجباری فعلی:\n{ch_list}")
        await send(f"{ge('cw_ask_channel','📝')} لطفا لینک کانال یا یوزنیم کانال را بفرست\n{ge('cw_channel_note','⚠️')} ربات باید ادمین اون کانال باشه، وگرنه قبول نمی‌شه.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[ibtn("✅ تمام شد",style="success",callback_data="cw:chdone")]]))
    elif step=="premium":
        await send(f"{ge('premium_req','💎')} فقط کاربران تلگرام پریمیوم شرکت کنن؟",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[ibtn("بله",style="success",callback_data="cw:prem:1"),ibtn("نه",style="danger",callback_data="cw:prem:0")]]))
    elif step=="boost":
        await send(f"{ge('boost_req','🚀')} شرط بوست کانال هم می‌خوای؟",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[ibtn("بله",style="success",callback_data="cw:boostyn:1"),ibtn("نه",style="danger",callback_data="cw:boostyn:0")]]))
    elif step=="boost_ch": await send("یوزرنیم کانالی که باید بوست بشه رو بفرست:")
    elif step=="boost_n": await send("حداقل چند بوست لازمه؟ (عدد)")
    elif step=="paymode":
        await send(f"{ge('owner','🧑‍💼')} جایزه رو چه کسی پرداخت می‌کنه؟",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [ibtn("🤖 ربات (تأییدشده)",style="primary",callback_data="cw:pay:bot")],
                [ibtn("👤 برگزارکننده (بدون تأیید خودکار)",style="primary",callback_data="cw:pay:org")]]))
    elif step=="captcha":
        await send(f"{ge('captcha','⚠️')} موقع شرکت، یه سؤال ریاضی ساده (کپچا) هم بپرسیم؟",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[ibtn("بله",style="success",callback_data="cw:cap:1"),ibtn("نه",style="danger",callback_data="cw:cap:0")]]))
    elif step=="category":
        await send("🎁 نوع جایزه رو انتخاب کن:", reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[ibtn(text=lbl,style="primary",callback_data=f"cw:cat:{k}")] for k,lbl in CW_CATS]))
    elif step=="detail":
        data=await state.get_data(); cat=data["cw"]["cat"]
        if cat=="stars": await send("چند استارز؟ (عدد)")
        elif cat=="gram": await send("چند GRAM؟ (عدد)")
        elif cat=="prem":
            await send("کدوم پلن پریمیوم؟", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="۳ ماهه",callback_data="cw:plan:3"),
                InlineKeyboardButton(text="۶ ماهه",callback_data="cw:plan:6"),
                InlineKeyboardButton(text="۱۲ ماهه",callback_data="cw:plan:12")]]))
        elif cat=="gifts":
            import json; gifts=json.loads(gdb.rate("gifts_json"))
            glist="\n".join(f"▫️ {g['n']} — {g['s']}⭐" for g in gifts) or "—"
            await send(f"لیست گیفت‌های موجود:\n{glist}\n\nبنویس چی و چندتا می‌خوای هدیه بدی، مثلاً:\nTeddy x2, Rose x1\n(مجموع باید حداقل ۵۰ استارز بشه)")
        else: await send("توضیح بیشتر جایزه رو بفرست (مثلاً لینک NFT یا مشخصات آیتم):")
    elif step=="distribution":
        await send("برنده‌ها چطور انتخاب بشن؟", reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[ibtn(text=lbl,style="primary",callback_data=f"cw:dist:{k}")] for k,lbl in CW_DIST]))
    elif step=="ranks_yn":
        await send("می‌خوای جایزه‌ی هر رتبه جدا تعیین بشه؟ (مثلاً نفر اول بیشتر از نفر دوم)",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[ibtn("بله",style="success",callback_data="cw:ryn:1"),ibtn("نه، همه یکسان",style="danger",callback_data="cw:ryn:0")]]))
    elif step=="ranks":
        data=await state.get_data(); cw=data["cw"]
        await cw_show_rank_grid(m_or_cq, cw)
    elif step=="rank_text":
        data=await state.get_data(); i=data["rank_i"]
        await send(f"{ge('rank_prize','🎁')} جایزه‌ی رتبه‌ی #{i+1} رو بفرست:")
    elif step=="banner":
        await send("🖼 متن بنر رو بفرست (ایموجی پریمیوم هم حفظ می‌شه)، یا عکس بفرست (با کپشن اختیاری)، یا «رد شو» بزن.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[ibtn("رد شو ⏭",style="danger",callback_data="cw:bannerskip")]]))
    elif step=="review":
        await cw_review(m_or_cq, state)

async def cw_show_rank_grid(m_or_cq, cw):
    send = m_or_cq.message.edit_text if isinstance(m_or_cq, CallbackQuery) else m_or_cq.answer
    n=min(cw["winners"],10)
    rows=[]
    for i in range(n):
        filled = bool(cw["ranks"][i]) if i < len(cw["ranks"]) else False
        label = f"{'✅' if filled else '⬜️'} #{i+1}" + (f" · {cw['ranks'][i][:18]}" if filled else "")
        rows.append([ibtn(label, style="success" if filled else "primary", callback_data=f"cw:rankpick:{i}")])
    rows.append([ibtn("➡️ ادامه", style="success", callback_data="cw:ranksdone")])
    await send("🏆 جایزه‌ی هر رتبه رو تعیین کن (هر کدوم رو بزنی جایزه‌اش رو می‌پرسم):",
               reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

@dp.callback_query(F.data.startswith("cw:rankpick:"))
async def cw_rankpick_cb(cq:CallbackQuery, state:FSMContext):
    i=int(cq.data.split(":",2)[2])
    data=await state.get_data()
    await state.update_data(rank_i=i, step="rank_text")
    await cq.message.answer(f"🎁 جایزه‌ی رتبه‌ی #{i+1} چیه؟ (برای خالی گذاشتن، «-» بفرست)")
    await cq.answer()

@dp.callback_query(F.data=="cw:ranksdone")
async def cw_ranksdone_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]
    cw["ranks"]=[r if r else "" for r in cw["ranks"]]
    await state.update_data(cw=cw)
    await cw_ask(cq,state,"banner"); await cq.answer()

async def cw_review(m_or_cq, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]
    send = m_or_cq.message.answer if isinstance(m_or_cq, CallbackQuery) else m_or_cq.answer
    lines=[f"🎰 <b>{esc(cw['title'])}</b>", f"🎁 {esc(cw['prize'])}", f"🏆 {cw['winners']} برنده · ⏳ {cw['days']} روز",
           f"👤 پرداخت: {'ربات' if cw['pay']=='bot' else 'برگزارکننده'}"]
    if cw["pay"]=="bot": lines.append(f"🎁 دسته: {dict(CW_CATS).get(cw['cat'],cw['cat'])}")
    if cw["channels"]: lines.append(f"📢 کانال‌ها: {', '.join(cw['channels'])}")
    if cw["reqPrem"]: lines.append("💎 فقط پریمیوم")
    if cw["boostCh"]: lines.append(f"🚀 بوست {cw['boostCh']} ×{cw['boostN']}")
    lines.append(f"🎲 {dict(CW_DIST).get(cw['dist'],cw['dist'])}")
    if cw["banner"]: lines.append(f"🖼 بنر: {esc(cw['banner'])}")
    await send("\n".join(lines), parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        ibtn("✅ ثبت گیووی",style="success",callback_data="cw:submit"),
        ibtn("❌ لغو",style="danger",callback_data="cw:cancel")]]))

# ---------------- start/end date+time picker (Jalali calendar, button-only) ----------------

def html_from_entities(text, entities):
    """Rebuilds HTML from plain text + Telegram entities, keeping custom (premium)
    emoji as <tg-emoji> so they can be re-sent. Telegram offsets are UTF-16 units."""
    text = text or ""
    entities = entities or []
    units = text.encode("utf-16-le")
    def seg(a, b):
        return units[a*2:b*2].decode("utf-16-le", "replace")
    marks = []
    for e in entities:
        if e.type == "custom_emoji" and getattr(e, "custom_emoji_id", None):
            marks.append((e.offset, e.offset + e.length, f'<tg-emoji emoji-id="{e.custom_emoji_id}">', "</tg-emoji>"))
        elif e.type == "bold":
            marks.append((e.offset, e.offset + e.length, "<b>", "</b>"))
        elif e.type == "italic":
            marks.append((e.offset, e.offset + e.length, "<i>", "</i>"))
        elif e.type == "code":
            marks.append((e.offset, e.offset + e.length, "<code>", "</code>"))
        elif e.type == "underline":
            marks.append((e.offset, e.offset + e.length, "<u>", "</u>"))
        elif e.type == "strikethrough":
            marks.append((e.offset, e.offset + e.length, "<s>", "</s>"))
        elif e.type == "text_link" and getattr(e, "url", None):
            marks.append((e.offset, e.offset + e.length, f'<a href="{esc(e.url)}">', "</a>"))
    total = len(units) // 2
    points = sorted({0, total} | {p for m in marks for p in (m[0], m[1])})
    out = []
    for i in range(len(points) - 1):
        a, b_ = points[i], points[i+1]
        opens = "".join(m[2] for m in marks if m[0] <= a and m[1] >= b_ and m[0] == a)
        closes = "".join(m[3] for m in reversed(marks) if m[0] <= a and m[1] >= b_ and m[1] == b_)
        out.append(opens + esc(seg(a, b_)) + closes)
    return "".join(out)

def _time_keypad_markup(buf):
    disp = (buf + "----")[:4]
    disp = f"{disp[0:2]}:{disp[2:4]}"
    rows = [[ibtn(disp, style="primary", callback_data="noop")]]
    digits = [["1","2","3"],["4","5","6"],["7","8","9"],["⌫","0","✅"]]
    for row in digits:
        line=[]
        for d in row:
            if d=="⌫": line.append(ibtn("⌫", style="danger", callback_data="cw:tbs"))
            elif d=="✅": line.append(ibtn("تأیید زمان", style="success", icon=GW_EMOJI["confirm_time"], callback_data="cw:tok"))
            else: line.append(ibtn(d, callback_data=f"cw:tdig:{d}"))
        rows.append(line)
    return InlineKeyboardMarkup(inline_keyboard=rows)

async def cw_when_ask_target(m_or_cq, state:FSMContext, target):
    send = m_or_cq.message.answer if isinstance(m_or_cq, CallbackQuery) else m_or_cq.answer
    label = "شروع" if target=="start" else "پایان"
    await state.update_data(when_target=target, when_buf="")
    await send(f"{ge('cw_time','⏰')} گیووی کی {label} بشه؟",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            ibtn("اکنون", style="success", icon=GW_EMOJI["now"], callback_data=f"cw:tnow:{target}"),
            ibtn("انتخاب زمان", style="primary", icon=GW_EMOJI["pick_time"], callback_data=f"cw:tpick:{target}")]]))

@dp.callback_query(F.data.startswith("cw:tnow:"))
async def cw_tnow_cb(cq:CallbackQuery, state:FSMContext):
    target = cq.data.split(":",2)[2]
    data = await state.get_data(); cw = data["cw"]
    iso = db.now() if target=="start" else None
    if target=="start":
        cw["starts_at"]=db.now()
        await state.update_data(cw=cw)
        await cq.message.edit_text(f"{ge('member_ok','✅')} شروع: اکنون")
        await cw_when_ask_target(cq, state, "end")
    else:
        # "now" makes no sense as an end time; nudge them to pick an actual time instead
        await cq.answer("برای پایان، یه زمان واقعی انتخاب کن.", show_alert=True)
        return
    await cq.answer()

@dp.callback_query(F.data.startswith("cw:tpick:"))
async def cw_tpick_cb(cq:CallbackQuery, state:FSMContext):
    target = cq.data.split(":",2)[2]
    await state.update_data(when_target=target, when_buf="")
    await cq.message.edit_text(f"{ge('hour','⏰')} ساعت رو وارد کن:", reply_markup=_time_keypad_markup(""))
    await cq.answer()

@dp.callback_query(F.data=="noop")
async def cw_noop_cb(cq:CallbackQuery):
    await cq.answer()

@dp.callback_query(F.data.startswith("cw:tdig:"))
async def cw_tdig_cb(cq:CallbackQuery, state:FSMContext):
    data = await state.get_data(); buf = data.get("when_buf","")
    if len(buf) >= 4:
        await cq.answer(); return
    buf += cq.data.split(":",2)[2]
    await state.update_data(when_buf=buf)
    await cq.message.edit_reply_markup(reply_markup=_time_keypad_markup(buf))
    await cq.answer()

@dp.callback_query(F.data=="cw:tbs")
async def cw_tbs_cb(cq:CallbackQuery, state:FSMContext):
    data = await state.get_data(); buf = data.get("when_buf","")[:-1]
    await state.update_data(when_buf=buf)
    await cq.message.edit_reply_markup(reply_markup=_time_keypad_markup(buf))
    await cq.answer()

@dp.callback_query(F.data=="cw:tok")
async def cw_tok_cb(cq:CallbackQuery, state:FSMContext):
    data = await state.get_data(); buf = data.get("when_buf","")
    if len(buf) != 4:
        await cq.answer("اول ساعت رو کامل وارد کن (۴ رقم).", show_alert=True); return
    hh, mm = int(buf[:2]), int(buf[2:])
    if not (0<=hh<=23 and 0<=mm<=59):
        await cq.answer("ساعت نامعتبره؛ پاک کن و دوباره بزن.", show_alert=True); return
    await state.update_data(when_hh=hh, when_mm=mm)
    await cw_month_grid(cq, state)
    await cq.answer()

async def cw_month_grid(cq, state):
    rows=[]
    for i in range(0,12,4):
        rows.append([ibtn(jalali.MONTH_NAMES[i+j], callback_data=f"cw:month:{i+j+1}") for j in range(4)])
    await cq.message.edit_text(f"{ge('month','📅')} ماه رو انتخاب کن (سال ۱۴۰۵):", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

@dp.callback_query(F.data.startswith("cw:month:"))
async def cw_month_cb(cq:CallbackQuery, state:FSMContext):
    jm = int(cq.data.split(":",2)[2])
    await state.update_data(when_jm=jm)
    ndays = jalali.jalali_month_days(1405, jm)
    rows=[]
    for i in range(0, ndays, 7):
        rows.append([ibtn(str(d), callback_data=f"cw:day:{d}") for d in range(i+1, min(i+7,ndays)+1)])
    await cq.message.edit_text(f"{ge('day','📅')} {jalali.MONTH_NAMES[jm-1]} — روز رو انتخاب کن:",
                                reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await cq.answer()

@dp.callback_query(F.data.startswith("cw:day:"))
async def cw_day_cb(cq:CallbackQuery, state:FSMContext):
    jd = int(cq.data.split(":",2)[2])
    data = await state.get_data()
    jm, hh, mm, target = data["when_jm"], data["when_hh"], data["when_mm"], data["when_target"]
    gy,gm,gd = jalali.jalali_to_gregorian(1405, jm, jd)
    dt = datetime(gy,gm,gd,hh,mm,tzinfo=TZ_IR)
    iso = dt.astimezone(_timezone.utc).isoformat(timespec="seconds")  # store UTC everywhere, like ends_at/created_at
    cw = data["cw"]
    label = f"{jalali.MONTH_NAMES[jm-1]} {jd} ساعت {hh:02d}:{mm:02d}"
    if target=="start":
        cw["starts_at"]=iso
        await state.update_data(cw=cw)
        await cq.message.edit_text(f"{ge('member_ok','✅')} شروع: {label}")
        await cw_when_ask_target(cq, state, "end")
    else:
        cw["ends_at"]=iso
        await state.update_data(cw=cw)
        await cq.message.edit_text(f"{ge('member_ok','✅')} پایان: {label}")
        try:
            await cw_ask(cq, state, "channels")
        except Exception:
            log.exception("channels step failed after picking the end time")
            await cq.message.answer("⚠️ یه خطا پیش اومد. «ساخت گیووی» رو دوباره بزن (ارسال خطا به مدیر رفت).")
            try: await bot.send_message(DEVELOPER_ID, "⚠️ خطا در مرحله‌ی کانال‌ها بعد از تعیین پایان گیووی؛ لاگ سرور رو ببین.")
            except Exception: pass
    await cq.answer()

@dp.message(F.text=="ساخت گیووی")
async def gw_create_start(m:Message, state:FSMContext):
    await state.clear()
    await state.update_data(cw=CW0())
    await state.set_state(GFlow.cw_step)
    await cw_ask(m, state, "title")

@dp.message(GFlow.cw_step, F.text)
async def cw_text_in(m:Message, state:FSMContext):
    data=await state.get_data(); step=data.get("step"); cw=data["cw"]; txt=(m.text or "").strip()
    if step=="title":
        if len(txt)<2: await m.answer("یه عنوان معتبرتر بفرست."); return
        cw["title"]=txt[:120]; await state.update_data(cw=cw); await cw_ask(m,state,"prize")
    elif step=="prize":
        if not txt: await m.answer("یه توضیح بفرست."); return
        cw["prize"]=txt[:300]; await state.update_data(cw=cw); await cw_ask(m,state,"combo")
    elif step=="winners":
        if not txt.isdigit() or not (1<=int(txt)<=100): await m.answer("یه عدد بین ۱ تا ۱۰۰ بفرست."); return
        cw["winners"]=int(txt); await state.update_data(cw=cw); await cw_ask(m,state,"when")
    elif step=="grp_count":
        if not txt.isdigit() or not (1<=int(txt)<=100): await m.answer("یه عدد بین ۱ تا ۱۰۰ بفرست."); return
        cw["cur_grp"]["count"]=int(txt); await state.update_data(cw=cw); await cw_ask(m,state,"grp_prize")
    elif step=="grp_prize":
        if not txt: await m.answer("یه جایزه بفرست."); return
        cw["cur_grp"]["prize"]=txt[:200]; cw["groups"].append(cw.pop("cur_grp"))
        await state.update_data(cw=cw); await cw_ask(m,state,"grp_more")
    elif step=="channels":
        if txt in ("تمام شد","done"):
            await state.update_data(cw=cw); await cw_ask(m,state,"premium"); return
        ch=gdb.norm_channel(txt)
        if not ch: await m.answer("لینک دعوت خصوصی قابل بررسی نیست. یوزنیم کانال (مثلاً @mychannel یا t.me/mychannel) رو بفرست."); return
        if len(cw["channels"])>=10: await m.answer("حداکثر ۱۰ کانال."); return
        wait=await m.answer("⏳ در حال بررسی...")
        ok=await bot_is_channel_admin(bot, ch)
        try: await wait.delete()
        except Exception: pass
        if not ok:
            await m.answer(f"{ge('cw_not_admin','❌')} ربات توی {esc(ch)} ادمین نیست.\n{ge('cw_time','➡️')} اول ربات رو ادمین اون کانال کن، بعد دوباره بفرست.")
            return
        cw["channels"].append(ch); await state.update_data(cw=cw)
        await cw_ask(m,state,"channels")
    elif step=="boost_ch":
        cw["boostCh"]=gdb.norm_channel(txt) or ""
        await state.update_data(cw=cw); await cw_ask(m,state,"boost_n")
    elif step=="boost_n":
        if not txt.isdigit() or int(txt)<1: await m.answer("یه عدد معتبر بفرست."); return
        cw["boostN"]=int(txt); await state.update_data(cw=cw); await cw_ask(m,state,"paymode")
    elif step=="detail":
        cat=cw["cat"]
        if cat in ("stars","gram"):
            try: v=float(txt)
            except ValueError: await m.answer("یه عدد معتبر بفرست."); return
            if v<=0: await m.answer("باید بزرگ‌تر از صفر باشه."); return
            cw["detail_amt"]=v
        elif cat=="gifts":
            import json,re as _re
            gifts=json.loads(gdb.rate("gifts_json")); by_name={g["n"].lower():g for g in gifts}
            total=0.0; parts=[]
            for part in txt.split(","):
                mm=_re.match(r"\s*(.+?)\s*x\s*(\d+)\s*$", part.strip(), _re.I)
                if not mm: continue
                name,qty=mm.group(1).strip(),int(mm.group(2))
                g=by_name.get(name.lower())
                if not g: await m.answer(f"گیفت «{esc(name)}» توی لیست نیست. دوباره بفرست."); return
                total+=g["s"]*qty; parts.append(f"{qty}× {g['n']}")
            if total<50 or not parts:
                await m.answer(f"مجموع فعلی {total} استارزه؛ باید حداقل ۵۰ باشه و فرمتش درست باشه (مثل «Teddy x2, Rose x1»)."); return
            cw["detail_amt"]=total; cw["detail_txt"]=", ".join(parts); cw["prize"]=cw["detail_txt"]
        else:
            cw["detail_txt"]=txt[:300]
        await state.update_data(cw=cw); await cw_ask(m,state,"distribution")
    elif step=="rank_text":
        if not txt: await m.answer("یه مقدار بفرست."); return
        i=data["rank_i"]; cw["ranks"][i]=txt[:120]; await state.update_data(cw=cw, step="ranks")
        await cw_show_rank_grid(m, cw)
    elif step=="banner":
        if txt not in ("رد شو","skip"):
            cw["banner"]=txt[:500]; cw["banner_html"]=html_from_entities(m.text, m.entities)[:3500]
        await state.update_data(cw=cw); await cw_ask(m,state,"review")

@dp.message(GFlow.cw_step, F.photo)
async def cw_banner_photo_in(m:Message, state:FSMContext):
    data=await state.get_data()
    if data.get("step")!="banner": return
    cw=data["cw"]
    cw["banner_file_id"]=m.photo[-1].file_id
    cw["banner_html"]=html_from_entities(m.caption, m.caption_entities)[:3500]
    cw["banner"]=m.caption or ""
    await state.update_data(cw=cw); await cw_ask(m,state,"review")

@dp.callback_query(F.data.startswith("cw:combo:"))
async def cw_combo_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]
    if cq.data.endswith("1"):
        cw["groups"]=[]; await state.update_data(cw=cw); await cw_ask(cq,state,"grp_method")
    else:
        await cw_ask(cq,state,"winners")
    await cq.answer()

@dp.callback_query(F.data.startswith("cw:gm:"))
async def cw_gm_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]
    cw["cur_grp"]={"method":cq.data.split(":",2)[2],"count":1,"prize":""}
    await state.update_data(cw=cw); await cw_ask(cq,state,"grp_count"); await cq.answer()

@dp.callback_query(F.data.startswith("cw:gmore:"))
async def cw_gmore_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]
    if cq.data.endswith("1"):
        await cw_ask(cq,state,"grp_method")
    else:
        cw["winners"]=sum(g["count"] for g in cw["groups"]) or 1
        await state.update_data(cw=cw); await cw_ask(cq,state,"when")
    await cq.answer()

@dp.callback_query(F.data=="cw:chdone")
async def cw_chdone_cb(cq:CallbackQuery, state:FSMContext):
    await cw_ask(cq,state,"premium"); await cq.answer()
@dp.callback_query(F.data.startswith("cw:prem:"))
async def cw_prem_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]; cw["reqPrem"]=cq.data.endswith("1")
    await state.update_data(cw=cw); await cw_ask(cq,state,"boost"); await cq.answer()
@dp.callback_query(F.data.startswith("cw:boostyn:"))
async def cw_boostyn_cb(cq:CallbackQuery, state:FSMContext):
    if cq.data.endswith("1"): await cw_ask(cq,state,"boost_ch")
    else: await cw_ask(cq,state,"paymode")
    await cq.answer()
@dp.callback_query(F.data.startswith("cw:pay:"))
async def cw_pay_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]; cw["pay"]=cq.data.split(":",2)[2]
    await state.update_data(cw=cw)
    await cw_ask(cq,state,"category" if cw["pay"]=="bot" else "captcha"); await cq.answer()
@dp.callback_query(F.data.startswith("cw:cap:"))
async def cw_cap_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]; cw["captcha"]=cq.data.endswith("1")
    await state.update_data(cw=cw); await cw_ask(cq,state,"distribution" if cw["pay"]=="org" else "detail"); await cq.answer()
@dp.callback_query(F.data.startswith("cw:cat:"))
async def cw_cat_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]; cw["cat"]=cq.data.split(":",2)[2]
    await state.update_data(cw=cw)
    await cw_ask(cq,state,"captcha"); await cq.answer()
@dp.callback_query(F.data.startswith("cw:plan:"))
async def cw_plan_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]; plan=cq.data.split(":",2)[2]
    cw["detail_amt"]=float(gdb.rate(f"prem_{plan}m_gram") or 0); cw["detail_txt"]=f"{plan} ماهه پریمیوم"; cw["prize"]=cw["detail_txt"]
    await state.update_data(cw=cw); await cw_ask(cq,state,"distribution"); await cq.answer()
@dp.callback_query(F.data.startswith("cw:dist:"))
async def cw_dist_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]; cw["dist"]=cq.data.split(":",2)[2]
    await state.update_data(cw=cw); await cw_ask(cq,state,"ranks_yn"); await cq.answer()
@dp.callback_query(F.data.startswith("cw:ryn:"))
async def cw_ryn_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]
    if cq.data.endswith("1"):
        cw["ranks"]=[""]*min(cw["winners"],10); await state.update_data(cw=cw)
        await cw_show_rank_grid(cq, cw)
    else: await cw_ask(cq,state,"banner")
    await cq.answer()
@dp.callback_query(F.data=="cw:bannerskip")
async def cw_bannerskip_cb(cq:CallbackQuery, state:FSMContext):
    await cw_ask(cq,state,"review"); await cq.answer()
@dp.callback_query(F.data=="cw:cancel")
async def cw_cancel_cb(cq:CallbackQuery, state:FSMContext):
    await state.clear()
    await cq.message.edit_text("لغو شد.")
    await cq.answer()

@dp.callback_query(F.data=="cw:submit")
async def cw_submit_cb(cq:CallbackQuery, state:FSMContext):
    data=await state.get_data(); cw=data["cw"]
    amount_due, pay_asset = 0.0, ""
    if cw["pay"]=="bot":
        if cw["cat"] in ("stars","gram"): amount_due, pay_asset = cw["detail_amt"], ("stars" if cw["cat"]=="stars" else "gram")
        elif cw["cat"]=="prem": amount_due, pay_asset = cw["detail_amt"], "gram"
        elif cw["cat"]=="gifts": amount_due, pay_asset = cw["detail_amt"], "stars"
    ranks=[{"rank":i+1,"prize":p} for i,p in enumerate(cw["ranks"])]
    gid, pid, memo = gdb.create_giveaway(
        owner_id=cq.from_user.id, title=cw["title"], prize_text=cw["prize"] or cw["title"],
        category=cw["cat"] if cw["pay"]=="bot" else "", pay_mode=cw["pay"], winners_count=cw["winners"],
        ends_at=cw["ends_at"], starts_at=cw.get("starts_at"), channels=cw["channels"], distribution=cw["dist"],
        prize_groups=cw.get("groups") or None,
        requires_premium=cw["reqPrem"], requires_boost_channel=cw["boostCh"], requires_boost_count=cw["boostN"],
        captcha_enabled=cw["captcha"], banner_text=cw.get("banner_html") or cw.get("banner",""),
        banner_file_id=cw.get("banner_file_id",""), amount_due=amount_due, pay_asset=pay_asset, ranks=ranks)
    g=gdb.get_giveaway(gid=gid)
    await state.clear()
    if g["status"]==gdb.STATUS_ACTIVE:
        await publish_giveaway(gid)
        await cq.message.edit_text(f"{ge('banner_sent','✅')} گیووی «{esc(g['title'])}» منتشر شد و بنرش توی کانال‌ها فرستاده شد!")
        await cq.answer(); return
    if g["status"]==gdb.STATUS_SCHEDULED:
        await cq.message.edit_text(f"⏰ گیووی «{esc(g['title'])}» ثبت شد و سر وقتش (طبق زمانی که انتخاب کردی) خودش منتشر می‌شه.")
        await cq.answer(); return
    if g["status"]==gdb.STATUS_AWAITING_PAYMENT:
        if pay_asset=="stars":
            pay_txt=f"⭐ {amount_due:g} استارز رو از اکانت تلگرامت به این آیدی هدیه بده:\n<code>{esc(gdb.rate('stars_bank_username'))}</code>"
        else:
            pay_txt=f"💠 {amount_due:g} GRAM رو به این آدرس بفرست:\n<code>{esc(gdb.rate('gram_wallet'))}</code>\nکامنت دقیق: <code>{esc(memo)}</code>"
        await cq.message.edit_text(f"{ge('awaiting_payment','💳')} <b>یه قدم تا انتشار!</b>\n\n{pay_txt}\n\nبعد از واریز، به گروه مدیریت اطلاع بده تا تأیید و منتشر بشه.",parse_mode="HTML")
        try: await bot.send_message(MANAGEMENT_GROUP_ID, f"{ge('pending','📨')} گیووی «{esc(g['title'])}» در انتظار واریز {amount_due:g} {'⭐' if pay_asset=='stars' else 'GRAM'} از <code>{cq.from_user.id}</code>")
        except Exception: pass
    elif g["status"]==gdb.STATUS_PENDING:
        await cq.message.edit_text("📨 گیووی ثبت شد؛ بعد از بررسی تیم منتشر می‌شه.")
        try:
            # Plain notice only -- no approve/reject buttons here by design;
            # an admin approves it from "مدیریت گیووی" → «در انتظار تأیید» instead.
            await bot.send_message(MANAGEMENT_GROUP_ID,
                f"{ge('pending','📨')} گیووی جدید در صف بررسی: «{esc(g['title'])}»")
        except Exception: pass
    else:
        await cq.message.edit_text(f"✅ گیووی «{esc(g['title'])}» منتشر شد!")
    await cq.answer()

@dp.message(F.text=="گیووی‌های من")
async def gw_mine(m:Message):
    rows = gdb.list_giveaways(owner_id=m.from_user.id)
    if not rows:
        await m.answer("هنوز گیووی‌ای نساختی."); return
    for row in rows[:20]:
        g = gdb.get_giveaway(gid=row["id"])
        await m.answer(await giveaway_card_text(g), parse_mode="HTML", reply_markup=giveaway_card_markup(g))

# ---------------- admin panel (chat-based; Mini App has the same actions via API) ----------------

GW_ADMIN_FILTERS=[("active","فعال"),("pending","در انتظار تأیید"),("awaiting_payment","در انتظار پرداخت"),
                  ("paused","متوقف"),("banned","بن‌شده"),("ended","پایان‌یافته")]

@dp.message(F.text=="مدیریت گیووی")
async def gw_admin_menu(m:Message, state:FSMContext):
    if not is_gw_admin(m.from_user.id): return
    await state.clear()
    rows=[[InlineKeyboardButton(text=label, callback_data=f"gwa:list:{key}:0")] for key,label in GW_ADMIN_FILTERS]
    if m.from_user.id==DEVELOPER_ID:  # account receive/delivery config: owner-only, not even the co-admin
        rows.append([InlineKeyboardButton(text="⚙️ تحویل جایزه (اکانت بانک)", callback_data="gwa:delivery")])
    await m.answer(f"{ge('pending','🛡')} <b>مدیریت گیووی‌ها</b>\nیک فیلتر رو انتخاب کن:", parse_mode="HTML",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

def gw_delivery_text():
    import stars_watch, gram_watch
    api_id = os.getenv("BANK_API_ID", stars_watch.DEFAULT_BANK_API_ID)
    session_ok = "✅ تنظیم شده" if os.getenv("BANK_STRING_SESSION") else "❌ تنظیم نشده (در Railway → Variables → BANK_STRING_SESSION)"
    wallet = gdb.rate("gram_wallet") or "—"
    bank_acc = gdb.rate("stars_bank_username") or "—"
    return (f"⚙️ <b>تحویل جایزه — اکانت بانک</b>\n\n"
            f"App api_id: <code>{esc(api_id)}</code>\n"
            f"نشست (session) اکانت بانک: {session_ok}\n\n"
            f"💠 آدرس ولت GRAM: <code>{esc(wallet)}</code>\n"
            f"⭐ آیدی دریافت استارز: <code>{esc(bank_acc)}</code>")

def gw_delivery_markup():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ ویرایش آدرس ولت GRAM", callback_data="gwa:setwallet")],
        [InlineKeyboardButton(text="✏️ ویرایش آیدی دریافت استارز", callback_data="gwa:setbank")],
        [InlineKeyboardButton(text="💱 نرخ GRAM به‌ازای ۱۰۰ استارز", callback_data="gwa:setrate")],
        [InlineKeyboardButton(text="💎 قیمت پریمیوم (۳/۶/۱۲ ماهه)", callback_data="gwa:setprem")],
        [InlineKeyboardButton(text="🎁 مدیریت لیست گیفت‌ها", callback_data="gwa:gifts:0")],
        [InlineKeyboardButton(text="🔙 بازگشت", callback_data="gwa:menu")]])

@dp.callback_query(F.data=="gwa:setrate")
async def gwa_setrate_cb(cq:CallbackQuery, state:FSMContext):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    await state.set_state(GFlow.gw_delivery_rate)
    await cq.message.answer(f"مقدار فعلی: {gdb.rate('gram_per_100_stars')}\nعدد جدید رو بفرست (مثلاً 1.1):")
    await cq.answer()

@dp.message(GFlow.gw_delivery_rate)
async def gwa_setrate_in(m:Message, state:FSMContext):
    if m.from_user.id != DEVELOPER_ID: return
    try: v=float((m.text or "").strip())
    except ValueError: await m.answer("یه عدد معتبر بفرست."); return
    gdb.set_rate("gram_per_100_stars", v)
    await state.clear()
    await m.answer(gw_delivery_text(), parse_mode="HTML", reply_markup=gw_delivery_markup())

@dp.callback_query(F.data=="gwa:setprem")
async def gwa_setprem_cb(cq:CallbackQuery, state:FSMContext):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    await state.update_data(gwa_prem_step=3)
    await state.set_state(GFlow.gw_delivery_prem)
    await cq.message.answer(f"قیمت پلن ۳ ماهه به GRAM (الان: {gdb.rate('prem_3m_gram')}):")
    await cq.answer()

@dp.message(GFlow.gw_delivery_prem)
async def gwa_setprem_in(m:Message, state:FSMContext):
    if m.from_user.id != DEVELOPER_ID: return
    try: v=float((m.text or "").strip())
    except ValueError: await m.answer("یه عدد معتبر بفرست."); return
    data = await state.get_data(); step=data.get("gwa_prem_step",3)
    gdb.set_rate(f"prem_{step}m_gram", v)
    nxt={3:6,6:12}.get(step)
    if nxt:
        await state.update_data(gwa_prem_step=nxt)
        await m.answer(f"قیمت پلن {nxt} ماهه به GRAM (الان: {gdb.rate(f'prem_{nxt}m_gram')}):")
    else:
        await state.clear()
        await m.answer(gw_delivery_text(), parse_mode="HTML", reply_markup=gw_delivery_markup())

def gw_gifts_markup(page=0):
    import json
    gifts = json.loads(gdb.rate("gifts_json"))
    rows=[[InlineKeyboardButton(text=f"{g['n']} · {g['s']}⭐{' · '+g['cfg'] if g.get('cfg') else ''}",
                                 callback_data=f"gwa:giftedit:{i}")] for i,g in enumerate(gifts)]
    rows.append([InlineKeyboardButton(text="➕ افزودن گیفت جدید", callback_data="gwa:giftadd")])
    rows.append([InlineKeyboardButton(text="🔙 بازگشت", callback_data="gwa:delivery")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

@dp.callback_query(F.data.startswith("gwa:gifts:"))
async def gwa_gifts_cb(cq:CallbackQuery):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    await cq.message.edit_text("🎁 لیست گیفت‌ها — برای ویرایش یکی رو بزن:", reply_markup=gw_gifts_markup())
    await cq.answer()

@dp.callback_query(F.data=="gwa:giftadd")
async def gwa_giftadd_cb(cq:CallbackQuery, state:FSMContext):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    await state.update_data(gwa_gift_i=-1)
    await state.set_state(GFlow.gw_gift_name)
    await cq.message.answer("اسم گیفت جدید رو بفرست:")
    await cq.answer()

@dp.callback_query(F.data.startswith("gwa:giftedit:"))
async def gwa_giftedit_cb(cq:CallbackQuery, state:FSMContext):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    import json
    i=int(cq.data.split(":",2)[2])
    gifts=json.loads(gdb.rate("gifts_json")); g=gifts[i]
    await cq.message.edit_text(f"🎁 {g['n']}\n⭐ قیمت: {g['s']}\n⚙️ کانفیگ: {g.get('cfg') or '—'}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✏️ اسم", callback_data=f"gwa:giftf:name:{i}"),
             InlineKeyboardButton(text="✏️ قیمت", callback_data=f"gwa:giftf:price:{i}")],
            [InlineKeyboardButton(text="✏️ کانفیگ", callback_data=f"gwa:giftf:cfg:{i}"),
             InlineKeyboardButton(text="🗑 حذف", callback_data=f"gwa:giftdel:{i}")],
            [InlineKeyboardButton(text="🔙 بازگشت", callback_data="gwa:gifts:0")]]))
    await cq.answer()

@dp.callback_query(F.data.startswith("gwa:giftdel:"))
async def gwa_giftdel_cb(cq:CallbackQuery):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    import json
    i=int(cq.data.split(":",2)[2])
    gifts=json.loads(gdb.rate("gifts_json"))
    if 0<=i<len(gifts): gifts.pop(i)
    gdb.set_rate("gifts_json", json.dumps(gifts))
    await cq.message.edit_text("🎁 لیست گیفت‌ها — برای ویرایش یکی رو بزن:", reply_markup=gw_gifts_markup())
    await cq.answer("حذف شد.")

@dp.callback_query(F.data.startswith("gwa:giftf:"))
async def gwa_giftfield_cb(cq:CallbackQuery, state:FSMContext):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    _,_,field,i = cq.data.split(":",3)
    await state.update_data(gwa_gift_i=int(i), gwa_gift_field=field)
    label={"name":"اسم جدید","price":"قیمت جدید (استارز)","cfg":"کانفیگ جدید (شناسه گیفت)"}[field]
    await state.set_state(GFlow.gw_gift_field)
    await cq.message.answer(f"{label} رو بفرست:")
    await cq.answer()

@dp.message(GFlow.gw_gift_field)
async def gwa_giftfield_in(m:Message, state:FSMContext):
    if m.from_user.id != DEVELOPER_ID: return
    import json
    data = await state.get_data(); i=data.get("gwa_gift_i"); field=data.get("gwa_gift_field")
    gifts=json.loads(gdb.rate("gifts_json"))
    v=(m.text or "").strip()
    if field=="price":
        try: v=float(v)
        except ValueError: await m.answer("یه عدد معتبر بفرست."); return
    key={"name":"n","price":"s","cfg":"cfg"}[field]
    gifts[i][key]=v
    gdb.set_rate("gifts_json", json.dumps(gifts))
    await state.clear()
    await m.answer("✅ ذخیره شد.", reply_markup=gw_gifts_markup())

@dp.message(GFlow.gw_gift_name)
async def gwa_giftname_in(m:Message, state:FSMContext):
    if m.from_user.id != DEVELOPER_ID: return
    import json
    name=(m.text or "").strip()
    if not name: await m.answer("یه اسم معتبر بفرست."); return
    gifts=json.loads(gdb.rate("gifts_json"))
    gifts.append({"n":name,"s":15,"cfg":""})
    gdb.set_rate("gifts_json", json.dumps(gifts))
    await state.clear()
    await m.answer(f"✅ «{esc(name)}» اضافه شد (قیمت پیش‌فرض ۱۵⭐ — از ویرایش می‌تونی عوضش کنی).", reply_markup=gw_gifts_markup())

@dp.callback_query(F.data=="gwa:delivery")
async def gwa_delivery_back_cb(cq:CallbackQuery):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    await cq.message.edit_text(gw_delivery_text(), parse_mode="HTML", reply_markup=gw_delivery_markup())
    await cq.answer()

@dp.callback_query(F.data=="gwa:delivery")
async def gwa_delivery_cb(cq:CallbackQuery):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    await cq.message.edit_text(gw_delivery_text(), parse_mode="HTML", reply_markup=gw_delivery_markup())
    await cq.answer()

@dp.callback_query(F.data=="gwa:setwallet")
async def gwa_setwallet_cb(cq:CallbackQuery, state:FSMContext):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    await state.set_state(GFlow.gw_delivery_wallet)
    await cq.message.answer("آدرس ولت GRAM جدید رو بفرست:")
    await cq.answer()

@dp.message(GFlow.gw_delivery_wallet)
async def gwa_setwallet_in(m:Message, state:FSMContext):
    if m.from_user.id != DEVELOPER_ID: return
    gdb.set_rate("gram_wallet", (m.text or "").strip())
    await state.clear()
    await m.answer(gw_delivery_text(), parse_mode="HTML", reply_markup=gw_delivery_markup())

@dp.callback_query(F.data=="gwa:setbank")
async def gwa_setbank_cb(cq:CallbackQuery, state:FSMContext):
    if cq.from_user.id != DEVELOPER_ID: await cq.answer(); return
    await state.set_state(GFlow.gw_delivery_bank)
    await cq.message.answer("یوزرنیم یا آیدی اکانت بانک برای دریافت استارز رو بفرست:")
    await cq.answer()

@dp.message(GFlow.gw_delivery_bank)
async def gwa_setbank_in(m:Message, state:FSMContext):
    if m.from_user.id != DEVELOPER_ID: return
    gdb.set_rate("stars_bank_username", (m.text or "").strip())
    await state.clear()
    await m.answer(gw_delivery_text(), parse_mode="HTML", reply_markup=gw_delivery_markup())

@dp.callback_query(F.data.startswith("gwa:list:"))
async def gwa_list_cb(cq:CallbackQuery):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    _,_,status,off = cq.data.split(":",3); off=int(off)
    rows_db = gdb.list_giveaways(status=status, limit=200)
    page = rows_db[off:off+8]
    if not page:
        await cq.message.edit_text("چیزی در این فیلتر پیدا نشد.",
                                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 فیلترها", callback_data="gwa:menu")]]))
        await cq.answer(); return
    kb_rows=[[InlineKeyboardButton(text=f"{g['title'][:28]} ({g['pay_mode']})", callback_data=f"gwa:open:{g['public_id']}")] for g in page]
    nav=[]
    if off>0: nav.append(InlineKeyboardButton(text="◀️", callback_data=f"gwa:list:{status}:{max(0,off-8)}"))
    if off+8 < len(rows_db): nav.append(InlineKeyboardButton(text="▶️", callback_data=f"gwa:list:{status}:{off+8}"))
    if nav: kb_rows.append(nav)
    kb_rows.append([InlineKeyboardButton(text="🔙 فیلترها", callback_data="gwa:menu")])
    await cq.message.edit_text(f"نتایج فیلتر «{status}» ({len(rows_db)} مورد):", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows))
    await cq.answer()

@dp.callback_query(F.data=="gwa:menu")
async def gwa_menu_back_cb(cq:CallbackQuery):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    rows=[[InlineKeyboardButton(text=label, callback_data=f"gwa:list:{key}:0")] for key,label in GW_ADMIN_FILTERS]
    await cq.message.edit_text(f"{ge('pending','🛡')} مدیریت گیووی‌ها — یک فیلتر رو انتخاب کن:", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await cq.answer()

def gwa_panel_markup(g):
    rows=[]
    if g["status"]==gdb.STATUS_PENDING:
        rows.append([InlineKeyboardButton(text="✅ تأیید", callback_data=f"gwa:approve:{g['public_id']}"),
                     InlineKeyboardButton(text="❌ رد", callback_data=f"gwa:reject:{g['public_id']}")])
    if g["status"] in (gdb.STATUS_ACTIVE, gdb.STATUS_PAUSED):
        rows.append([InlineKeyboardButton(text=("▶️ ادامه" if g["status"]==gdb.STATUS_PAUSED else "⏸ توقف"), callback_data=f"gwa:pause:{g['public_id']}"),
                     InlineKeyboardButton(text="🎲 قرعه‌کشی", callback_data=f"gwa:draw:{g['public_id']}")])
    if g["status"] != gdb.STATUS_BANNED:
        rows.append([InlineKeyboardButton(text="🚫 بن", callback_data=f"gwa:ban:{g['public_id']}")])
    rows.append([InlineKeyboardButton(text=f"➕ افزودن شانس ({g['entries_count']} شرکت‌کننده)", callback_data=f"gwa:chances:{g['public_id']}")])
    rows.append([ibtn("جدول شرکت‌کننده‌ها (گروه مدیریت)", style="primary", icon=GW_EMOJI["table"], callback_data=f"gwa:table:{g['public_id']}")])
    if g["flags_count"]:
        rows.append([InlineKeyboardButton(text=f"⚑ گزارش‌ها ({g['flags_count']})", callback_data=f"gwa:flags:{g['public_id']}")])
    rows.append([InlineKeyboardButton(text="🔙 بازگشت", callback_data="gwa:menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

@dp.callback_query(F.data.startswith("gwa:open:"))
async def gwa_open_cb(cq:CallbackQuery):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    pid = cq.data.split(":",2)[2]
    g = gdb.get_giveaway(public_id=pid)
    if not g: await cq.answer("یافت نشد.", show_alert=True); return
    text = await giveaway_card_text(g) + f"\n\n👤 owner: <code>{g['owner_id']}</code>\nکد: <code>{g['public_id']}</code>"
    await cq.message.edit_text(text, parse_mode="HTML", reply_markup=gwa_panel_markup(g))
    await cq.answer()

@dp.callback_query(F.data.startswith("gwa:approve:"))
async def gwa_approve_cb(cq:CallbackQuery):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    g = gdb.get_giveaway(public_id=cq.data.split(":",2)[2])
    from datetime import datetime as _dt, timezone as _tz
    future_start = g["starts_at"] and g["starts_at"] > db.now()
    gdb.set_status(g["id"], gdb.STATUS_SCHEDULED if future_start else gdb.STATUS_ACTIVE)
    if not future_start:
        await publish_giveaway(g["id"])
    try: await bot.send_message(g["owner_id"], f"{ge('approve','✅')} گیووی «{esc(g['title'])}» شما تأیید شد.", parse_mode="HTML")
    except Exception: pass
    await gwa_open_cb(cq)

@dp.callback_query(F.data.startswith("gwa:reject:"))
async def gwa_reject_cb(cq:CallbackQuery):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    g = gdb.get_giveaway(public_id=cq.data.split(":",2)[2])
    gdb.set_status(g["id"], gdb.STATUS_REJECTED)
    try: await bot.send_message(g["owner_id"], f"{ge('reject','❌')} گیووی «{esc(g['title'])}» شما رد شد.", parse_mode="HTML")
    except Exception: pass
    await gwa_open_cb(cq)

@dp.callback_query(F.data.startswith("gwa:pause:"))
async def gwa_pause_cb(cq:CallbackQuery):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    g = gdb.get_giveaway(public_id=cq.data.split(":",2)[2])
    gdb.set_status(g["id"], gdb.STATUS_PAUSED if g["status"]==gdb.STATUS_ACTIVE else gdb.STATUS_ACTIVE)
    await gwa_open_cb(cq)

@dp.callback_query(F.data.startswith("gwa:draw:"))
async def gwa_draw_cb(cq:CallbackQuery):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    g = gdb.get_giveaway(public_id=cq.data.split(":",2)[2])
    winners = gdb.draw_winners(g["id"])
    await announce_giveaway_result(g["id"])
    await cq.answer(f"{len(winners)} برنده انتخاب شد.", show_alert=True)
    await gwa_open_cb(cq)

@dp.callback_query(F.data.startswith("gwa:ban:"))
async def gwa_ban_start_cb(cq:CallbackQuery, state:FSMContext):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    await state.update_data(gwa_ban_pid=cq.data.split(":",2)[2])
    await state.set_state(GFlow.gw_admin_ban_reason)
    await cq.message.answer("دلیل بن رو بنویس (برای سازنده ارسال می‌شه):")
    await cq.answer()

@dp.message(GFlow.gw_admin_ban_reason)
async def gwa_ban_reason_in(m:Message, state:FSMContext):
    if not is_gw_admin(m.from_user.id): return
    data = await state.get_data()
    g = gdb.get_giveaway(public_id=data.get("gwa_ban_pid"))
    if g:
        gdb.set_status(g["id"], gdb.STATUS_BANNED, ban_reason=(m.text or "")[:300])
        try: await bot.send_message(g["owner_id"], f"{ge('ban','🚫')} گیووی «{esc(g['title'])}» بن شد.\nدلیل: {esc(m.text)}", parse_mode="HTML")
        except Exception: pass
    await state.clear()
    await m.answer("بن ثبت شد.", reply_markup=admin_kb())

@dp.callback_query(F.data.startswith("gwa:chances:"))
async def gwa_chances_start_cb(cq:CallbackQuery, state:FSMContext):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    await state.update_data(gwa_chances_pid=cq.data.split(":",2)[2])
    await state.set_state(GFlow.gw_admin_chances_user)
    await cq.message.answer("آیدی عددی کاربر مورد نظر رو بفرست:")
    await cq.answer()

@dp.message(GFlow.gw_admin_chances_user)
async def gwa_chances_user_in(m:Message, state:FSMContext):
    if not is_gw_admin(m.from_user.id): return
    if not (m.text or "").strip().lstrip("-").isdigit():
        await m.answer("آیدی عددی معتبر بفرست."); return
    await state.update_data(gwa_chances_uid=int(m.text.strip()))
    await state.set_state(GFlow.gw_admin_chances_amount)
    await m.answer("چند شانس اضافه (۰ تا ۱۰۰)؟")

@dp.message(GFlow.gw_admin_chances_amount)
async def gwa_chances_amount_in(m:Message, state:FSMContext):
    if not is_gw_admin(m.from_user.id): return
    if not (m.text or "").strip().isdigit():
        await m.answer("یک عدد بین ۰ تا ۱۰۰ بفرست."); return
    data = await state.get_data()
    g = gdb.get_giveaway(public_id=data.get("gwa_chances_pid"))
    extra = gdb.set_extra_chances(g["id"], data.get("gwa_chances_uid"), int(m.text.strip()))
    await state.clear()
    await m.answer(f"✅ شانس کاربر {data.get('gwa_chances_uid')} روی {extra} تنظیم شد.", reply_markup=admin_kb())

@dp.callback_query(F.data.startswith("gwa:table:"))
async def gwa_table_cb(cq:CallbackQuery):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    g = gdb.get_giveaway(public_id=cq.data.split(":",2)[2])
    if not g: await cq.answer("یافت نشد.", show_alert=True); return
    counts = gdb.referral_counts(g["id"])
    entries = gdb.list_entries(g["id"], limit=5000)
    rows = sorted(entries, key=lambda e: (counts.get(e["user_id"], 0), e["joined_at"]))
    lines = []
    for i, e in enumerate(rows, start=1):
        who = esc(("@"+e["username"]) if e.get("username") else (e.get("first_name") or str(e["user_id"])))
        lines.append(f"{i}. {who} · <code>{e['user_id']}</code> · دعوت: {counts.get(e['user_id'],0)}")
    header = (f"📋 <b>شرکت‌کننده‌های «{esc(g['title'])}»</b>\n"
              f"مرتب‌شده از کمترین به بیشترین دعوت · مجموع: {len(rows)}\n\n")
    if not lines:
        lines = ["— هنوز کسی شرکت نکرده —"]
    chunks, cur = [], header
    for ln in lines:
        if len(cur) + len(ln) + 1 > 3800:
            chunks.append(cur); cur = ""
        cur += ln + "\n"
    chunks.append(cur)
    try:
        for c in chunks:
            await bot.send_message(MANAGEMENT_GROUP_ID, c, parse_mode="HTML")
        await cq.answer("جدول به گروه مدیریت فرستاده شد.", show_alert=True)
    except Exception:
        log.exception("couldn't post the participants table")
        await cq.answer("ارسال به گروه نشد؛ لاگ رو ببین.", show_alert=True)

@dp.callback_query(F.data.startswith("gwa:flags:"))
async def gwa_flags_cb(cq:CallbackQuery):
    if not is_gw_admin(cq.from_user.id): await cq.answer(); return
    g = gdb.get_giveaway(public_id=cq.data.split(":",2)[2])
    with db.conn() as c:
        flags=[dict(r) for r in c.execute("SELECT * FROM giveaway_flags WHERE giveaway_id=?", (g["id"],))]
    if not flags:
        await cq.answer("گزارشی نیست.", show_alert=True); return
    text="\n\n".join(f"👤 <code>{f['reporter_id']}</code>: {esc(f['reason'])}" for f in flags)
    await cq.message.answer(f"⚑ گزارش‌های این گیووی:\n\n{text}", parse_mode="HTML")
    await cq.answer()

# ---------------- scheduler: 5-minute reminder, auto-draw, win/loss messages ----------------

async def publish_giveaway(gid):
    """Marks a giveaway active, posts its banner (with a join button) to every
    required channel exactly once, and drops a plain 'started' notice in the
    management group -- no approval buttons here, this only ever runs once a
    giveaway has already cleared payment/approval/its own scheduled start."""
    g = gdb.get_giveaway(gid=gid)
    if not g:
        return
    if g["status"] != gdb.STATUS_ACTIVE:
        gdb.set_status(gid, gdb.STATUS_ACTIVE)
        g = gdb.get_giveaway(gid=gid)
    if not g["channels_posted"] and g["channels"]:
        me = await bot.get_me()
        join_url = f"https://t.me/{me.username}?start=giveaway_{g['public_id']}"
        markup = InlineKeyboardMarkup(inline_keyboard=[[ibtn("🎟 شرکت کنید", style="success", url=join_url)]])
        caption = g["banner_text"] or f"🎁 {esc(g['title'])}\n{esc(g['prize_text'])}"
        for ch in g["channels"]:
            try:
                if g["banner_file_id"]:
                    await bot.send_photo(ch, g["banner_file_id"], caption=caption, parse_mode="HTML", reply_markup=markup)
                else:
                    await bot.send_message(ch, caption, parse_mode="HTML", reply_markup=markup)
            except Exception:
                log.exception("couldn't post the giveaway banner to %s", ch)
        gdb.update_fields(gid, channels_posted=1)
    try:
        await bot.send_message(MANAGEMENT_GROUP_ID, f"{ge('started','🟢')} گیووی «{esc(g['title'])}» شروع شد.")
    except Exception:
        pass

async def announce_giveaway_result(gid):
    g = gdb.get_giveaway(gid=gid)
    winners = gdb.winners_of(gid)
    winner_ids = {w["user_id"]: w for w in winners}
    # 1) public result in every required channel: a table (same style as the top list) + a warm text
    if winners and g["channels"]:
        names = {e["user_id"]: (("@"+e["username"]) if e.get("username") else (e.get("first_name") or str(e["user_id"])))
                 for e in gdb.list_entries(gid, limit=5000)}
        rows = [[str(w["rank"]), names.get(w["user_id"], str(w["user_id"])), w["prize_text"]] for w in winners]
        for ch in g["channels"]:
            try:
                await send_rich_table(
                    ch,
                    f"🎉 برندگان قرعه‌کشی «{g['title']}»",
                    ["رتبه", "برنده", "جایزه"], rows,
                    footer="✨ تبریک به برندگان! برای دریافت جایزه وارد ربات بشید و درخواست بدید. 💛")
            except Exception:
                log.exception("couldn't post the winners to %s", ch)
    # 2) private message to every participant (winners get the claim button)
    for e in gdb.list_entries(gid, limit=5000):
        uid = e["user_id"]
        if uid in winner_ids:
            w = winner_ids[uid]
            text = (f"{ge('trophy','🏆')} <b>تبریک! شما برنده شدید 🎉</b>\n\n"
                    f"{ge('trophy','🎰')} قرعه‌کشی {esc(g['title'])} به پایان رسید\n"
                    f"🎁 جایزه شما: {esc(w['prize_text'])}\n🥇 رتبه: {w['rank']}\n\n"
                    f"برای دریافت جایزه دکمه‌ی زیر رو بزن.")
            try:
                await bot.send_message(uid, text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[[InlineKeyboardButton(text=f"{ge('claim','💰')} درخواست دریافت جایزه",
                                                            callback_data=f"claim:{w['id']}")]]))
            except Exception: pass
            continue
        else:
            text = (f"{ge('trophy','🎰')} <b>قرعه‌کشی {esc(g['title'])} به پایان رسید</b>\n\n"
                    f"{ge('lost','❌')} متأسفانه این‌بار جزو برنده‌ها نبودی.\n"
                    f"🍀 شانستو توی قرعه‌کشی‌های بعدی امتحان کن!")
        try: await bot.send_message(uid, text, parse_mode="HTML")
        except Exception: pass

async def giveaway_scheduler():
    from datetime import datetime, timezone
    while True:
        try:
            for g in gdb.list_giveaways(status=gdb.STATUS_SCHEDULED, limit=500):
                if g.get("legacy"): continue
                if not g["starts_at"] or g["starts_at"] <= db.now():
                    await publish_giveaway(g["id"])
            for g in gdb.list_giveaways(status=gdb.STATUS_ACTIVE, limit=500):
                if g.get("legacy"): continue
                try:
                    ends = datetime.fromisoformat(g["ends_at"])
                except Exception:
                    continue
                remain = (ends - datetime.now(timezone.utc)).total_seconds()
                if remain <= 0:
                    gdb.draw_winners(g["id"])
                    await announce_giveaway_result(g["id"])
                    continue
                if remain <= 300 and g["id"] not in GW_REMINDED:
                    GW_REMINDED.add(g["id"])
                    channel_lines = "\n".join(f"{i+1}  -  {c}" for i, c in enumerate(g["channels"])) or "—"
                    text = (f"⏰ <b>فقط ۵ دقیقه تا پایان قرعه‌کشی مونده!</b>\n\n"
                            f"{ge('trophy','🎰')} قرعه‌کشی {esc(g['title'])} داره تموم می‌شه\n"
                            f"🏆 جایزه: {esc(g['prize_text'])}\n\n"
                            f"📢 کانال‌های قرعه‌کشی:\n{channel_lines}")
                    for e in gdb.list_entries(g["id"], limit=5000):
                        try: await bot.send_message(e["user_id"], text, parse_mode="HTML")
                        except Exception: pass
        except Exception:
            log.exception("giveaway_scheduler tick failed")
        await asyncio.sleep(30)


# ---- diagnostic: log every incoming update before any handler sees it ----
from aiogram import BaseMiddleware as _BM

class _UpdateLog(_BM):
    async def __call__(self, handler, event, data):
        try:
            msg = getattr(event, "message", None) or getattr(event, "edited_message", None) \
                or getattr(event, "callback_query", None) or getattr(event, "my_chat_member", None)
            chat = getattr(msg, "chat", None) or getattr(getattr(msg, "message", None), "chat", None)
            log.info("UPDATE id=%s kind=%s chat=%s type=%s text=%r", event.update_id,
                     "msg" if msg is not None else "other",
                     getattr(chat, "id", None), getattr(chat, "type", None),
                     (getattr(msg, "text", None) or "")[:40])
        except Exception:
            log.exception("update log failed")
        return await handler(event, data)

dp.update.outer_middleware(_UpdateLog())
group_games.register(dp)  # group /game, /end and dice handlers must come before the catch-all
@dp.message()
async def fallback(m:Message):
    if m.chat.id==MANAGEMENT_GROUP_ID: return
    await m.answer("لطفاً از دکمه‌های منو استفاده کنید یا /start را بزنید.",reply_markup=home(m.from_user.id))

class BlockedUserMiddleware:
    async def __call__(self, handler, event, data):
        user_obj=getattr(event,"from_user",None)
        chat=getattr(event,"chat",None)
        if chat is None and getattr(event,"message",None): chat=event.message.chat
        if chat is not None and chat.type != "private" and chat.id != MANAGEMENT_GROUP_ID: return None
        if user_obj and not user_obj.is_bot:
            if chat is not None and chat.type == "private" and not db.is_staff(user_obj.id) and db.setting("bot_enabled","1") != "1": return None
            u=db.user(user_obj.id)
            if u and u["blocked"]:
                if hasattr(event,"answer"):
                    await event.answer("دسترسی شما به این ربات مسدود شده است. در صورت اعتراض با مدیریت تماس بگیرید.")
                return None
            is_start_message = isinstance(event, Message) and bool(event.text) and event.text.split()[0].split("@",1)[0] == "/start"
            is_joincheck = isinstance(event, CallbackQuery) and event.data == "ba:joincheck"
            if db.setting("force_join_enabled","0")=="1" and chat is not None and chat.type=="private" and not is_start_message and not is_joincheck:
                missing=await missing_mandatory_channels(user_obj.id)
                if missing:
                    notice=f"{custom_emoji('5823442050934116771','🔒')} <b>برای استفاده از ربات باید ابتدا عضو تمام کانال‌های زیر شوید.</b>"
                    if isinstance(event, CallbackQuery):
                        await event.answer("ابتدا عضو تمام کانال‌های اجباری شوید.",show_alert=True)
                        if event.message:
                            await event.message.answer(notice,parse_mode="HTML",reply_markup=mandatory_join_markup(missing))
                    elif isinstance(event, Message):
                        await event.answer(notice,parse_mode="HTML",reply_markup=mandatory_join_markup(missing))
                    return None
        return await handler(event,data)

dp.message.outer_middleware(BlockedUserMiddleware())
dp.callback_query.outer_middleware(BlockedUserMiddleware())

@dp.callback_query(F.data=="ba:joincheck")
async def mandatory_join_check(cq:CallbackQuery,state:FSMContext):
    missing=await missing_mandatory_channels(cq.from_user.id)
    if missing:
        await cq.answer("هنوز عضویت همه کانال‌ها تأیید نشده است.",show_alert=True)
        try: await cq.message.edit_reply_markup(reply_markup=mandatory_join_markup(missing))
        except Exception: pass
        return
    await cq.answer("عضویت تأیید شد.")
    existing=db.user(cq.from_user.id)
    db.upsert_user(cq.from_user)
    if not existing:
        await send_report(f"{custom_emoji('5823678145286382134','👤')} <b>ثبت‌نام کاربر جدید</b>\\nکاربر: {user_mention(cq.from_user.id,cq.from_user.first_name,cq.from_user.username)}\\nشناسه: <code>{cq.from_user.id}</code>")
    pending=(await state.get_data()).get("pending_bonus_start")
    await state.clear()
    if pending:
        await deliver_bonus_claim(cq.from_user.id,cq.from_user.first_name,cq.from_user.username,pending,cq.message)
    else:
        await cq.message.answer("عضویت شما تأیید شد. حالا می‌توانید از منوی ربات استفاده کنید.",reply_markup=home(cq.from_user.id))


async def notify_owner_deploy():
    """Best-effort PV to the owner when a new deploy finishes booting.
    Bot API can only DM a user by @username if that user has already
    started a chat with this bot at least once; OWNER_NOTIFY_CHAT_ID is a
    reliable fallback (the numeric chat id from a /start the owner already
    sent)."""
    text=(f"{custom_emoji('4990533856563036953','✅')} <b>دیپلوی جدید بالا آمد</b>\n"
          f"ربات: {BOT_NAME}\nزمان: <code>{db.now()}</code>")
    target=OWNER_NOTIFY_CHAT_ID or OWNER_NOTIFY_USERNAME
    if not target:
        return
    try:
        await bot.send_message(target,text)
    except Exception as e:
        log.warning("could not DM owner at %s on deploy: %s",target,e)
        if OWNER_NOTIFY_USERNAME and target!=str(OWNER_ID):
            try: await bot.send_message(OWNER_ID,text)
            except Exception: pass

async def main():
    db.init_db(OWNER_ID,DEVELOPER_ID)
    gdb.init_db()
    gdb.mark_legacy_once()
    group_games.init_games_db()
    if db.setting("force_join_v11_migrated","0") != "1":
        if db.mandatory_channels():
            db.set_setting("force_join_enabled","1")
        db.set_setting("force_join_v11_migrated","1")
    db.set_setting("management_group_id",str(MANAGEMENT_GROUP_ID))
    db.set_setting("report_group_id",str(REPORT_GROUP_ID))
    await bot.delete_webhook(drop_pending_updates=False)
    runner=await build_webapp(bot,missing_mandatory_channels,custom_emoji,MANAGEMENT_GROUP_ID,OWNER_ID,is_admin_fn=is_gw_admin)
    site=aiohttp.web.TCPSite(runner,"0.0.0.0",WEB_PORT)
    await site.start()
    log.info("Mini App web server listening on :%s",WEB_PORT)
    asyncio.create_task(hourly_report())
    asyncio.create_task(hourly_backup())
    asyncio.create_task(daily_backup())
    asyncio.create_task(stars_watch.run_forever())
    asyncio.create_task(gram_watch.run_forever())
    asyncio.create_task(giveaway_scheduler())
    group_games.start_game_watchdog(bot)
    group_games.start_lottery_watchdog(bot)
    await notify_owner_deploy()
    log.info("Boostly Ads started with long polling")
    await dp.start_polling(bot,allowed_updates=dp.resolve_used_update_types())

if __name__=="__main__": asyncio.run(main())
