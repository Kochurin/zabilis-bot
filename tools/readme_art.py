"""Картинки для README: docs/screen.png и docs/vpn.png."""
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
import card

a = Image.open(io.BytesIO(card.receipt("До лета Ваня не бросит курить", "Ваня", "Аня", "1 июня 2027", "печёт блины на всех", "22.12.2026", False)))
b = Image.open(io.BytesIO(card.diploma("Аня", "До лета Ваня не бросит курить", "Ваня", "так и будет", "22.12.2026 – 01.06.2027", "Итог признали обе стороны", False)))
for im in (a, b):
    im.thumbnail((500, 640))
sheet = Image.new("RGB", (1100, 690), "#e9eef5")
sheet.paste(a, (33, (690 - a.height) // 2))
sheet.paste(b, (567, (690 - b.height) // 2))
sheet.save(ROOT / "docs" / "screen.png", optimize=True)

v = Image.new("RGB", (1100, 190), card.NAVY)
d = ImageDraw.Draw(v)
logo = Image.open(ROOT / "site" / "vpn-logo.png").convert("RGBA").resize((150, 150), Image.LANCZOS)
v.paste(logo, (34, 20), logo)
d.text((210, 92), "SkyrimVPN", font=card.font("head", 70), fill="#ffffff", anchor="ls")
d.text((212, 148), "3 дня бесплатно в Telegram · Реклама", font=card.font("text", 34, 600), fill="#d5deee", anchor="ls")
d.rounded_rectangle([790, 55, 1062, 135], 14, fill="#ffd98a")
d.text((926, 95), "Попробовать", font=card.font("text", 36, 700), fill=card.NAVY, anchor="mm")
v.save(ROOT / "docs" / "vpn.png", optimize=True)
