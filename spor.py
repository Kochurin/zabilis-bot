"""Правила спора и база. Без Telegram: бот спрашивает, что случилось, и сам это показывает.

Состояния: draft (заполняют) -> open (ждём второго) -> active -> asking (спросили стороны) -> voting (решает чат)
-> done (есть победитель или ничья) либо closed (без итога).
Всё, что бот пишет сам, лежит в events. Событие помечается сделанным ДО отправки, поэтому второй раз не уйдёт."""
from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HOUR, DAY = 3600, 86400
TOPIC_MAX, STAKE_MAX, NAME_MAX = 200, 100, 40
OPEN_DAYS = 7          # сколько ждём второго
ASK_AGAIN = 2 * DAY    # молчат после вопроса: один повтор, потом решение без молчуна
VOTE_TIME = DAY
HALF_FROM = 60 * DAY   # «экватор» только у длинных споров
RARE_GAP = 14 * DAY    # редкие напоминания в одном чате не чаще
STALE = {"half": 3 * DAY, "year": 14 * DAY, "penalty": 7 * DAY}  # после долгого простоя такое уже не шлём
MAX_ACTIVE, MAX_NEW_DAY = 15, 20
GONE_DAYS = 30         # бота убрали из группы: через столько дней стираем её данные
KEEP_DAYS = 400        # после годовщины текст спора больше не нужен

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY, tz TEXT DEFAULT 'Europe/Moscow', rare INTEGER DEFAULT 1,
  alive INTEGER DEFAULT 1, gone REAL, last_rare REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS bets(id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT UNIQUE, chat INTEGER, status TEXT DEFAULT 'draft',
  author INTEGER, rival INTEGER, target INTEGER, author_yes INTEGER DEFAULT 1, quote TEXT DEFAULT '', topic TEXT DEFAULT '',
  stake TEXT DEFAULT '', remind INTEGER DEFAULT 3, due REAL, created REAL, started REAL, done REAL, winner TEXT, how TEXT,
  offer_due REAL, offer_by INTEGER, vote_end REAL, message INTEGER, thread INTEGER);
CREATE TABLE IF NOT EXISTS takes(bet INTEGER, user INTEGER, side TEXT, PRIMARY KEY(bet, user));
CREATE TABLE IF NOT EXISTS answers(bet INTEGER, user INTEGER, value TEXT, PRIMARY KEY(bet, user));
CREATE TABLE IF NOT EXISTS votes(bet INTEGER, user INTEGER, value TEXT, PRIMARY KEY(bet, user));
CREATE TABLE IF NOT EXISTS prompts(chat INTEGER, user INTEGER, msg INTEGER, bet INTEGER, field TEXT, at REAL, PRIMARY KEY(chat, user));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, bet INTEGER, dest INTEGER, kind TEXT, at REAL,
  sent INTEGER DEFAULT 0, UNIQUE(bet, dest, kind));
