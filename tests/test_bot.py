"""Полный проход через обработчики aiogram с поддельным Telegram: сеть не используется."""
import asyncio
import itertools
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramForbiddenError, TelegramMigrateToChat, TelegramNetworkError, TelegramRetryAfter
from aiogram.types import Chat, ChatMemberOwner, Message, Update, User

import bot as b
import content as c
from spor import Spor

G, A, R, P = -100, 1, 2, 3
NOW = datetime(2026, 12, 22, 15, tzinfo=ZoneInfo("Europe/Moscow")).timestamp()
NAMES = {A: "Аня<b>", R: "Ваня", P: "Петя", 4: "Маша"}


class Fake(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls, self.ids, self.fail = [], itertools.count(100), []

    async def close(self): ...

    async def stream_content(self, *a, **k):
        yield b""

    async def make_request(self, bot, method, timeout=None):
        name = type(method).__name__
        if name.startswith("Send") and self.fail:
            raise self.fail.pop(0)(method)
        self.calls.append((name, method))
        if name == "GetChatAdministrators":
            return [ChatMemberOwner(user=User(id=A, is_bot=False, first_name="x"), is_anonymous=False)]
        if name.startswith("Send"):
            return Message(message_id=next(self.ids), date=0, chat=Chat(id=method.chat_id, type="private"))
        return True


class World:
    def __init__(self, path=":memory:", ad=True):
        self.now, self.net, self.n, self.path, self.ad = NOW, Fake(), itertools.count(1), path, ad
        self.boot()

    def boot(self):
        bot = Bot("1:x", session=self.net, default=DefaultBotProperties(parse_mode="HTML"))
        self.app = b.App(bot, Spor(self.path), self.ad, clock=lambda: self.now)
        self.app.username = "testbot"

    @staticmethod
    def user(u):
        return {"id": u, "is_bot": False, "first_name": NAMES[u]}

    @staticmethod
    def chat(cid):
        return {"id": cid, "type": "private" if cid > 0 else "supergroup"}

    async def feed(self, **kw):
        await self.app.dp.feed_update(self.app.bot, Update.model_validate({"update_id": next(self.n), **kw}))

    async def msg(self, user, text, chat=G, reply=None, **kw):
        ent = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}] if text.startswith("/") else None
        await self.feed(message={"message_id": next(self.n), "date": 1, "chat": self.chat(chat), "from": self.user(user), "text": text, "entities": ent,
                                 **({"reply_to_message": {"date": 1, "chat": self.chat(chat), **reply}} if reply else {}), **kw})

    async def answer(self, user, text, chat=G):
        """Ответить на последний вопрос бота."""
        mid = self.app.s.one("SELECT msg FROM prompts WHERE chat=? AND user=?", chat, user)["msg"]
        await self.msg(user, text, chat, {"message_id": mid, "from": {"id": 9, "is_bot": True, "first_name": "bot"}, "text": "?"})

    def last(self, chat=G):
        """Последнее сообщение или правка с текстом."""
        for name, m in reversed(self.net.calls):
            if getattr(m, "chat_id", None) == chat and (getattr(m, "text", None) or getattr(m, "caption", None)):
                return name, m, m.text if hasattr(m, "text") and m.text else m.caption
        raise AssertionError("бот молчит")

    def text(self, chat=G):
        return self.last(chat)[2]

    def buttons(self, chat=G):
        for _, m in reversed(self.net.calls):
            mark = getattr(m, "reply_markup", None)
            if getattr(m, "chat_id", None) == chat and hasattr(mark, "inline_keyboard"):
                yield from (x for row in mark.inline_keyboard for x in row)

    async def press(self, user, prefix, chat=G):
        data = next(x.callback_data for x in self.buttons(chat) if (x.callback_data or "").startswith(prefix))
        await self.tap(user, data, chat)
        return data

    async def tap(self, user, data, chat=G):
        await self.feed(callback_query={"id": "1", "chat_instance": "1", "data": data, "from": self.user(user),
                                        "message": {"message_id": 50, "date": 1, "chat": self.chat(chat), "text": "x"}})

    def alert(self):
        return next(m.text for n, m in reversed(self.net.calls) if n == "AnswerCallbackQuery")

    def sent(self, chat=None):
        return [(n, m) for n, m in self.net.calls if n in ("SendMessage", "SendPhoto") and (chat is None or m.chat_id == chat)]

    async def jump(self, **kw):
        self.now = datetime(**kw, tzinfo=ZoneInfo("Europe/Moscow")).timestamp()
        for _ in range(4):
            await self.app.tick()

    async def group_bet(self):
        await self.msg(A, "/spor до лета Ваня не бросит курить")
        await self.press(A, "stakepage"); await self.press(A, "stake:1:0")
        await self.press(A, "go:")
        await self.press(R, "accept:")


