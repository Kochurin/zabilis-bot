"""Картинки: расписка (тетрадный лист) и грамота. Такие же рисует страница: site/cards.js."""
from __future__ import annotations

import io
import math
import re
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from config import ROOT

W = 1080
INK, RED, GRID, PAPER = "#1f3a93", "#c8322b", "#c9dcea", "#fbfaf4"
NAVY, PLATE = "#13233f", 170
GOLD, CREAM, BROWN = "#b98a2f", "#fbf3dd", "#4a2f1b"


@lru_cache(64)
def font(name: str, size: int, weight: int = 0) -> ImageFont.FreeTypeFont:
    file = {"hand": "Caveat.ttf", "text": "GolosText.ttf", "head": "YesevaOne-Regular.ttf"}[name]
    f = ImageFont.truetype(ROOT / "fonts" / file, size)
    if weight:
        f.set_variation_by_axes([weight])
    return f


def plain(text: str, spare: str = "") -> str:
    """Эмодзи и редкие знаки шрифты не умеют, вместо квадратов убираем их."""
    text = re.sub(r"[^\u0020-\u007e\u00a0-\u00ff\u0400-\u045f\u0490\u0491\u2013\u2014\u2018-\u201e\u2026№]", "", text)
    return " ".join(text.split()) or spare


