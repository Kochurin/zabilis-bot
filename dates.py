"""Срок обычными словами. Время местное, без часового пояса. Тот же разбор для страницы: site/dates.js.
Оба варианта проверяются одним набором tests/dates.json."""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta

NOON = 12
MAX_DAYS = 1100
L, R = r"(?<![а-яa-z0-9])", r"(?![а-яa-z0-9])"
MONTH = (r"(январ[яьюе]|феврал[яьюе]|март[ауе]?|апрел[яьюе]|ма[йяюе]|июн[яьюе]|июл[яьюе]|август[ауе]?|"
         r"сентябр[яьюе]|октябр[яьюе]|ноябр[яьюе]|декабр[яьюе])")
KEYS = ["янв", "фев", "мар", "апр", "ма", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]
SEASON = r"(лет[оауе]м?|осен[ьию]ю?|зим[аыуе]|зимой|весн[аыуе]|весной)"
SEASONS = {"лет": 6, "осе": 9, "зим": 12, "вес": 3}
WEEKDAY = r"(понедельник[ау]?|вторник[ау]?|сред[аыуе]|четверг[ау]?|пятниц[аыуе]|суббот[аыуе]|воскресень[ею]|воскресенья)"
WEEKDAYS = ["пон", "вто", "сре", "чет", "пят", "суб", "вос"]
NEXT = r"((?:следующ|ближайш|эт)[а-я]{1,3}\s+)?"
WORDS = {"пару": 2, "полтора": 1.5, "полторы": 1.5, "один": 1, "одну": 1, "два": 2, "две": 2, "три": 3, "четыре": 4,
         "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10}
UNIT = r"(минут[уы]?|час(?:а|ов)?|день|дня|дней|сутки|суток|недел[юиья]|недель|месяц(?:а|ев)?|квартал|год(?:а)?|лет)"
COUNT = r"(?:(\d{1,3}(?:[.,]5)?|" + "|".join(WORDS) + r")\s+)?"


class DateError(ValueError):
    """Срок понятен, но не годится. Текст можно показать человеку."""


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("ё", "е")).strip()


def month_of(word: str) -> int:
    return next(i + 1 for i, k in enumerate(KEYS) if word.startswith(k) and (k != "ма" or len(word) == 3))


def month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def add_months(day: date, n: int) -> date:
    y, m = divmod(day.year * 12 + day.month - 1 + n, 12)
    return date(y, m + 1, min(day.day, calendar.monthrange(y, m + 1)[1]))


def make(year: int, month: int, day: int) -> date:
    try:
        return date(year, month, day)
    except ValueError:
        raise DateError("Такого числа в календаре нет. Проверьте день и месяц") from None


def rolled(today: date, month: int, day: int, year: str | None) -> date:
    """Без года берём ближайшую такую дату впереди."""
    if year:
        return make(int(year) + (2000 if len(year) == 2 else 0), month, day)
    for y in range(today.year, today.year + 5):
        if (month, day) == (2, 29) and not calendar.isleap(y):
            continue
        got = make(y, month, day)
        if got >= today:
            return got
    raise DateError("Не нашёл такую дату")


def season_span(today: date, month: int, year: str | None, nxt: bool) -> tuple[date, date]:
    def span(y: int) -> tuple[date, date]:
        return date(y, month, 1), month_end(*((y + 1, 2) if month == 12 else (y, month + 2)))
    if year:
        return span(int(year))
    y = today.year - 1
    while span(y)[1] < today:
        y += 1
    if nxt and span(y)[0].year == today.year:
        y += 1
    return span(y)


def clock(tail: str) -> tuple[int, int] | None:
    m = re.match(r"^[\s,]*(?:в |к )?(\d{1,2}):(\d{2})" + R, tail)
    if m:
        return (int(m[1]), int(m[2])) if int(m[1]) < 24 and int(m[2]) < 60 else None
    m = re.match(r"^[\s,]*(?:в |к )(\d{1,2})(?: (утра|дня|вечера|ночи|час(?:а|ов)?))" + R, tail)
    if m and int(m[1]) < 24:
        h = int(m[1])
        return (h + 12 if m[2] in ("дня", "вечера") and h < 12 else h), 0
    m = re.match(r"^[\s,]*(?:к )?(утром|утру|днем|вечером|вечеру)" + R, tail)
    return ({"у": 10, "д": 14, "в": 19}[m[1][0]], 0) if m else None