def go(coro):
    asyncio.run(coro)


def test_group_from_bet_to_diploma():
    async def run():
        w = World()
        await w.msg(A, "/spor до лета Ваня не бросит курить")
        assert "1 июня 2027, вторник, 12:00 (Москва)" in w.text() and "Аня&lt;b&gt;" in w.text()
        await w.press(R, "go:")
        assert "другой человек" in w.alert()
        await w.press(A, "stakepage"); await w.press(A, "stake:1:0")
        assert "печёт блины" in w.text()
        await w.press(A, "go:")
        await w.press(A, "accept:")
        assert "С собой" in w.alert()
        await w.press(R, "accept:")
        assert w.last()[0] == "SendPhoto" and "Забились!" in w.text() and "SkyrimVPN" not in w.text()
        await w.press(R, "accept:")
        assert "Соперник уже нашёлся" in w.alert()
        await w.press(P, "take:1:a")
        await w.jump(year=2027, month=6, day=1, hour=11, minute=59)
        assert "Половина срока" not in w.text()  # протухло: бот «спал» полгода
        await w.jump(year=2027, month=6, day=1, hour=12)
        assert "Срок вышел" in w.text() and "tg://user?id=2" in w.text()
        count = len(w.sent())
        await w.jump(year=2027, month=6, day=1, hour=13)
        assert len(w.sent()) == count
        await w.press(P, "ans:1:a")
        assert "только те" in w.alert()
        await w.press(A, "ans:1:a"); await w.press(R, "ans:1:a")
        assert w.last()[0] == "SendPhoto"
        assert "Правота за Аня" in w.text() and "Петя" in w.text() and c.AD_URL in w.text()
        assert not any(x.url for x in list(w.buttons())[:1])  # в группе реклама только строкой под итогом
        await w.jump(year=2027, month=6, day=4, hour=13)
        assert "напоминаю про уговор" in w.text()
        await w.press(R, "kept:")
        assert "держит слово" in w.text()
        await w.msg(P, "/top")
        assert "Аня&lt;b&gt;: 1 из 1" in w.text() and "Ваня: 0 из 1" in w.text()
    go(run())


def test_reply_to_message_challenges_its_author():
    async def run():
        w = World()
        await w.msg(A, "/spor", reply={"message_id": 7, "from": World.user(R), "text": "до мая брошу курить"})
        assert "Ваня: «до мая брошу курить»" in w.text() and "Аня&lt;b&gt;</b>: не будет" in w.text()
        await w.press(A, "go:")
        await w.press(P, "accept:")
        assert "вызов для Ваня" in w.alert()
        await w.press(R, "decline:")
        assert "отклонён" in w.text() and not w.app.s.one("SELECT 1 FROM bets")
    go(run())


def test_step_by_step_with_words_and_refusals():
    async def run():
        w = World()
        await w.msg(A, "/spor")
        await w.msg(P, "просто болтаю", reply={"message_id": 100, "from": {"id": 9, "is_bot": True, "first_name": "b"}, "text": "?"})
        assert w.app.s.bet(1)["topic"] == ""  # чужой ответ не в счёт
        await w.answer(A, "Ваня выучит китайский")
        assert "Когда вскрываем" in w.text()
        await w.press(A, "ask:1:due")
        await w.answer(A, "когда рак свистнет")
        assert "Не понял срок" in w.text()
        await w.answer(A, "31 июня")
        assert "Такого числа" in w.text()
        await w.answer(A, "через месяц")
        assert "22 января 2027" in w.text()
        await w.press(A, "stakepage"); await w.press(A, "ask:1:stake")
        for bad in ("даёт 1000 рублей", "10 USDT", "дарит подарок", "пьёт водку залпом", "голый бежит по улице"):
            await w.answer(A, bad)
            assert w.app.s.bet(1)["stake"] == ""
        await w.answer(A, "рисует кота")
        assert "Кто неправ, рисует кота" in w.text()
        await w.press(A, "flip:"); await w.press(A, "remind:")
        await w.msg(A, "/spor спорим на 500 рублей, что придёт завтра")
        assert "не спорим" in w.text()
    go(run())


