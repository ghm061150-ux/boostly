"""Renders the profile card as a JPEG (Telegram inline photo results need JPEG).

The card is built from values passed in the URL, which are signed with the bot
token (see sign_card), so the endpoint can't be used to look up arbitrary users.
"""
import hashlib
import hmac
import io
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_REG = os.path.join(HERE, "public", "fonts", "DejaVuSans.ttf")
FONT_BOLD = os.path.join(HERE, "public", "fonts", "DejaVuSans-Bold.ttf")
LOGO = os.path.join(HERE, "public", "logo.png")
W, H = 900, 520


def sign_card(bot_token, uid, name, premium, created, won, joined):
    payload = f"{uid}|{name}|{int(bool(premium))}|{created}|{won}|{joined}"
    return hmac.new(bot_token.encode(), payload.encode(), hashlib.sha256).hexdigest()[:24]


def verify_card(bot_token, uid, name, premium, created, won, joined, sig):
    return hmac.compare_digest(sign_card(bot_token, uid, name, premium, created, won, joined), sig)


def _font(path, size):
    return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)


def _text(d, xy, text, font, fill, anchor="la"):
    try:
        d.text(xy, text, font=font, fill=fill, anchor=anchor, direction="rtl", language="fa")
    except Exception:
        d.text(xy, text, font=font, fill=fill, anchor=anchor)


def render_card(name, premium, created, won, joined):
    bg = Image.new("RGBA", (W, H), (20, 24, 48, 255))
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for (x, y), c, r in [((180, 140), (10, 155, 255), 260), ((760, 120), (168, 85, 247), 220),
                         ((700, 430), (255, 120, 170), 230), ((120, 420), (18, 165, 148), 200)]:
        ld.ellipse([x - r, y - r, x + r, y + r], fill=c + (255,))
    bg = Image.alpha_composite(bg, layer.filter(ImageFilter.GaussianBlur(70)))
    x0, y0, x1, y1 = 40, 40, W - 40, H - 40
    region = bg.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(18))
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, x1 - x0 - 1, y1 - y0 - 1], radius=38, fill=255)
    bg.paste(region, (x0, y0), mask)
    tint = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(tint).rounded_rectangle([x0, y0, x1, y1], radius=38, fill=(255, 255, 255, 50))
    img = Image.alpha_composite(bg, tint)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0, y0, x1, y1], radius=38, outline=(255, 255, 255, 170), width=3)

    # avatar (initial on a gradient disc) on the left
    av = Image.new("RGBA", (180, 180), (0, 0, 0, 0))
    ad = ImageDraw.Draw(av)
    for y in range(180):
        t = y / 180
        ad.line([(0, y), (180, y)], fill=(int(120 + 100 * t), int(80 + 60 * t), int(230 - 40 * t), 255))
    am = Image.new("L", (180, 180), 0)
    ImageDraw.Draw(am).ellipse([0, 0, 179, 179], fill=255)
    av.putalpha(am)
    img.alpha_composite(av, (80, 90))
    d = ImageDraw.Draw(img)
    d.ellipse([78, 88, 262, 272], outline=(255, 255, 255, 255), width=5)
    initial = (name.strip()[:1] or "?").upper()
    _text(d, (170, 178), initial, _font(FONT_BOLD, 70), "white", "mm")

    # logo on the right, on a frosted tile
    if os.path.exists(LOGO):
        logo = Image.open(LOGO).convert("RGBA")
        logo.thumbnail((120, 120))
        tile = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(tile).rounded_rectangle([W - 80 - 140, 80, W - 80, 220], radius=26, fill=(255, 255, 255, 235))
        img = Image.alpha_composite(img, tile)
        img.alpha_composite(logo, (W - 80 - 140 + (140 - logo.width) // 2, 80 + (140 - logo.height) // 2))
    d = ImageDraw.Draw(img)

    _text(d, (300, 108), name[:24], _font(FONT_BOLD, 46), "white")
    if premium:
        d.rounded_rectangle([300, 170, 370, 200], radius=10, fill=(255, 255, 255, 240))
        _text(d, (335, 185), "TGP", _font(FONT_BOLD, 20), (10, 155, 255), "mm")
    d.line([(80, 292), (W - 80, 292)], fill=(255, 255, 255, 140), width=2)

    stats = [(created, "ساخته‌شده", (10, 155, 255)), (won, "برنده", (18, 165, 148)),
             (joined, "شرکت‌کرده", (255, 160, 40))]
    for i, (v, label, color) in enumerate(stats):
        sx = 80 + i * 260
        box = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        bd = ImageDraw.Draw(box)
        bd.rounded_rectangle([sx + 4, 330, sx + 224, 470], radius=24, fill=(0, 0, 0, 60))
        bd.rounded_rectangle([sx, 326, sx + 220, 466], radius=24, fill=(255, 255, 255, 240))
        img = Image.alpha_composite(img, box)
        d = ImageDraw.Draw(img)
        _text(d, (sx + 110, 376), str(v), _font(FONT_BOLD, 72), color, "mm")
        _text(d, (sx + 110, 442), label, _font(FONT_BOLD, 26), (40, 50, 70), "mm")

    out = io.BytesIO()
    img.convert("RGB").save(out, format="JPEG", quality=92)
    return out.getvalue()
