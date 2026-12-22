// Срок обычными словами. Перенос dates.py один в один, проверяется тем же tests/dates.json.
// Всё «местное без пояса»: время хранится в миллисекундах как будто это UTC.
(function (root) {
  const NOON = 12, MAX_DAYS = 1100, DAY = 864e5;
  const L = "(?<![а-яa-z0-9])", R = "(?![а-яa-z0-9])";
  const MONTH = "(январ[яьюе]|феврал[яьюе]|март[ауе]?|апрел[яьюе]|ма[йяюе]|июн[яьюе]|июл[яьюе]|август[ауе]?|сентябр[яьюе]|октябр[яьюе]|ноябр[яьюе]|декабр[яьюе])";
  const KEYS = ["янв", "фев", "мар", "апр", "ма", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];
  const SEASON = "(лет[оауе]м?|осен[ьию]ю?|зим[аыуе]|зимой|весн[аыуе]|весной)";
  const SEASONS = { "лет": 6, "осе": 9, "зим": 12, "вес": 3 };
  const WEEKDAY = "(понедельник[ау]?|вторник[ау]?|сред[аыуе]|четверг[ау]?|пятниц[аыуе]|суббот[аыуе]|воскресень[ею]|воскресенья)";
  const WEEKDAYS = ["пон", "вто", "сре", "чет", "пят", "суб", "вос"];
  const NEXT = "((?:следующ|ближайш|эт)[а-я]{1,3}\\s+)?";
  const WORDS = { "пару": 2, "полтора": 1.5, "полторы": 1.5, "один": 1, "одну": 1, "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10 };
  const UNIT = "(минут[уы]?|час(?:а|ов)?|день|дня|дней|сутки|суток|недел[юиья]|недель|месяц(?:а|ев)?|квартал|год(?:а)?|лет)";
  const COUNT = "(?:(\\d{1,3}(?:[.,]5)?|" + Object.keys(WORDS).join("|") + ")\\s+)?";
  const MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];
  const DAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"];

  class DateError extends Error {}
  const find_ = (t, src) => t.match(new RegExp(src));
  const norm = s => s.toLowerCase().replace(/ё/g, "е").replace(/\s+/g, " ").trim();
  const ymd = (y, m, d, h = 0, mi = 0) => Date.UTC(y, m - 1, d, h, mi);
  const parts = ms => { const x = new Date(ms); return { y: x.getUTCFullYear(), m: x.getUTCMonth() + 1, d: x.getUTCDate(), h: x.getUTCHours(), mi: x.getUTCMinutes(), wd: (x.getUTCDay() + 6) % 7 }; };
  const dayOf = ms => Math.floor(ms / DAY) * DAY;
  const len = (y, m) => new Date(Date.UTC(y, m, 0)).getUTCDate();
  const monthEnd = (y, m) => ymd(y, m, len(y, m));
  const monthOf = w => KEYS.findIndex(k => w.startsWith(k) && (k !== "ма" || w.length === 3)) + 1;
  function addMonths(day, n) {
    const p = parts(day), total = p.y * 12 + p.m - 1 + n, y = Math.floor(total / 12), m = total - y * 12 + 1;
    return ymd(y, m, Math.min(p.d, len(y, m)));
  }
  function make(y, m, d) {
    if (m < 1 || m > 12 || d < 1 || d > len(y, m)) throw new DateError("Такого числа в календаре нет. Проверьте день и месяц");
    return ymd(y, m, d);
  }
  function rolled(today, month, day, year) {
    if (year) return make(+year + (year.length === 2 ? 2000 : 0), month, day);
    const t = parts(today).y;
    for (let y = t; y < t + 5; y++) {
      if (month === 2 && day === 29 && len(y, 2) !== 29) continue;
      const got = make(y, month, day);
      if (got >= today) return got;
    }
    throw new DateError("Не нашёл такую дату");
  }
  function seasonSpan(today, month, year, nxt) {
    const span = y => [ymd(y, month, 1), month === 12 ? monthEnd(y + 1, 2) : monthEnd(y, month + 2)];
    if (year) return span(+year);
    let y = parts(today).y - 1;
    while (span(y)[1] < today) y++;
    if (nxt && parts(span(y)[0]).y === parts(today).y) y++;
    return span(y);
  }
  function clock(tail) {
    let m = tail.match(new RegExp("^[\\s,]*(?:в |к )?(\\d{1,2}):(\\d{2})" + R));
    if (m) return +m[1] < 24 && +m[2] < 60 ? [+m[1], +m[2]] : null;
    m = tail.match(new RegExp("^[\\s,]*(?:в |к )(\\d{1,2})(?: (утра|дня|вечера|ночи|час(?:а|ов)?))" + R));
    if (m && +m[1] < 24) return [(m[2] === "дня" || m[2] === "вечера") && +m[1] < 12 ? +m[1] + 12 : +m[1], 0];
    m = tail.match(new RegExp("^[\\s,]*(?:к )?(утром|утру|днем|вечером|вечеру)" + R));
    return m ? [{ "у": 10, "д": 14, "в": 19 }[m[1][0]], 0] : null;
  }
  function check(got, now) {
    if (got < now + 5 * 6e4) throw new DateError("Это время уже прошло или наступит через пару минут. Назовите срок подальше");
    if (got > now + MAX_DAYS * DAY) throw new DateError("Это слишком далеко. Самый длинный спор: три года");
    return got;
  }
  function parse(text, now, whole = false) {
    let t = norm(text);
    const today = dayOf(now);
    if (whole && new RegExp("^(?:" + COUNT + UNIT + "|полгода|полчаса)$").test(t)) t = "через " + t;
    if (whole) {
      const only = clock(t);
      if (only && /^(?:в |к )?(\d{1,2}:\d{2}|\d{1,2} (утра|дня|вечера|ночи|час(а|ов)?)|вечером|вечеру|утром|днем)$/.test(t)) {
        const got = today + only[0] * 36e5 + only[1] * 6e4;
        return check(got > now ? got : got + DAY, now);
      }
    }
    const found = find(t, now, whole);
    if (!found) return null;
    const [value, end, exact] = found;
    if (exact) return check(value, now);
    const at = clock(t.slice(end));
    const [h, mi] = at || [NOON, 0];
    let got = value + h * 36e5 + mi * 6e4;
    if (!at && value === today) got = [got, value + 21 * 36e5, value + 23 * 36e5 + 59 * 6e4].find(g => g > now + 30 * 6e4) ?? got;
    return check(got, now);
  }
  // [значение, где кончилось совпадение, это уже точное время]
  function find(t, now, whole) {
    const today = dayOf(now), T = parts(today), N = parts(now);
    const end = m => m.index + m[0].length;
    let m;
    if ((m = find_(t, L + "(20\\d\\d)-(\\d\\d)-(\\d\\d)" + R))) return [make(+m[1], +m[2], +m[3]), end(m)];
    m = find_(t, L + "(\\d{1,2})[./](\\d{2})(?:[./](20\\d\\d|\\d\\d))?" + R);
    if (m && (whole || (+m[2] >= 1 && +m[2] <= 12 && +m[1] >= 1 && +m[1] <= 31))) return [rolled(today, +m[2], +m[1], m[3]), end(m)];
    if ((m = find_(t, L + "(\\d{1,2})(?:-?го)? " + MONTH + "(?: (20\\d\\d)(?: года?)?)?" + R))) return [rolled(today, monthOf(m[2]), +m[1], m[3]), end(m)];

    m = find_(t, L + "(кон(?:ец|ца|цу|це)|начал[оауе]|середин[аыуе]) (?:этого |текущего )?(?:(дня|недели|месяца|года|" + SEASON.slice(1, -1) + "|" + MONTH.slice(1, -1) + ")(?: (20\\d\\d)(?: года)?)?|(20\\d\\d)(?: года?)?)" + R);
    if (m) {
      const part = m[1][0], what = m[2] || "года", year = m[3] || m[4];
      let a, b;
      if (what === "дня") return [today + 23 * 36e5 + (N.h < 22 ? 0 : 59 * 6e4), end(m), true];
      if (what === "недели") return [today + (6 - T.wd) * DAY, end(m)];
      if (what === "месяца") {
        a = ymd(T.y, T.m, 1); b = monthEnd(T.y, T.m);
        if (part !== "к" && today > (part === "н" ? a : ymd(T.y, T.m, 15))) {
          a = addMonths(a, 1); b = monthEnd(parts(a).y, parts(a).m);
        }
      } else if (what === "года") {
        const y = year ? +year : T.y; a = ymd(y, 1, 1); b = ymd(y, 12, 31);
      } else if (SEASONS[what.slice(0, 3)]) [a, b] = seasonSpan(today, SEASONS[what.slice(0, 3)], year, false);
      else {
        const mm = monthOf(what), y = year ? +year : T.y + (monthEnd(T.y, mm) < today ? 1 : 0);
        a = ymd(y, mm, 1); b = monthEnd(y, mm);
      }
      let got = part === "к" ? b : part === "н" ? a : (b - a) / DAY < 31 ? ymd(parts(a).y, parts(a).m, 15) : a + Math.floor((b - a) / DAY / 2) * DAY;
      if (got < today && !year) got = addMonths(got, 12);
      return [got, end(m)];
    }

    m = find_(t, L + "(?:через|за|в течение|спустя) (?:ближайш[а-я]{2,3} )?(полчаса|полгода|" + COUNT + UNIT + ")" + R);
    if (m) {
      if (m[1] === "полчаса") return [now + 30 * 6e4, end(m), true];
      if (m[1] === "полгода") return [addMonths(today, 6), end(m)];
      const n = WORDS[m[2]] || parseFloat((m[2] || "1").replace(",", ".")), u = m[3];
      if (u.startsWith("мин")) return [now + n * 6e4, end(m), true];
      if (u.startsWith("час")) return [now + n * 36e5, end(m), true];
      if ("дс".includes(u[0])) return [today + Math.floor(n + .5) * DAY, end(m)];
      if (u.startsWith("нед")) return [today + Math.trunc(n * 7) * DAY, end(m)];
      if (n > 100) throw new DateError("Это слишком далеко. Самый длинный спор: три года");
      const k = u.startsWith("мес") ? 1 : u.startsWith("кв") ? 3 : 12;
      const got = addMonths(today, Math.trunc(n * k));
      return [(n * k) % 1 ? got + 15 * DAY : got, end(m)];
    }

    m = find_(t, L + "(до|к|на|под) нов(?:ого|ому|ый|ым) год(?:а|у|ом)?" + R) || (whole && find_(t, "^нов(ый) год$"));
    if (m) return [ymd(T.y + 1, 1, 1), end(m)];
    if ((m = find_(t, L + "(?:в|за) (следующ[а-я]{2}|эт(?:ом|от)) год(?:у)?" + R))) return [ymd(T.y + (m[1][0] === "с" ? 1 : 0), 12, 31), end(m)];
    m = find_(t, L + "(?:(в|за|до|к|на) )?(20[2-9]\\d)(?:-?(?:м|й|го|му))?( год(?:а|у)?)?" + R);
    if (m && (m[1] || m[3] || whole)) return [m[1] === "до" || m[1] === "к" ? ymd(+m[2], 1, 1) : ymd(+m[2], 12, 31), end(m)];

    m = find_(t, L + "(?:(до|к|в|на|за) )?" + NEXT + SEASON + "(?: (20\\d\\d)(?: года?)?)?" + R);
    if (m && (m[1] || m[2] || whole || ["летом", "осенью", "зимой", "весной"].includes(m[3]))) {
      let [a, b] = seasonSpan(today, SEASONS[m[3].slice(0, 3)], m[4], !!(m[2] && m[2][0] === "с"));
      const start = m[1] === "до" || m[1] === "к" || (!m[1] && ["лето", "осень", "зима", "весна"].includes(m[3]));
      if (start && a <= today && !m[4]) a = addMonths(a, 12);
      return [start ? a : b, end(m)];
    }

    m = find_(t, L + "(?:(до|к|в|на|за) )" + NEXT + MONTH + "(?: (20\\d\\d)(?: года?)?)?" + R) || (whole && find_(t, "^()()" + MONTH + "(?: (20\\d\\d))?$"));
    if (m) {
      const mm = monthOf(m[3]), start = m[1] === "до" || m[1] === "к";
      const y = m[4] ? +m[4] : T.y + ((start ? ymd(T.y, mm, 1) <= today : monthEnd(T.y, mm) < today) ? 1 : 0);
      return [start ? ymd(y, mm, 1) : monthEnd(y, mm), end(m)];
    }

    m = find_(t, L + "(?:(до|к|ко|в|во|на) )?" + NEXT + WEEKDAY + R);
    if (m && (m[1] || m[2] || whole)) {
      let shift = (WEEKDAYS.indexOf(m[3].slice(0, 3)) - T.wd + 7) % 7 || 7;
      if (m[2] && m[2][0] === "с" && T.wd + shift < 7) shift += 7;
      return [today + shift * DAY, end(m)];
    }
    m = find_(t, L + "(?:(до|к|на|в) )?(?:эти[а-я]? )?выходны[а-я]{1,2}" + R);
    if (m && (m[1] || whole)) {
      const sat = today + ((5 - T.wd + 7) % 7) * DAY;
      return [m[1] === "до" || m[1] === "к" ? sat : sat + DAY, end(m)];
    }
    if ((m = find_(t, L + "(?:на|до|к) следующ(?:ей|ую) недел[еюи]" + R))) return [today + (m[0].startsWith("на") ? 13 - T.wd : 7 - T.wd) * DAY, end(m)];
    if ((m = find_(t, L + "(послезавтра|завтра|сегодня)(?:шн[а-я]{2,3})?" + R))) return [today + { "п": 2, "з": 1, "с": 0 }[m[1][0]] * DAY, end(m)];
    m = find_(t, L + "(\\d{1,2})(?:-?го| числ[ауо])" + R);
    if (m && +m[1] >= 1 && +m[1] <= 31) {
      const day = +m[1], first = ymd(T.y, T.m, 1);
      for (let i = 0; i < 4; i++) {
        const b = parts(addMonths(first, i));
        if (day <= len(b.y, b.m) && ymd(b.y, b.m, day) >= today) return [ymd(b.y, b.m, day), end(m)];
      }
    }
    return null;
  }
  const pad = n => String(n).padStart(2, "0");
  function human(at, short = false) {
    const p = parts(at), day = `${p.d} ${MONTHS_GEN[p.m - 1]} ${p.y}`;
    return short ? day : `${day}, ${DAYS[p.wd]}, ${pad(p.h)}:${pad(p.mi)}`;
  }
  const api = { parse, human, parts, norm, DateError };
  if (typeof module !== "undefined") module.exports = api; else root.Dates = api;
})(this);