def wrap(draw, text: str, f, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        while draw.textlength(word, f) > width:
            cut = next(i for i in range(len(word), 0, -1) if draw.textlength(word[:i], f) <= width or i == 1)
            if line:
                lines.append(line)
                line = ""
            lines.append(word[:cut])
            word = word[cut:]
        probe = f"{line} {word}".strip()
        if draw.textlength(probe, f) <= width:
            line = probe
        else:
            lines.append(line)
            line = word
    return lines + [line] if line else lines


def block(draw, xy, text, name, size, width, rows, fill, weight=0, anchor="la", lead=1.02, low=30) -> int:
    """Абзац, который сам уменьшает кегль, пока не влезет. Возвращает нижнюю границу."""
    while True:
        f = font(name, size, weight)
        lines = wrap(draw, text, f, width)
        if len(lines) <= rows or size <= low:
            break
        size -= 4
    if len(lines) > rows:
        lines = lines[:rows]
        lines[-1] = lines[-1][:-1].rstrip() + "…"
    x, y = xy
    for line in lines:
        draw.text((x, y), line, font=f, fill=fill, anchor=anchor)
        y += int(size * lead)
    return y


def line(draw, xy, text, name, size, width, fill, weight=0, anchor="ls", low=36) -> None:
    """Одна строка по базовой линии: сначала мельче, потом с многоточием."""
    while size > low and draw.textlength(text, font(name, size, weight)) > width:
        size -= 2
    f = font(name, size, weight)
    if draw.textlength(text, f) > width:
        while draw.textlength(text + "…", f) > width:
            text = text[:-1]
        text += "…"
    draw.text(xy, text, font=f, fill=fill, anchor=anchor)


def png(img: Image.Image) -> bytes:
    out = io.BytesIO()
    img.convert("RGB").save(out, "PNG")
    return out.getvalue()


def stamp(img: Image.Image, center, radius: int, top: str, mid: str, color=RED, angle=-14) -> None:
    s = radius * 2 + 20
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    c = s // 2
    for r, w in ((radius, 7), (radius - 16, 3)):
        d.ellipse([c - r, c - r, c + r, c + r], outline=color, width=w)
    size = 60
    while d.textlength(top, font("head", size)) > radius * 1.62:
        size -= 2
    d.text((c, c - 14), top, font=font("head", size), fill=color, anchor="mm")
    d.text((c, c + 42), mid, font=font("text", 30, 600), fill=color, anchor="mm")
    layer.putalpha(layer.getchannel("A").point(lambda a: int(a * .82)))
    layer = layer.rotate(-angle, Image.BICUBIC)
    img.paste(layer, (center[0] - s // 2, center[1] - s // 2), layer)


def ad_plate(img: Image.Image) -> Image.Image:
    """Плашка SkyrimVPN под картинкой: крупная, чтобы читалась и в уменьшенном виде."""
    w, h = img.size
    out = Image.new("RGB", (w, h + PLATE), NAVY)
    out.paste(img, (0, 0))
    d = ImageDraw.Draw(out)
    logo = Image.open(ROOT / "site" / "vpn-logo.png").convert("RGBA").resize((138, 138), Image.LANCZOS)
    out.paste(logo, (48, h + 16), logo)
    d.text((204, h + 78), "SkyrimVPN", font=font("head", 70), fill="#ffffff", anchor="ls")
    d.text((206, h + 134), "@SkyrimVPN_bot, 3 дня бесплатно", font=font("text", 38, 600), fill="#ffd98a", anchor="ls")
    d.text((w - 48, h + 58), "Реклама", font=font("text", 30, 500), fill="#d5deee", anchor="rs")
    return out


def receipt(topic: str, yes: str, no: str, due: str, stake: str, made: str, ad: bool = True) -> bytes:
    h = 1230
    img = Image.new("RGB", (W, h), PAPER)
    d = ImageDraw.Draw(img)
    for p in range(0, max(W, h), 45):
        d.line([(p, 0), (p, h)], fill=GRID, width=2)
        d.line([(0, p), (W, p)], fill=GRID, width=2)
    d.line([(945, 0), (945, h)], fill="#e79a94", width=4)
    d.text((80, 62), "Расписка", font=font("head", 104), fill=INK)
    d.text((84, 196), "Мы, нижеподписавшиеся, забились:", font=font("text", 34, 500), fill="#56607a")
    y = block(d, (80, 250), f"«{plain(topic, 'спор без слов')}»", "hand", 96, 830, 4, INK, 700, lead=.9, low=52)
    y = max(y + 34, 560)
    for label, name in (("Так и будет:", yes), ("Не будет:", no)):
        d.text((84, y + 22), label, font=font("text", 34, 500), fill="#56607a")
        line(d, (344, y + 66), plain(name, "Участник"), "hand", 72, 555, INK, 700)
        d.line([(336, y + 78), (905, y + 78)], fill=INK, width=2)
        y += 104
    y += 14
    d.text((84, y + 16), "Вскрываем:", font=font("text", 34, 500), fill="#56607a")
    d.text((340, y), due, font=font("hand", 68, 700), fill=RED)
    y += 100
    if stake:
        d.text((84, y + 6), "Кто неправ,", font=font("text", 34, 500), fill="#56607a")
        block(d, (340, y - 8), plain(stake), "hand", 62, 560, 2, INK, 700, lead=.86, low=40)
    stamp(img, (790, 1080), 124, "ЗАБИЛИСЬ", made)
    return png(ad_plate(img) if ad else img)


def leaf(d, x, y, a, size, fill) -> None:
    pts = []
    for t in range(0, 21):
        k = t / 20
        w = math.sin(k * math.pi) * size * .22
        pts.append((k * size, w))
    pts += [(px, -py) for px, py in reversed(pts)]
    d.polygon([(x + px * math.cos(a) - py * math.sin(a), y + px * math.sin(a) + py * math.cos(a)) for px, py in pts], fill=fill)


def diploma(winner: str, topic: str, loser: str, said: str, span: str, how: str, ad: bool = True) -> bytes:
    h = 1350
    img = Image.new("RGB", (W, h), CREAM)
    d = ImageDraw.Draw(img)
    d.rectangle([28, 28, W - 28, h - 28], outline=RED, width=16)
    d.rectangle([56, 56, W - 56, h - 56], outline=GOLD, width=4)
    for cx, cy in ((56, 56), (W - 56, 56), (56, h - 56), (W - 56, h - 56)):
        d.regular_polygon((cx, cy, 34), 4, rotation=0, fill=CREAM, outline=GOLD, width=4)
        d.regular_polygon((cx, cy, 16), 4, rotation=0, fill=RED)
    c = W // 2
    for i in range(9):  # лавровый венок
        t = math.radians(100 + i * 17)
        for side in (1, -1):
            x, y = c + side * math.cos(t) * 118, 218 + math.sin(t) * 104
            a = t + math.pi / 2
            for bend in (.55, -.55):
                aa = a + bend
                leaf(d, x, y, aa if side == 1 else math.pi - aa, 44, GOLD)
    d.text((c, 214), "1:0", font=font("head", 92), fill=RED, anchor="mm")
    d.text((c, 420), "ГРАМОТА", font=font("head", 158), fill=RED, anchor="mm")
    d.text((c, 540), "вручается за правоту в споре", font=font("text", 36, 500), fill=BROWN, anchor="mm")
    line(d, (c, 690), plain(winner, "Участник"), "head", 128, 860, BROWN, anchor="ms", low=50)
    d.line([(150, 736), (W - 150, 736)], fill=GOLD, width=3)
    y = block(d, (c, 770), f"«{plain(topic, 'спор без слов')}»", "hand", 76, 850, 3, INK, 700, anchor="ma", lead=.92, low=46)
    y = max(y + 24, 980)
    y = block(d, (c, y), f"{plain(loser, 'Соперник')} в ответ: «{said}». Время рассудило", "text", 34, 840, 2, BROWN, 500, "ma", 1.35, 26)
    d.text((110, 1185), span, font=font("text", 30, 500), fill=BROWN, anchor="lm")
    d.text((110, 1232), how, font=font("text", 30, 500), fill=BROWN, anchor="lm")
    stamp(img, (860, 1165), 108, "ПРАВОТА", "доказана", angle=-10)
    return png(ad_plate(img) if ad else img)