def test_one_line_form():
    async def run():
        w = World()
        await w.msg(A, "/spor Ваня опоздает | завтра в 9:30 | рисует кота")
        assert "23 декабря 2026, среда, 09:30" in w.text() and "рисует кота" in w.text()
    go(run())


def test_group_silence_without_command():
    async def run():
        w = World()
        await w.msg(A, "обычная болтовня")
        assert not w.sent()
        await w.msg(A, "/help")
        assert "SkyrimVPN" not in w.text()
    go(run())


def test_private_by_link():
    async def run():
        w = World()
        await w.msg(A, "/start", A)
        assert "SkyrimVPN" in w.text(A) and list(w.buttons(A))[-1].url == c.AD_URL
        await w.msg(A, "до лета Ваня не бросит курить", A)
        await w.press(A, "go:", A)
        token = w.app.s.bet(1)["token"]
        assert f"start=b_{token}" in w.text(A)
        await w.tap(P, "accept:1", P)  # номер без ключа из ссылки не пускает
        assert "не ваш" in w.alert()
        await w.msg(R, f"/start b_{token}", R)
        await w.press(R, "accept:", R)
        await w.app.tick()
        assert {m.chat_id for n, m in w.sent() if n == "SendPhoto"} == {A, R}
        await w.msg(P, f"/start b_{token}", P)
        assert "уже начался" in w.text(P)
        w.app.s.set_chat(A, rare=0); w.app.s.set_chat(R, rare=0)
        await w.jump(year=2027, month=6, day=1, hour=12)
        await w.press(A, "ans:1:a", A); await w.press(R, "ans:1:r", R)
        assert "не сошлись" in w.text(A)
        await w.press(R, "move:", R); await w.press(R, "shift:1:7", R)
        assert "8 июня 2027" in w.text(A)
        await w.press(A, "offer:1:1", A)
        assert "Срок перенесён" in w.text(R)
        await w.jump(year=2027, month=6, day=8, hour=12)
        await w.press(A, "ans:1:r", A); await w.press(R, "ans:1:r", R)
        await w.app.tick()
        for u in (A, R):
            assert "Правота за Ваня" in w.text(u) and any(x.url == c.AD_URL for x in list(w.buttons(u))[:3])
    go(run())


def test_link_bet_moves_to_group():
    async def run():
        w = World()
        await w.msg(A, "до лета Ваня не бросит курить", A)
        await w.press(A, "go:", A)
        token = w.app.s.bet(1)["token"]
        await w.msg(R, f"/start b_{token}")
        assert "только автор" in w.text()
        await w.msg(A, f"/start b_{token}")
        await w.press(R, "accept:")
        assert w.last()[0] == "SendPhoto"
    go(run())


def test_vote_and_custom_offer():
    async def run():
        w = World()
        await w.group_bet()
        await w.jump(year=2027, month=6, day=1, hour=12)
        await w.press(A, "ans:1:a"); await w.press(R, "ans:1:r")
        assert "решает чат" in w.text()
        await w.press(P, "vote:1:r")
        assert any("Ваня · 1" in x.text for x in w.buttons())
        await w.press(A, "move:"); await w.press(A, "shift:1:0")
        await w.answer(A, "до 1 июля")
        assert "1 июля 2027" in w.text()
        await w.press(R, "offer:1:0")
        assert "остаётся как есть" in w.text()
        await w.jump(year=2027, month=6, day=2, hour=13)
        assert "Правота за Ваня" in w.text() and "решил чат" in w.text()
    go(run())


def test_restart_no_doubles(tmp_path):
    async def run():
        w = World(tmp_path / "z.db")
        await w.group_bet()
        w.app.s.db.close(); w.boot()
        await w.jump(year=2027, month=6, day=1, hour=12)
        n = len(w.sent())
        w.app.s.db.close(); w.boot()
        await w.jump(year=2027, month=6, day=1, hour=14)
        assert len(w.sent()) == n
        await w.press(A, "ans:1:draw"); await w.press(R, "ans:1:draw")
        assert "Ничья" in w.text()
    go(run())