def parse(text: str, now: datetime, whole: bool = False) -> datetime | None:
    """Первый понятный срок в тексте. whole: человек отвечал именно на вопрос о сроке, годится и «месяц», и «лето»."""
    t, today = norm(text), now.date()
    if whole and re.fullmatch(COUNT + UNIT + "|полгода|полчаса", t):
        t = "через " + t
    if whole:
        only = clock(t)
        if only and re.fullmatch(r"(?:в |к )?(\d{1,2}:\d{2}|\d{1,2} (утра|дня|вечера|ночи|час(а|ов)?)|вечером|вечеру|утром|днем)", t):
            got = datetime(today.year, today.month, today.day, *only)
            return check(got if got > now else got + timedelta(days=1), now)
    found = find(t, now, whole)
    if found is None:
        return None
    day, end = found
    if isinstance(day, datetime):
        return check(day, now)
    at = clock(t[end:])
    got = datetime(day.year, day.month, day.day, *(at or (NOON, 0)))
    if not at and day == today:
        got = next((g for g in (got, got.replace(hour=21), got.replace(hour=23, minute=59)) if g > now + timedelta(minutes=30)), got)
    return check(got, now)


def check(got: datetime, now: datetime) -> datetime:
    if got < now + timedelta(minutes=5):
        raise DateError("Это время уже прошло или наступит через пару минут. Назовите срок подальше")
    if got > now + timedelta(days=MAX_DAYS):
        raise DateError("Это слишком далеко. Самый длинный спор: три года")
    return got


