"""Сборка страницы в dist/. Настройки через окружение: BOT=юзернейм бота без @, AD=0 убирает всю рекламу."""
import os
import shutil
import sys
from pathlib import Path

from fontTools import subset
from PIL import Image, ImageDraw

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
import card

DIST = ROOT / "dist"
TEXT = "U+0020-007E,U+00A0-00FF,U+0400-045F,U+0490-0491,U+2013-2014,U+2018-201E,U+2026,U+2116,U+20BD"


def fonts() -> None:
    (DIST / "fonts").mkdir()
    for src, name in (("Caveat", "hand"), ("GolosText", "body"), ("YesevaOne-Regular", "head")):
        subset.main([str(ROOT / "fonts" / f"{src}.ttf"), f"--unicodes={TEXT}", "--flavor=woff2", "--layout-features=*",
                     f"--output-file={DIST / 'fonts' / (name + '.woff2')}"])
    for lic in (ROOT / "fonts").glob("*-OFL.txt"):
        shutil.copy(lic, DIST / "fonts")


def og(ad: bool) -> None:
    img = Image.new("RGB", (1200, 630), card.PAPER)
    d = ImageDraw.Draw(img)
    for p in range(0, 1200, 42):
        d.line([(p, 0), (p, 630)], fill=card.GRID, width=2)
        d.line([(0, p), (1200, p)], fill=card.GRID, width=2)
    d.text((60, 46), "Забились?", font=card.font("head", 130), fill=card.INK)
    d.text((66, 232), "«До лета Ваня", font=card.font("hand", 96, 700), fill=card.INK)
    d.text((66, 322), "не бросит курить»", font=card.font("hand", 96, 700), fill=card.INK)
    card.stamp(img, (970, 290), 160, "ЗАБИЛИСЬ", "без денег")
    bottom = 470
    if ad:
        d.rectangle([0, bottom, 1200, 630], fill=card.NAVY)
        logo = Image.open(ROOT / "site" / "vpn-logo.png").convert("RGBA").resize((130, 130), Image.LANCZOS)
        img.paste(logo, (56, bottom + 15), logo)
        d.text((212, bottom + 76), "SkyrimVPN", font=card.font("head", 66), fill="#ffffff", anchor="ls")
        d.text((214, bottom + 128), "3 дня бесплатно в Telegram", font=card.font("text", 36, 600), fill="#ffd98a", anchor="ls")
        d.text((1140, bottom + 76), "Реклама", font=card.font("text", 30, 500), fill="#d5deee", anchor="rs")
    else:
        d.text((66, 520), "Расписка о споре, а в срок грамота", font=card.font("text", 40, 600), fill=card.INK)
    img.save(DIST / "og.png", optimize=True)


def icon() -> None:
    img = Image.new("RGB", (192, 192), card.PAPER)
    card.stamp(img, (96, 96), 90, "1:0", "", angle=-12)
    img.save(DIST / "icon.png", optimize=True)


def main() -> None:
    ad, bot = os.environ.get("AD", "1") != "0", os.environ.get("BOT", "").strip().lstrip("@")
    if bot and not bot.replace("_", "").isalnum():
        raise SystemExit("BOT: только юзернейм")
    shutil.rmtree(DIST, ignore_errors=True)
    shutil.copytree(ROOT / "site", DIST)
    shutil.copy(ROOT / "rules.json", DIST)
    (DIST / "config.js").write_text(f'window.CFG = {{ ad: {str(ad).lower()}, bot: "{bot}" }};\n', encoding="utf-8")
    (DIST / ".nojekyll").write_text("")
    fonts()
    og(ad)
    icon()
    print("dist готов:", "с рекламой" if ad else "без рекламы", "|", "бот @" + bot if bot else "бот не задан")


main()