def test_network_troubles():
    async def run():
        w = World()
        await w.group_bet()
        n = len(w.sent())
        # соединения не было и лимит группы: вопрос вернётся в очередь
        w.net.fail = [lambda m: TelegramNetworkError(method=m, message="ClientConnectorDNSError: x")]
        await w.jump(year=2027, month=6, day=1, hour=12)
        assert len(w.sent()) == n
        w.net.fail = [lambda m: TelegramRetryAfter(method=m, message="x", retry_after=30)]
        await w.jump(year=2027, month=6, day=1, hour=12, minute=2)
        assert len(w.sent()) == n
        # обрыв после отправки: дошло или нет, неизвестно, второй раз сразу не шлём
        w.net.fail = [lambda m: TelegramNetworkError(method=m, message="TimeoutError")]
        await w.jump(year=2027, month=6, day=1, hour=12, minute=4)
        await w.jump(year=2027, month=6, day=2, hour=12)
        assert len(w.sent()) == n
        await w.jump(year=2027, month=6, day=3, hour=13)
        assert len(w.sent()) == n + 1 and "последний" in w.text()
    go(run())


def test_group_upgrade_and_kick():
    async def run():
        w = World()
        await w.group_bet()
        w.net.fail = [lambda m: TelegramMigrateToChat(method=m, message="x", migrate_to_chat_id=-777)]
        await w.jump(year=2027, month=6, day=1, hour=12)
        assert "Срок вышел" in w.text(-777) and w.app.s.bet(1)["chat"] == -777
        w.net.fail = [lambda m: TelegramForbiddenError(method=m, message="kicked")]
        await w.jump(year=2027, month=6, day=4, hour=12)
        assert w.app.s.chat(-777)["alive"] == 0
    go(run())


def test_lists_leave_settings_delete():
    async def run():
        w = World()
        await w.group_bet()
        await w.msg(P, "/spory")
        await w.press(R, "show:")
        await w.press(P, "leave:")
        assert "не участвуете" in w.alert()
        await w.press(R, "leave:1")
        assert "точно выйти" in w.text()
        await w.press(R, "leave:1:yes")
        assert "закрыт без победителя" in w.text()
        await w.msg(R, "/settings")
        await w.press(R, "rare")
        assert "администраторы" in w.alert()
        await w.press(A, "rare")
        assert "выключены" in w.text()
        await w.press(A, "zones"); await w.press(A, "zone:11")
        assert "Владивосток, сейчас 22:00" in w.text()
        await w.msg(A, "/spor до лета снег сойдёт")
        await w.press(A, "go:"); await w.press(R, "accept:")
        await w.msg(R, "/delete", R)
        await w.press(R, "wipe", R)
        assert "удалил свои данные" in w.text() and "больше нет" in w.text(R)
        assert "Ваня" not in "\n".join(w.app.s.db.iterdump())
    go(run())


def test_without_ads():
    async def run():
        w = World(ad=False)
        await w.msg(A, "/start", A); await w.msg(A, "/help", A)
        await w.group_bet()
        await w.jump(year=2027, month=6, day=1, hour=12)
        await w.press(A, "ans:1:a"); await w.press(R, "ans:1:a")
        assert not any("Skyrim" in str(m) for _, m in w.net.calls)
    go(run())


def test_anonymous_admin_and_forum_topic():
    async def run():
        w = World()
        await w.msg(A, "/spor до лета", sender_chat=World.chat(G))
        assert "анонимно" in w.text()
        await w.msg(A, "/spor до лета снег сойдёт", message_thread_id=55, is_topic_message=True)
        assert w.last()[1].message_thread_id == 55 and w.app.s.bet(1)["thread"] == 55
    go(run())


def test_log_has_no_private_text(caplog):
    async def run():
        w = World()
        def boom(*a, **k):
            raise ValueError(a[3])  # в ошибке оказался текст человека
        w.app.s.draft = boom
        await w.msg(A, "/spor тайный текст спора до лета")
    go(run())
    assert "ValueError" in caplog.text and "тайный" not in caplog.text


@pytest.mark.parametrize("reads", [False, True])
def test_main(monkeypatch, reads):
    async def run():
        w = World()
        me = User(id=1, is_bot=True, first_name="x", username="realname", can_read_all_group_messages=reads)
        async def get_me(*a, **k): return me
        async def polling(bot, allowed_updates):
            assert allowed_updates == ["message", "callback_query", "my_chat_member"]
            await asyncio.sleep(.05)
        monkeypatch.setattr(Bot, "get_me", get_me)
        monkeypatch.setattr(w.app.dp, "start_polling", polling)
        if reads:
            with pytest.raises(SystemExit):
                await w.app.main()
        else:
            await w.app.main()
            assert w.app.username == "realname" and [n for n, _ in w.net.calls].count("SetMyCommands") == 2
    go(run())