CREATE INDEX IF NOT EXISTS events_at ON events(sent, at);
CREATE INDEX IF NOT EXISTS bets_chat ON bets(chat, status);
"""


class Refuse(Exception):
    """Отказ, который можно показать человеку."""


class Spor:
    def __init__(self, path: Path | str = ":memory:"):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA secure_delete=ON")
        self.db.executescript(SCHEMA)

    def run(self, sql: str, *args) -> sqlite3.Cursor:
        return self.db.execute(sql, args)

    def one(self, sql: str, *args) -> sqlite3.Row | None:
        return self.run(sql, *args).fetchone()

    def all(self, sql: str, *args) -> list[sqlite3.Row]:
        return self.run(sql, *args).fetchall()

    def set(self, bet: int, **kw) -> None:
        self.run(f"UPDATE bets SET {','.join(f'{k}=?' for k in kw)} WHERE id=?", *kw.values(), bet)

    # чаты и люди
    def chat(self, cid: int) -> sqlite3.Row:
        self.run("INSERT OR IGNORE INTO chats(id) VALUES(?)", cid)
        return self.one("SELECT * FROM chats WHERE id=?", cid)

    def set_chat(self, cid: int, **kw) -> None:
        self.chat(cid)
        self.run(f"UPDATE chats SET {','.join(f'{k}=?' for k in kw)} WHERE id=?", *kw.values(), cid)

    def presence(self, cid: int, here: bool, now: float) -> None:
        if here:
            self.set_chat(cid, alive=1, gone=None)
        elif self.chat(cid)["alive"]:
            self.set_chat(cid, alive=0, gone=now)

    def migrate(self, old: int, new: int) -> None:
        """Группа стала супергруппой: у неё новый номер."""
        if old == new:
            return
        if self.one("SELECT 1 FROM chats WHERE id=?", old):
            self.run("DELETE FROM chats WHERE id=?", new)
            self.run("UPDATE chats SET id=? WHERE id=?", new, old)
        for table, col in (("bets", "chat"), ("events", "dest"), ("prompts", "chat")):
            self.run(f"UPDATE OR REPLACE {table} SET {col}=? WHERE {col}=?", new, old)
        self.run("UPDATE bets SET message=NULL WHERE chat=?", new)

    def meet(self, user: int, name: str) -> None:
        name = " ".join(name.split())[:NAME_MAX] or "Участник"
        self.run("INSERT INTO people VALUES(?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name", user, name)

    def name(self, user: int | None) -> str:
        row = user and self.one("SELECT name FROM people WHERE id=?", user)
        return row["name"] if row else "Участник"

    def tz(self, bet) -> ZoneInfo:
        return ZoneInfo(self.chat(bet["chat"] or bet["author"])["tz"])

    def local(self, bet, at: float | None = None) -> datetime:
        return datetime.fromtimestamp(bet["due"] if at is None else at, self.tz(bet))

    def stamp(self, cid: int, naive: datetime) -> float:
        return naive.replace(tzinfo=ZoneInfo(self.chat(cid)["tz"])).timestamp()

    def now_in(self, cid: int, now: float) -> datetime:
        return datetime.fromtimestamp(now, ZoneInfo(self.chat(cid)["tz"])).replace(tzinfo=None)

    # чтение споров
    def bet(self, bid: int) -> sqlite3.Row:
        row = self.one("SELECT * FROM bets WHERE id=?", bid)
        if not row:
            raise Refuse("Этого спора уже нет")
        return row

    def by_token(self, token: str) -> sqlite3.Row:
        row = self.one("SELECT * FROM bets WHERE token=? AND chat IS NULL AND status<>'draft'", token)
        if not row:
            raise Refuse("Этот спор уже закрыт или перенесён в группу")
        return row

    @staticmethod
    def role(bet, user: int) -> str | None:
        return "a" if user == bet["author"] else "r" if user == bet["rival"] else None

    @staticmethod
    def dests(bet) -> list[int]:
        return [bet["chat"]] if bet["chat"] else [u for u in (bet["author"], bet["rival"]) if u]

    def party(self, bet, user: int) -> str:
        role = self.role(bet, user)
        if not role:
            raise Refuse("Это решают только те, кто забился")
        return role

    # черновик
    def draft(self, chat: int | None, author: int, now: float, topic: str = "", target: int | None = None,
              quote: str = "", author_yes: bool = True, thread: int | None = None) -> sqlite3.Row:
        busy = self.one("SELECT COUNT(*) n FROM bets WHERE author=? AND status IN ('open','active','asking','voting')", author)["n"]
        if busy >= MAX_ACTIVE:
            raise Refuse(f"У вас уже {busy} открытых споров. Дождитесь итога или закройте лишние: /spory")
        if self.one("SELECT COUNT(*) n FROM bets WHERE author=? AND created>?", author, now - DAY)["n"] >= MAX_NEW_DAY:
            raise Refuse("На сегодня хватит новых споров, продолжим завтра")
        cur = self.run("INSERT INTO bets(token,chat,author,target,quote,topic,author_yes,created,thread) VALUES(?,?,?,?,?,?,?,?,?)",
                       secrets.token_urlsafe(9), chat, author, target, quote[:NAME_MAX], topic[:TOPIC_MAX], int(author_yes), now, thread)
        return self.bet(cur.lastrowid)

    def own_draft(self, bid: int, user: int) -> sqlite3.Row:
        bet = self.bet(bid)
        if bet["author"] != user:
            raise Refuse("Этот спор заполняет другой человек. Свой: /spor")
        if bet["status"] != "draft":
            raise Refuse("Условия уже зафиксированы")
        return bet

    def ready(self, bet, now: float) -> bool:
        return bool(bet["topic"] and bet["due"] and bet["due"] > now + 300)

    def publish(self, bid: int, user: int, now: float) -> sqlite3.Row:
        bet = self.own_draft(bid, user)
        if not self.ready(bet, now):
            raise Refuse("Нужны тема и срок в будущем")
        self.set(bid, status="open", created=now)
        self.run("DELETE FROM prompts WHERE bet=?", bid)
        self.plan(bid, bet["chat"] or user, "open_end", min(now + OPEN_DAYS * DAY, bet["due"]))
        return self.bet(bid)

    def attach(self, token: str, chat: int, user: int, thread: int | None = None) -> sqlite3.Row:
        """Спор из лички переносят в группу, пока его никто не принял."""
        bet = self.by_token(token)
        if bet["author"] != user:
            raise Refuse("Перенести спор в группу может только автор")
        if bet["status"] != "open":
            raise Refuse("Спор уже начался, в группу его не перенести")
        self.set(bet["id"], chat=chat, message=None, thread=thread)
        self.chat(chat)
        self.run("UPDATE events SET dest=? WHERE bet=?", chat, bet["id"])
        return self.bet(bet["id"])

    # ход спора
    def accept(self, bid: int, user: int, now: float) -> sqlite3.Row:
        bet = self.bet(bid)
        if user == bet["author"]:
            raise Refuse("С собой спорить нельзя. Ждём соперника")
        if bet["status"] != "open":
            raise Refuse("Соперник уже нашёлся" if bet["status"] == "active" else "Этот спор уже закрыт")
        if bet["target"] and bet["target"] != user:
            raise Refuse(f"Это вызов для {self.name(bet['target'])}. Когда спор начнётся, вы сможете занять сторону")
        if bet["due"] <= now:
            raise Refuse("Срок спора уже вышел")
        cur = self.run("UPDATE bets SET status='active', rival=?, started=? WHERE id=? AND status='open'", user, now, bid)
        if not cur.rowcount:
            raise Refuse("Соперник уже нашёлся")
        self.run("DELETE FROM events WHERE bet=?", bid)
        bet = self.bet(bid)
        for dest in self.dests(bet):
            self.plan(bid, dest, "receipt", now)
            self.plan(bid, dest, "ask", bet["due"])
            if bet["due"] - now >= HALF_FROM:
                self.plan(bid, dest, "half", now + (bet["due"] - now) / 2)
            self.plan(bid, dest, "year", now + 365 * DAY)
        return bet

    def take(self, bid: int, user: int, side: str, now: float) -> None:
        bet = self.bet(bid)
        if self.role(bet, user):
            raise Refuse("Вы и так в этом споре")
        if bet["status"] != "active":
            raise Refuse("Стороны больше не выбирают")
        if now > bet["started"] + (bet["due"] - bet["started"]) / 2:
            raise Refuse("Прошла половина срока, стороны уже закрыты. Так честнее")
        self.run("INSERT INTO takes VALUES(?,?,?) ON CONFLICT(bet,user) DO UPDATE SET side=excluded.side", bid, user, side)

    def counts(self, bid: int, table: str = "takes") -> dict[str, int]:
        col = "side" if table == "takes" else "value"
        got = {r["k"]: r["n"] for r in self.all(f"SELECT {col} k, COUNT(*) n FROM {table} WHERE bet=? GROUP BY 1", bid)}
        return {"a": got.get("a", 0), "r": got.get("r", 0)}

    def answer(self, bid: int, user: int, value: str, now: float) -> str:
        """Ответ стороны: a, r или draw. Возвращает wait, done или vote."""
        bet = self.bet(bid)
        self.party(bet, user)
        if bet["status"] not in ("asking", "voting"):
            raise Refuse("Спор уже закрыт" if bet["status"] in ("done", "closed") else "Срок ещё не вышел")
        self.run("INSERT INTO answers VALUES(?,?,?) ON CONFLICT(bet,user) DO UPDATE SET value=excluded.value", bid, user, value)
        got = [r["value"] for r in self.all("SELECT value FROM answers WHERE bet=?", bid)]
        if len(got) < 2:
            return "wait"
        if got[0] == got[1]:
            self.finish(bid, got[0], "agree", now)
            return "done"
        if bet["chat"] and bet["status"] == "asking":
            self.open_vote(bet, now)
            return "vote"
        return "clash"

    def open_vote(self, bet, now: float) -> None:
        self.set(bet["id"], status="voting", vote_end=now + VOTE_TIME)
        self.run("DELETE FROM events WHERE bet=? AND kind IN ('ask','ask2','ask3')", bet["id"])
        self.plan(bet["id"], bet["chat"], "vote", now)
        self.plan(bet["id"], bet["chat"], "vote_end", now + VOTE_TIME)

    def vote(self, bid: int, user: int, value: str) -> None:
        bet = self.bet(bid)
        if bet["status"] != "voting":
            raise Refuse("Голосование закончилось")
        if self.role(bet, user):
            raise Refuse("Стороны своё слово уже сказали, теперь решает чат")
        self.run("INSERT INTO votes VALUES(?,?,?) ON CONFLICT(bet,user) DO UPDATE SET value=excluded.value", bid, user, value)

    def finish(self, bid: int, winner: str, how: str, now: float) -> None:
        """winner: a, r, draw или '' (без итога)."""
        bet = self.bet(bid)
        if bet["status"] in ("done", "closed"):
            return
        self.set(bid, status="done" if winner else "closed", winner=winner or None, how=how, done=now, offer_due=None, offer_by=None)
        self.run("DELETE FROM events WHERE bet=? AND kind<>'year'", bid)
        self.run("DELETE FROM prompts WHERE bet=?", bid)
        if not winner:
            self.run("DELETE FROM events WHERE bet=?", bid)
        for dest in self.dests(bet):
            self.plan(bid, dest, "result", now)
        loser = {"a": bet["rival"], "r": bet["author"]}.get(winner)
        if loser and bet["stake"] and bet["remind"]:
            self.plan(bid, bet["chat"] or loser, "penalty", now + bet["remind"] * DAY)

    def offer(self, bid: int, user: int, due: float, now: float) -> sqlite3.Row:
        bet = self.bet(bid)
        self.party(bet, user)
        if bet["status"] not in ("active", "asking", "voting"):
            raise Refuse("Этот спор уже не перенести")
        if due < now + 300:
            raise Refuse("Новый срок должен быть впереди")
        self.set(bid, offer_due=due, offer_by=user)
        return self.bet(bid)

    def settle_offer(self, bid: int, user: int, yes: bool, due: int, now: float) -> sqlite3.Row:
        bet = self.bet(bid)
        self.party(bet, user)
        if not bet["offer_due"] or int(bet["offer_due"]) != due or bet["status"] not in ("active", "asking", "voting"):
            raise Refuse("Это предложение уже неактуально")
        if user == bet["offer_by"]:
            raise Refuse("Нужно согласие второй стороны")
        self.set(bid, offer_due=None, offer_by=None)
        if not yes:
            return self.bet(bid)
        if bet["offer_due"] < now + 300:
            raise Refuse("Предложенный срок уже прошёл")
        self.set(bid, status="active", due=bet["offer_due"], vote_end=None)
        for table in ("answers", "votes"):
            self.run(f"DELETE FROM {table} WHERE bet=?", bid)
        self.run("DELETE FROM events WHERE bet=? AND kind NOT IN ('year','half')", bid)
        for dest in self.dests(bet):
            self.plan(bid, dest, "ask", bet["offer_due"])
        return self.bet(bid)

    def leave(self, bid: int, user: int, now: float) -> str:
        """Выход: зритель снимает голос, автор убирает вызов, сторона закрывает спор без победителя."""
        bet = self.bet(bid)
        if not self.role(bet, user):
            if not self.run("DELETE FROM takes WHERE bet=? AND user=?", bid, user).rowcount:
                raise Refuse("Вы не участвуете в этом споре")
            return "take"
        if bet["status"] in ("draft", "open"):
            self.erase(bid)
            return "open"
        if bet["status"] in ("done", "closed"):
            raise Refuse("Спор уже закончен")
        self.finish(bid, "", "left", now)
        return "closed"

    def decline(self, bid: int, user: int) -> None:
        bet = self.bet(bid)
        if bet["status"] != "open" or bet["target"] != user:
            raise Refuse("Отказаться может только тот, кого позвали")
        self.erase(bid)

    def erase(self, bid: int) -> None:
        for table in ("takes", "answers", "votes", "prompts", "events"):
            self.run(f"DELETE FROM {table} WHERE bet=?", bid)
        self.run("DELETE FROM bets WHERE id=?", bid)

    # события
    def plan(self, bid: int, dest: int, kind: str, at: float) -> None:
        self.run("INSERT INTO events(bet,dest,kind,at) VALUES(?,?,?,?) ON CONFLICT(bet,dest,kind) DO UPDATE SET at=excluded.at, sent=0",
                 bid, dest, kind, at)

    def due_events(self, now: float) -> list[sqlite3.Row]:
        """По одному событию на чат за проход: так не упираемся в лимит группы после простоя."""
        rows = self.all("SELECT e.* FROM events e LEFT JOIN chats c ON c.id=e.dest WHERE e.sent=0 AND e.at<=? "
                        "AND COALESCE(c.alive,1)=1 ORDER BY e.at, e.id", now)
        first: dict[int, sqlite3.Row] = {}
        for row in rows:
            first.setdefault(row["dest"], row)
        return list(first.values())

    def claim(self, event, now: float) -> str | None:
        """Забрать событие. Возвращает, что показать, или None, если уже незачем."""
        if not self.run("UPDATE events SET sent=1 WHERE id=? AND sent=0", event["id"]).rowcount:
            return None
        kind, bid, dest = event["kind"], event["bet"], event["dest"]
        bet = self.one("SELECT * FROM bets WHERE id=?", bid)
        if not bet or now - event["at"] > STALE.get(kind, 10 ** 12):
            return None
        if kind == "open_end":
            return "expired" if bet["status"] == "open" else None
        if kind == "ask":
            if bet["status"] not in ("active", "asking"):
                return None
            self.set(bid, status="asking")
            # повтор ставим сразу: если вопрос потеряется при обрыве связи, человек получит его позже
            self.plan(bid, dest, "ask2", now + ASK_AGAIN)
            return "ask"
        if kind == "ask2":
            if bet["status"] != "asking" or self.silent(bet, now):
                return None
            self.plan(bid, dest, "ask3", now + ASK_AGAIN)
            return "ask2"
        if kind == "ask3":
            if bet["status"] == "asking" and not self.silent(bet, now):
                if bet["chat"] and self.one("SELECT 1 FROM answers WHERE bet=?", bid):
                    self.open_vote(bet, now)
                else:
                    self.finish(bid, "", "silence", now)
            return None
        if kind == "vote":
            return "vote" if bet["status"] == "voting" else None
        if kind == "vote_end":
            if bet["status"] == "voting":
                n = self.counts(bid, "votes")
                self.finish(bid, "draw" if n["a"] == n["r"] else "a" if n["a"] > n["r"] else "r", "vote", now)
            return None
        if kind in ("half", "year"):
            chat = self.chat(dest)
            if not chat["rare"] or (kind == "half" and bet["status"] != "active") or bet["status"] in ("draft", "open", "closed") or not bet["topic"]:
                return None
            if now - chat["last_rare"] < RARE_GAP:
                return None
            self.set_chat(dest, last_rare=now)
        return kind

    def silent(self, bet, now: float) -> bool:
        """Второй молчит, а первый сам признал его правоту или ничью: этого достаточно."""
        rows = self.all("SELECT * FROM answers WHERE bet=?", bet["id"])
        if len(rows) == 1 and rows[0]["value"] != self.role(bet, rows[0]["user"]):
            self.finish(bet["id"], rows[0]["value"], "conceded", now)
            return True
        return False

    def again(self, event, at: float) -> None:
        """Точно не дошло: вернуть событие в очередь."""
        self.run("UPDATE events SET sent=0, at=? WHERE id=?", at, event["id"])
        if event["kind"] in ("half", "year"):
            self.set_chat(event["dest"], last_rare=0)

    # списки
    def open_bets(self, chat: int, private: bool) -> list[sqlite3.Row]:
        live = "status IN ('open','active','asking','voting')"
        if private:
            return self.all(f"SELECT * FROM bets WHERE {live} AND chat IS NULL AND (author=? OR rival=?) ORDER BY due LIMIT 30", chat, chat)
        return self.all(f"SELECT * FROM bets WHERE {live} AND chat=? ORDER BY due LIMIT 30", chat)

    def elsewhere(self, user: int) -> int:
        return self.one("SELECT COUNT(*) n FROM bets WHERE status IN ('open','active','asking','voting') AND chat IS NOT NULL "
                        "AND (author=? OR rival=?)", user, user)["n"]

    def top(self, chat: int, private: bool) -> list[tuple[int, int, int]]:
        """(человек, угадал, всего). Ничьи и споры без итога не считаются."""
        where = "chat IS NULL AND (author=? OR rival=?)" if private else "chat=?"
        bets = self.all(f"SELECT * FROM bets WHERE status='done' AND winner IN ('a','r') AND {where}", *([chat] * (2 if private else 1)))
        score: dict[int, list[int]] = {}
        for bet in bets:
            rows = [(bet["author"], "a"), (bet["rival"], "r")] + [(t["user"], t["side"]) for t in self.all("SELECT * FROM takes WHERE bet=?", bet["id"])]
            for user, side in rows:
                if user:
                    got = score.setdefault(user, [0, 0])
                    got[0] += side == bet["winner"]
                    got[1] += 1
        return sorted(((u, w, n) for u, (w, n) in score.items()), key=lambda r: (-r[1], r[2], r[0]))

    # вопросы, на которые ждём текст
    def ask_text(self, chat: int, user: int, msg: int, bet: int, field: str, now: float) -> None:
        self.run("INSERT OR REPLACE INTO prompts VALUES(?,?,?,?,?,?)", chat, user, msg, bet, field, now)

    def prompt(self, chat: int, user: int, reply: int | None, private: bool, now: float) -> sqlite3.Row | None:
        row = self.one("SELECT * FROM prompts WHERE chat=? AND user=?", chat, user)
        return row if row and (row["msg"] == reply or (private and now - row["at"] < HOUR)) else None

    def drop_prompt(self, chat: int, user: int) -> None:
        self.run("DELETE FROM prompts WHERE chat=? AND user=?", chat, user)

    # удаление данных
    def forget(self, user: int, now: float) -> list[int]:
        """Стереть человека. Возвращает группы и людей, которым надо сказать, что их спор закрыт."""
        notify = []
        for bet in self.all("SELECT * FROM bets WHERE author=? OR rival=? OR target=?", user, user, user):
            role = self.role(bet, user)
            if bet["status"] in ("draft", "open") and (role or bet["status"] == "draft" or bet["target"] == user):
                self.erase(bet["id"])
                continue
            if role:
                if bet["status"] in ("active", "asking", "voting"):
                    notify += [d for d in self.dests(bet) if d != user]
                    self.erase(bet["id"])
                    continue
                self.run("DELETE FROM events WHERE bet=?", bet["id"])
                self.run("DELETE FROM answers WHERE bet=?", bet["id"])
                self.set(bet["id"], topic="", stake="", quote="", target=None, **{"author" if role == "a" else "rival": None})
        self.run("DELETE FROM bets WHERE author IS NULL AND rival IS NULL")
        for table in ("takes", "answers", "votes", "prompts"):
            self.run(f"DELETE FROM {table} WHERE user=?", user)
        self.run("DELETE FROM events WHERE dest=?", user)
        self.run("DELETE FROM people WHERE id=?", user)
        self.run("DELETE FROM chats WHERE id=?", user)
        return notify

    def clean(self, now: float) -> None:
        for bet in self.all("SELECT id FROM bets WHERE (status='draft' AND created<?) OR (status='closed' AND done<?)", now - DAY, now - 7 * DAY):
            self.erase(bet["id"])
        for chat in self.all("SELECT id FROM chats WHERE alive=0 AND gone<?", now - GONE_DAYS * DAY):
            for bet in self.all("SELECT id FROM bets WHERE chat=?", chat["id"]):
                self.erase(bet["id"])
            self.run("DELETE FROM chats WHERE id=?", chat["id"])
        self.run("UPDATE bets SET topic='', stake='', quote='' WHERE status='done' AND done<? AND started<? AND topic<>''",
                 now - KEEP_DAYS * DAY, now - KEEP_DAYS * DAY)
        self.run("DELETE FROM events WHERE sent=1 AND at<?", now - 30 * DAY)