def find(t: str, now: datetime, whole: bool) -> tuple[date | datetime, int] | None:
    today = now.date()

    m = re.search(L + r"(20\d\d)-(\d\d)-(\d\d)" + R, t)
    if m:
        return make(int(m[1]), int(m[2]), int(m[3])), m.end()
    m = re.search(L + r"(\d{1,2})[./](\d{2})(?:[./](20\d\d|\d\d))?" + R, t)
    if m and (whole or (1 <= int(m[2]) <= 12 and 1 <= int(m[1]) <= 31)):
        return rolled(today, int(m[2]), int(m[1]), m[3]), m.end()
    m = re.search(L + r"(\d{1,2})(?:-?го)? " + MONTH + r"(?: (20\d\d)(?: года?)?)?" + R, t)
    if m:
        return rolled(today, month_of(m[2]), int(m[1]), m[3]), m.end()

    m = re.search(L + r"(кон(?:ец|ца|цу|це)|начал[оауе]|середин[аыуе]) (?:этого |текущего )?(?:(дня|недели|месяца|года|" + SEASON[1:-1] +
                  "|" + MONTH[1:-1] + r")(?: (20\d\d)(?: года)?)?|(20\d\d)(?: года?)?)" + R, t)
    if m:
        part, what, year = m[1][0], m[2] or "года", m[3] or m[4]
        if what == "дня":
            return datetime(today.year, today.month, today.day, 23, 0 if now.hour < 22 else 59), m.end()
        if what == "недели":
            return today + timedelta(days=6 - today.weekday()), m.end()
        if what == "месяца":
            a, b = today.replace(day=1), month_end(today.year, today.month)
            if part != "к" and today > (a if part == "н" else a.replace(day=15)):
                a, b = add_months(a, 1), month_end(*divmod_month(today))
        elif what == "года":
            y = int(year) if year else today.year
            a, b = date(y, 1, 1), date(y, 12, 31)
        elif what[:3] in SEASONS:
            a, b = season_span(today, SEASONS[what[:3]], year, False)
        else:
            mm = month_of(what)
            y = int(year) if year else today.year + (month_end(today.year, mm) < today)
            a, b = date(y, mm, 1), month_end(y, mm)
        got = {"к": b, "н": a, "с": a.replace(day=15) if (b - a).days < 31 else a + timedelta(days=(b - a).days // 2)}[part]
        if got < today and not year:
            got = add_months(got, 12)
        return got, m.end()

    m = re.search(L + r"(?:через|за|в течение|спустя) (?:ближайш[а-я]{2,3} )?(полчаса|полгода|" + COUNT + UNIT + ")" + R, t)
    if m:
        if m[1] in ("полчаса", "полгода"):
            return (now + timedelta(minutes=30) if m[1] == "полчаса" else add_months(today, 6)), m.end()
        n = WORDS.get(m[2]) or float((m[2] or "1").replace(",", "."))
        u = m[3]
        if u.startswith("мин"):
            return now + timedelta(minutes=n), m.end()
        if u.startswith("час"):
            return now + timedelta(hours=n), m.end()
        if u[0] in "дс":
            return today + timedelta(days=int(n + .5)), m.end()
        if u.startswith("нед"):
            return today + timedelta(days=int(n * 7)), m.end()
        if n > 100:
            raise DateError("Это слишком далеко. Самый длинный спор: три года")
        k = 1 if u.startswith("мес") else 3 if u.startswith("кв") else 12
        got = add_months(today, int(n * k))
        return (got + timedelta(days=15) if n * k % 1 else got), m.end()

    m = re.search(L + r"(до|к|на|под) нов(?:ого|ому|ый|ым) год(?:а|у|ом)?" + R, t) or (whole and re.search(r"^нов(ый) год$", t))
    if m:
        return date(today.year + 1, 1, 1), m.end()
    m = re.search(L + r"(?:в|за) (следующ[а-я]{2}|эт(?:ом|от)) год(?:у)?" + R, t)
    if m:
        return date(today.year + (m[1][0] == "с"), 12, 31), m.end()
    m = re.search(L + r"(?:(в|за|до|к|на) )?(20[2-9]\d)(?:-?(?:м|й|го|му))?( год(?:а|у)?)?" + R, t)
    if m and (m[1] or m[3] or whole):
        return (date(int(m[2]), 1, 1) if m[1] in ("до", "к") else date(int(m[2]), 12, 31)), m.end()

    m = re.search(L + r"(?:(до|к|в|на|за) )?" + NEXT + SEASON + r"(?: (20\d\d)(?: года?)?)?" + R, t)
    if m and (m[1] or m[2] or whole or m[3] in ("летом", "осенью", "зимой", "весной")):
        a, b = season_span(today, SEASONS[m[3][:3]], m[4], bool(m[2] and m[2][0] == "с"))
        start = m[1] in ("до", "к") or (not m[1] and m[3] in ("лето", "осень", "зима", "весна"))
        if start and a <= today and not m[4]:
            a = a.replace(year=a.year + 1)
        return (a if start else b), m.end()

    m = re.search(L + r"(?:(до|к|в|на|за) )" + NEXT + MONTH + r"(?: (20\d\d)(?: года?)?)?" + R, t) or \
        (whole and re.search("^()()" + MONTH + r"(?: (20\d\d))?$", t))
    if m:
        mm, start = month_of(m[3]), m[1] in ("до", "к")
        y = int(m[4]) if m[4] else today.year + ((date(today.year, mm, 1) <= today) if start else (month_end(today.year, mm) < today))
        return (date(y, mm, 1) if start else month_end(y, mm)), m.end()

    m = re.search(L + r"(?:(до|к|ко|в|во|на) )?" + NEXT + WEEKDAY + R, t)
    if m and (m[1] or m[2] or whole):
        shift = (WEEKDAYS.index(m[3][:3]) - today.weekday()) % 7 or 7
        if m[2] and m[2][0] == "с" and today.weekday() + shift < 7:
            shift += 7
        return today + timedelta(days=shift), m.end()
    m = re.search(L + r"(?:(до|к|на|в) )?(?:эти[а-я]? )?выходны[а-я]{1,2}" + R, t)
    if m and (m[1] or whole):
        sat = today + timedelta(days=(5 - today.weekday()) % 7)
        return (sat if m[1] in ("до", "к") else sat + timedelta(days=1)), m.end()
    m = re.search(L + r"(?:на|до|к) следующ(?:ей|ую) недел[еюи]" + R, t)
    if m:
        return today + timedelta(days=13 - today.weekday() if m[0].startswith("на") else 7 - today.weekday()), m.end()
    m = re.search(L + r"(послезавтра|завтра|сегодня)(?:шн[а-я]{2,3})?" + R, t)
    if m:
        return today + timedelta(days={"п": 2, "з": 1, "с": 0}[m[1][0]]), m.end()
    m = re.search(L + r"(\d{1,2})(?:-?го| числ[ауо])" + R, t)
    if m and 1 <= int(m[1]) <= 31:
        day, first = int(m[1]), today.replace(day=1)
        for i in range(4):
            base = add_months(first, i)
            if day <= calendar.monthrange(base.year, base.month)[1] and base.replace(day=day) >= today:
                return base.replace(day=day), m.end()
    return None


def divmod_month(day: date) -> tuple[int, int]:
    n = add_months(day.replace(day=1), 1)
    return n.year, n.month


MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"]
DAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]


def human(at: datetime, short: bool = False) -> str:
    day = f"{at.day} {MONTHS_GEN[at.month - 1]} {at.year}"
    return day if short else f"{day}, {DAYS[at.weekday()]}, {at:%H:%M}"
