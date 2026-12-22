"""Telegram-бот «Забились». Правила спора в spor.py, даты в dates.py, картинки в card.py."""
from __future__ import annotations

import asyncio
import html
import logging
import time
from contextvars import ContextVar
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from urllib.parse import quote

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import (TelegramAPIError, TelegramForbiddenError, TelegramMigrateToChat, TelegramNetworkError,
                                TelegramRetryAfter)
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (BotCommand, BotCommandScopeAllGroupChats, BotCommandScopeAllPrivateChats, BufferedInputFile, CallbackQuery,
                           ChatMemberUpdated, ForceReply, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Message,
                           ReplyParameters)

import card
import config
import content as c
import dates
from spor import STAKE_MAX, TOPIC_MAX, Refuse, Spor

log = logging.getLogger("zabilis")
esc = html.escape
THREAD: ContextVar[int | None] = ContextVar("thread", default=None)  # тема форума, в которой идёт разговор
REMIND = {0: "не напоминать", 1: "через день", 3: "через 3 дня", 7: "через неделю"}
YES, NO = "так и будет", "не будет"
ANON = {1087968824, 136817688, 777000}  # анонимный админ, канал, служебный
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)


def kb(*rows) -> InlineKeyboardMarkup:
    """Ряд кнопок: ("текст", "данные"); адрес https уходит в url."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, url=d) if d.startswith("https://") else InlineKeyboardButton(text=t, callback_data=d)
         for t, d in row] for row in rows if row])


def cut(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def not_sent(error: Exception) -> bool:
    """Запрос точно не ушёл: соединения не было вовсе. Обрыв посреди ответа сюда не входит."""
    return isinstance(error, TelegramNetworkError) and "ClientConnector" in str(error)


class App:
    def __init__(self, bot: Bot, spor: Spor, ad: bool = True, clock=time.time):
        self.bot, self.s, self.ad, self.clock = bot, spor, ad, clock
        self.username = ""
        self.lock = asyncio.Lock()
        self.dp = Dispatcher()
        self.routes()

    # отправка
    async def call(self, chat: int, make, wait: bool = True):
        """Вызов Telegram. Отказы не роняют бота. В журнал идёт только вид ошибки: тексты споров туда не попадают."""
        for _ in range(3):
            try:
                return await make(chat)
            except TelegramRetryAfter as error:
                if not wait or error.retry_after > 60:
                    raise
                await asyncio.sleep(error.retry_after)
            except TelegramMigrateToChat as error:
                self.s.migrate(chat, error.migrate_to_chat_id)
                chat = error.migrate_to_chat_id
            except TelegramForbiddenError:
                self.s.presence(chat, False, self.clock())
                return None
            except TelegramNetworkError:
                raise
            except TelegramAPIError as error:
                log.warning("Telegram отказал: %s", type(error).__name__)
                return None
        return None

    async def say(self, chat: int, text: str, markup=None, reply: int | None = None, wait: bool = True):
        params = ReplyParameters(message_id=reply, allow_sending_without_reply=True) if reply else None
        return await self.call(chat, lambda to: self.bot.send_message(to, text, reply_markup=markup, reply_parameters=params, message_thread_id=THREAD.get(),
                                                                      link_preview_options=NO_PREVIEW), wait)

    async def photo(self, chat: int, data: bytes, name: str, caption: str, markup=None, wait: bool = True):
        return await self.call(chat, lambda to: self.bot.send_photo(to, BufferedInputFile(data, name), caption=caption,
                                                                    reply_markup=markup, message_thread_id=THREAD.get()), wait)

    async def edit(self, message, text: str, markup=None) -> None:
        """Правка своего сообщения. Лимит правок не ждём: на следующем нажатии текст догонит."""
        async def make(_):
            if getattr(message, "photo", None):
                return await self.bot.edit_message_caption(chat_id=message.chat.id, message_id=message.message_id, caption=text, reply_markup=markup)
            return await self.bot.edit_message_text(text, chat_id=message.chat.id, message_id=message.message_id, reply_markup=markup,
                                                    link_preview_options=NO_PREVIEW)
        try:
            await self.call(message.chat.id, make, wait=False)
        except TelegramAPIError as error:
            log.warning("Правка не прошла: %s", type(error).__name__)

    async def buttons(self, chat: int, msg: int | None, markup=None) -> None:
        if msg:
            try:
                await self.call(chat, lambda to: self.bot.edit_message_reply_markup(chat_id=to, message_id=msg, reply_markup=markup), wait=False)
            except TelegramAPIError as error:
                log.warning("Кнопки не обновились: %s", type(error).__name__)

    # слова
    def name(self, user, ping: bool = False) -> str:
        name = esc(self.s.name(user))
        return f'<a href="tg://user?id={user}">{name}</a>' if ping and user else f"<b>{name}</b>"

    def topic(self, bet) -> str:
        who = f"{esc(bet['quote'])}: " if bet["quote"] else ""
        return f"{who}«{esc(bet['topic'])}»"

    def said(self, bet, role: str) -> str:
        return YES if (role == "a") == bool(bet["author_yes"]) else NO

    def due(self, bet, at: float | None = None) -> str:
        tz = self.s.tz(bet).key
        return f"{dates.human(self.s.local(bet, at))} ({c.CITY.get(tz, tz)})"

    def sides(self, bet, ping: bool = False) -> str:
        rows = [f"{self.name(bet['author'], ping)}: {self.said(bet, 'a')}"]
        rows.append(f"{self.name(bet['rival'], ping)}: {self.said(bet, 'r')}" if bet["rival"] or bet["status"] not in ("draft", "open")
                    else f"Соперник: {self.said(bet, 'r')}")
        return "\n".join(rows)

    def terms(self, bet) -> str:
        return f"Срок: <b>{self.due(bet)}</b>\nКто неправ, {esc(bet['stake'] or c.HONOR)}"

    def link(self, bet) -> str:
        return f"https://t.me/{self.username}?start=b_{bet['token']}"

    # экраны
    async def menu(self, chat: int) -> None:
        rows = [[("🤝 Новый спор", "new")], [("Мои споры", "list"), ("Кто чаще прав", "top")],
                [("Позвать в группу", f"https://t.me/{self.username}?startgroup=1")], [("Как это работает", "help")]]
        if self.ad:
            rows.append([c.AD_BUTTON])
        await self.say(chat, c.HELLO + (c.AD_BLOCK if self.ad else ""), kb(*rows))

    async def help(self, chat: int, private: bool) -> None:
        await self.say(chat, c.HELP + (c.AD_BLOCK if self.ad and private else ""), kb([c.AD_BUTTON]) if self.ad and private else None)

    async def ask(self, chat: int, user: int, bet: int, field: str, reply: int | None = None) -> None:
        text, hint = {
            "topic": ("О чём спорим? Напишите утверждение, которое сбудется или нет", "До лета Ваня не бросит курить"),
            "due": ("Когда вскрываем? Можно словами: «через месяц», «до 1 июня», «к лету»", "До 1 июня"),
            "stake": ("Что делает тот, кто неправ? Продолжите фразу «Кто неправ, …»", "печёт блины на всех"),
            "offer": ("На какой срок перенести? Например: «до 1 июля» или «через неделю»", "Через неделю"),
        }[field]
        if chat != user:
            text = f"{self.name(user, True)}, {text[0].lower()}{text[1:]}\n\nОтветьте на это сообщение"
        sent = await self.call(chat, lambda to: self.bot.send_message(
            to, text, message_thread_id=THREAD.get(), reply_markup=ForceReply(selective=True, input_field_placeholder=hint),
            reply_parameters=ReplyParameters(message_id=reply, allow_sending_without_reply=True) if reply else None))
        if sent:
            self.s.ask_text(chat, user, sent.message_id, bet, field, self.clock())

    def draft_view(self, bet, page: str = ""):
        b = bet["id"]
        if page == "due" or not bet["due"]:
            text = f"{self.topic(bet)}\n\nКогда вскрываем?"
            now = self.s.now_in(bet["chat"] or bet["author"], self.clock())
            year = now.year if now.month < 12 else now.year + 1
            words = ["через неделю", "через месяц", "через полгода", "к лету", f"до конца {year} года"]
            pairs = [(w[0].upper() + w[1:], f"due:{b}:{i}:{year}") for i, w in enumerate(words)]
            return text, kb(pairs[:2], pairs[2:4], pairs[4:], [("✍️ Своими словами", f"ask:{b}:due")], [("Отмена", f"drop:{b}")])
        if page == "stake":
            return (f"{self.topic(bet)}\n\nКто неправ, что делает?\nДеньги, подарки, опасное и унизительное не принимаю",
                    kb(*[[(s[0].upper() + s[1:], f"stake:{b}:{i}")] for i, s in enumerate(c.STAKES)],
                       [("Ничего, спорим на честное слово", f"stake:{b}:-1")], [("✍️ Своё условие", f"ask:{b}:stake")], [("Назад", f"draft:{b}")]))
        remind = f"\nНапомнить про уговор: {REMIND[bet['remind']]}, один раз" if bet["stake"] and bet["remind"] else ""
        text = f"<b>Проверьте условия</b>\n\n{self.topic(bet)}\n\n{self.sides(bet)}\n{self.terms(bet)}{remind}"
        rows = [[("✅ Всё верно, зову соперника", f"go:{b}")], [("📅 Срок", f"duepage:{b}"), ("🎲 Условие", f"stakepage:{b}")],
                [(f"Я за «{YES if bet['author_yes'] else NO}», поменять", f"flip:{b}")]]
        if bet["stake"]:
            rows.append([(f"Напоминание: {REMIND[bet['remind']]}", f"remind:{b}")])
        return text, kb(*rows, [("Отмена", f"drop:{b}")])

    async def show_draft(self, chat: int, bet, page: str = "") -> None:
        text, markup = self.draft_view(bet, page)
        await self.say(chat, text, markup)

    def open_view(self, bet):
        b = bet["id"]
        call = (f"{self.name(bet['target'], True)}, это вызов вам" if bet["target"] and bet["chat"] else "Кто не согласен?")
        text = f"<b>{'Спор ищет соперника' if not bet['target'] else 'Вызов на спор'}</b>\n\n{self.topic(bet)}\n\n{self.sides(bet)}\n{self.terms(bet)}\n\n{call}"
        return text, kb([("🤝 Забились", f"accept:{b}")], [("Отказаться", f"decline:{b}")] if bet["target"] else [])

    async def show_open(self, bet) -> None:
        text, markup = self.open_view(bet)
        if bet["chat"]:
            sent = await self.say(bet["chat"], text, markup)
            if sent:
                self.s.set(bet["id"], message=sent.message_id)
            return
        share = "https://t.me/share/url?url=" + quote(self.link(bet), safe="") + "&text=" + quote("Забьёмся? Спор внутри, осталось нажать одну кнопку")
        await self.say(bet["author"], f"<b>Вызов готов</b>\n\n{self.topic(bet)}\n\n{self.sides(bet)}\n{self.terms(bet)}\n\n"
                       f"Отправьте другу ссылку. Спор начнётся, когда он нажмёт «Забились»\n{self.link(bet)}",
                       kb([("📨 Отправить другу", share)], [("В группу", f"https://t.me/{self.username}?startgroup=b_{bet['token']}")],
                          [("Убрать вызов", f"leave:{bet['id']}")]))

    def take_buttons(self, bet):
        n = self.s.counts(bet["id"])
        return kb([(f"За: {cut(self.s.name(bet[col]), 16)}" + (f" · {n[role]}" if n[role] else ""), f"take:{bet['id']}:{role}")
                   for role, col in (("a", "author"), ("r", "rival"))])

    async def started(self, dest: int, bet) -> None:
        yes, no = (bet["author"], bet["rival"]) if bet["author_yes"] else (bet["rival"], bet["author"])
        made = self.s.local(bet, bet["started"])
        data = await asyncio.to_thread(card.receipt, self.full_topic(bet), self.s.name(yes), self.s.name(no), dates.human(self.s.local(bet), True),
                                       bet["stake"] or c.HONOR, f"{made:%d.%m.%Y}", self.ad)
        text = f"<b>Забились!</b>\n\n{self.sides(bet)}\nВернусь {self.due(bet)} и спрошу, кто прав"
        extra = "\n\nОстальные могут выбрать, за кого они, до половины срока" if bet["chat"] else "\n\nКартинку можно переслать"
        sent = await self.photo(dest, data, "raspiska.png", text + extra, self.take_buttons(bet) if bet["chat"] else None, wait=False)
        if sent and bet["chat"]:
            self.s.set(bet["id"], message=sent.message_id)

    def full_topic(self, bet) -> str:
        return f"{bet['quote']}: {bet['topic']}" if bet["quote"] else bet["topic"]

    def ask_view(self, bet, again: bool = False):
        b = bet["id"]
        n = len(self.s.all("SELECT 1 FROM answers WHERE bet=?", b))
        head = "Спрошу ещё раз, последний" if again else "Срок вышел"
        tail = "Жду второй ответ" if n else "Ответьте оба. Ответы друг друга увидите после второго"
        text = f"<b>{head}: кто был прав?</b>\n\n{self.topic(bet)}\n\n{self.sides(bet, True)}\nДоговаривались на {self.due(bet)}\n\n{tail}"
        return text, kb([(f"Правота за: {cut(self.s.name(bet['author']), 18)}", f"ans:{b}:a")], [(f"Правота за: {cut(self.s.name(bet['rival']), 18)}", f"ans:{b}:r")],
               [("Ничья", f"ans:{b}:draw"), ("Перенести", f"move:{b}")])

    def vote_view(self, bet):
        b, n = bet["id"], self.s.counts(bet["id"], "votes")
        text = (f"<b>Стороны не сошлись, решает чат</b>\n\n{self.topic(bet)}\n\n{self.sides(bet)}\n\n"
                f"Голосуют все, кроме спорщиков, до {self.due(bet, bet['vote_end'])}. Поровну значит ничья")
        return text, kb(*[[(f"{cut(self.s.name(bet[k]), 18)} · {n[r]}", f"vote:{b}:{r}")] for r, k in (("a", "author"), ("r", "rival"))],
                        [("Стороны: ничья", f"ans:{b}:draw"), ("Стороны: перенести", f"move:{b}")])

    async def result(self, dest: int, bet, wait: bool = True) -> None:
        """Итог. Реклама: в личке кнопкой, в группе строкой под итогом, отдельных сообщений нет."""
        sign = c.AD_SIGN if self.ad and bet["chat"] else ""
        more = kb([("Забиться снова", "new")], [c.AD_BUTTON] if self.ad and not bet["chat"] else [])
        if bet["status"] == "closed":
            why = {"left": "Один из спорщиков вышел", "silence": "Стороны так и не ответили"}.get(bet["how"], "Стороны не договорились")
            await self.say(dest, f"{why}. Спор {self.topic(bet)} закрыт без победителя", wait=wait)
            return
        if bet["winner"] == "draw":
            how = "Голоса разделились поровну" if bet["how"] == "vote" else "Стороны согласны"
            await self.say(dest, f"<b>Ничья</b>\n\n{self.topic(bet)}\n{how}. Никто никому ничего не должен{sign}", more, wait=wait)
            return
        win, lose, other = (bet["author"], bet["rival"], "r") if bet["winner"] == "a" else (bet["rival"], bet["author"], "a")
        how = {"agree": "Итог признали обе стороны", "vote": "Итог решил чат", "conceded": "Соперник признал итог"}[bet["how"]]
        span = f"{self.s.local(bet, bet['started']):%d.%m.%Y} – {self.s.local(bet):%d.%m.%Y}"
        data = await asyncio.to_thread(card.diploma, self.s.name(win), self.full_topic(bet), self.s.name(lose), self.said(bet, other), span, how, self.ad)
        fans = [r["user"] for r in self.s.all("SELECT user FROM takes WHERE bet=? AND side=? LIMIT 20", bet["id"], bet["winner"])]
        text = f"<b>Правота за {esc(self.s.name(win))}</b>\n{how}"
        if bet["stake"]:
            text += f"\n\n{self.name(lose)} по уговору {esc(bet['stake'])}"
        if fans:
            text += "\n\nТоже угадали: " + ", ".join(esc(self.s.name(u)) for u in fans)
        await self.photo(dest, data, "gramota.png", text + sign, more, wait=wait)

    async def listing(self, chat: int, private: bool) -> None:
        bets = self.s.open_bets(chat, private)
        far = self.s.elsewhere(chat) if private else 0
        tail = f"\n\nЕщё споров в группах: {far}. Их видно там по команде /spory" if far else ""
        if not bets:
            await self.say(chat, "Открытых споров нет. Начать: /spor" + tail)
            return
        state = {"open": "ждёт соперника", "active": "идёт", "asking": "ждёт ответа сторон", "voting": "решает чат"}
        rows, marks = [], []
        for i, bet in enumerate(bets[:10], 1):
            rows.append(f"{i}. {self.topic(dict(bet) | {'topic': cut(bet['topic'], 90)})}\n{dates.human(self.s.local(bet), True)}, {state[bet['status']]}")
            marks.append((str(i), f"show:{bet['id']}"))
        more = f"\n\nПоказаны ближайшие 10 из {len(bets)}" if len(bets) > 10 else ""
        await self.say(chat, "<b>Открытые споры</b>\n\n" + "\n\n".join(rows) + more + tail + "\n\nПодробнее и выход:", kb(marks[:5], marks[5:]))

    async def table(self, chat: int, private: bool) -> None:
        rows = self.s.top(chat, private)[:15]
        if not rows:
            await self.say(chat, "Таблица пустая: ещё ни один спор не закончился с победителем")
            return
        await self.say(chat, "<b>Кто чаще прав</b>\n\n" + "\n".join(f"{i}. {esc(self.s.name(u))}: {w} из {n}" for i, (u, w, n) in enumerate(rows, 1)) +
                       "\n\nСчитаю споры с победителем и тех, кто занимал сторону")

    async def ask_wipe(self, chat: int) -> None:
        await self.say(chat, "Сотру ваше имя, номер аккаунта, ответы, голоса и настройки. Идущие споры с вами закроются, вызовы пропадут. "
                       "У законченных споров сотрётся текст, а сопернику останется строка в таблице без вашего имени\n\n"
                       "Мои сообщения и картинки в чатах останутся, их можно удалить только там. Отменить нельзя",
                       kb([("Удалить мои данные", "wipe")]))

    def settings_view(self, chat: int):
        row = self.s.chat(chat)
        now = self.s.now_in(chat, self.clock())
        text = (f"<b>Настройки</b>\n\nЧасовой пояс: {c.CITY.get(row['tz'], row['tz'])}, сейчас {now:%H:%M}. Уже начатые споры при смене пояса "
                "вскроются в тот же момент\n\nРедкие напоминания: "
                + ("включены. Середина длинного спора и годовщина, не чаще раза в две недели" if row["rare"] else "выключены. Вопрос в срок всё равно придёт"))
        return text, kb([("Сменить часовой пояс", "zones")], [("Выключить напоминания" if row["rare"] else "Включить напоминания", "rare")])

    async def guard(self, call: CallbackQuery) -> None:
        """Настройки группы меняют её администраторы."""
        chat = call.message.chat
        if chat.type != "private":
            admins = await self.bot.get_chat_administrators(chat.id)
            if call.from_user.id not in {a.user.id for a in admins}:
                raise Refuse("Настройки группы меняют её администраторы")

    # создание
    async def begin(self, message: Message, text: str) -> None:
        user, chat, private, now = message.from_user, message.chat.id, message.chat.type == "private", self.clock()
        if message.sender_chat or user.id in ANON:
            raise Refuse("Вы пишете анонимно, и я не пойму, чей это спор. Напишите от своего имени")
        target, said, yes, source = None, "", True, message.reply_to_message
        parts = [p.strip() for p in text.replace("\n", "|").split("|") if p.strip()]
        topic = parts[0] if parts else ""
        if not topic and source and not source.forum_topic_created and source.from_user and not source.from_user.is_bot:
            topic = " ".join((source.text or source.caption or "").split())
            if topic and source.from_user.id not in (user.id, *ANON) and not source.sender_chat:
                target, said, yes = source.from_user.id, source.from_user.first_name, False
                self.s.meet(target, source.from_user.first_name)
        if len(topic) > TOPIC_MAX:
            raise Refuse(f"Слишком длинно. Уложите суть спора в {TOPIC_MAX} знаков")
        if topic and (why := c.refuse(topic, "topic")):
            raise Refuse(why)
        bet = self.s.draft(None if private else chat, user.id, now, topic, target, said, yes, THREAD.get())
        local = self.s.now_in(chat, now)
        for part in parts[1:]:
            due = self.words(part, local, True)
            if due:
                self.s.set(bet["id"], due=self.s.stamp(chat, due))
            elif why := c.refuse(part, "stake"):
                await self.say(chat, why)
            else:
                self.s.set(bet["id"], stake=part[:STAKE_MAX])
        if topic and not self.s.bet(bet["id"])["due"] and (due := self.words(topic, local, False)):
            self.s.set(bet["id"], due=self.s.stamp(chat, due))
        if not topic:
            await self.ask(chat, user.id, bet["id"], "topic", message.message_id)
        else:
            await self.show_draft(chat, self.s.bet(bet["id"]))

    @staticmethod
    def words(text: str, local: datetime, whole: bool) -> datetime | None:
        try:
            return dates.parse(text, local, whole)
        except dates.DateError:
            return None

    async def reply(self, message: Message, prompt) -> None:
        """Человек ответил на вопрос бота."""
        chat, user, now = message.chat.id, message.from_user.id, self.clock()
        text, field = " ".join((message.text or "").split()), prompt["field"]
        if not text:
            raise Refuse("Нужен текст")
        if field in ("due", "offer"):
            try:
                due = dates.parse(text, self.s.now_in(chat, now), whole=True)
            except dates.DateError as error:
                raise Refuse(str(error)) from None
            if not due:
                raise Refuse("Не понял срок. Напишите, например: через месяц, до 1 июня, к лету. Ответьте на тот же вопрос ещё раз")
            at = self.s.stamp(chat, due)
            if field == "offer":
                bet = self.s.offer(prompt["bet"], user, at, now)
                self.s.drop_prompt(chat, user)
                await self.show_offer(bet)
                return
            self.s.own_draft(prompt["bet"], user)
            self.s.set(prompt["bet"], due=at)
        else:
            limit = TOPIC_MAX if field == "topic" else STAKE_MAX
            if len(text) > limit:
                raise Refuse(f"Слишком длинно, нужно до {limit} знаков. Ответьте короче")
            if why := c.refuse(text, field):
                raise Refuse(why)
            self.s.own_draft(prompt["bet"], user)
            self.s.set(prompt["bet"], **{field: text})
            if field == "topic" and (due := self.words(text, self.s.now_in(chat, now), False)):
                self.s.set(prompt["bet"], due=self.s.stamp(chat, due))
        self.s.drop_prompt(chat, user)
        await self.show_draft(chat, self.s.bet(prompt["bet"]))

    async def show_offer(self, bet) -> None:
        role = self.s.role(bet, bet["offer_by"])
        other = bet["rival"] if role == "a" else bet["author"]
        at = int(bet["offer_due"])
        text = f"{self.name(bet['offer_by'])} предлагает перенести спор {self.topic(bet)}\nНовый срок: <b>{self.due(bet, at)}</b>"
        await self.say(bet["chat"] or other, f"{text}\n\n{self.name(other, True)}, согласны?",
                       kb([("Согласие", f"offer:{bet['id']}:1:{at}"), ("Нет", f"offer:{bet['id']}:0:{at}")]))
        if not bet["chat"]:
            await self.say(bet["offer_by"], "Предложение отправлено. Если соперник согласится, срок сдвинется")

    async def enter(self, message: Message, token: str) -> None:
        """Пришли по ссылке друга."""
        bet = self.s.by_token(token)
        me = message.from_user.id
        if self.s.role(bet, me) == "a" and bet["status"] == "open":
            await self.show_open(bet)
        elif self.s.role(bet, me):
            await self.show(message.chat.id, bet, me)
        elif bet["status"] == "open":
            text, _ = self.open_view(bet)
            await self.say(me, text + f"\n\nНажмёте «Забились», и {esc(self.s.name(bet['author']))} увидит ваше имя", kb([("🤝 Забились", f"accept:{bet['id']}:{token}")]))
        else:
            raise Refuse("Этот спор уже начался с другим соперником. Свой можно начать прямо здесь: /spor")

    async def show(self, chat: int, bet, user: int) -> None:
        if bet["status"] == "open":
            text, markup = self.open_view(bet)
            markup = kb([("Убрать вызов", f"leave:{bet['id']}")]) if not bet["chat"] else kb([("🤝 Забились", f"accept:{bet['id']}")], [("Убрать вызов", f"leave:{bet['id']}")])
        elif bet["status"] == "asking":
            text, markup = self.ask_view(bet)
        elif bet["status"] == "voting":
            text, markup = self.vote_view(bet)
        else:
            text = f"{self.topic(bet)}\n\n{self.sides(bet)}\n{self.terms(bet)}"
            markup = kb([("Перенести срок", f"move:{bet['id']}")], [("Выйти из спора", f"leave:{bet['id']}")]) if bet["status"] == "active" else None
        await self.say(chat, text, markup)

    # маршруты
    def routes(self) -> None:
        dp = self.dp

        @dp.message.outer_middleware()
        @dp.callback_query.outer_middleware()
        async def thread(handler, event, data):
            msg = event if isinstance(event, Message) else event.message
            THREAD.set(msg.message_thread_id if getattr(msg, "is_topic_message", None) else None)
            return await handler(event, data)

        @dp.my_chat_member()
        async def member(update: ChatMemberUpdated):
            here = update.new_chat_member.status not in ("left", "kicked")
            was = update.old_chat_member.status not in ("left", "kicked")
            self.s.presence(update.chat.id, here, self.clock())
            if here and not was and update.chat.type in ("group", "supergroup"):
                await self.say(update.chat.id, c.HELLO_GROUP)

        @dp.message(F.migrate_to_chat_id)
        async def moved(message: Message):
            self.s.migrate(message.chat.id, message.migrate_to_chat_id)

        @dp.message(CommandStart())
        async def start(message: Message, command: CommandObject):
            self.s.presence(message.chat.id, True, self.clock())
            self.met(message.from_user)
            args = command.args or ""
            if message.chat.type != "private":
                if args.startswith("b_"):
                    await self.show_open(self.s.attach(args[2:], message.chat.id, message.from_user.id, THREAD.get()))
                return
            if args.startswith("b_"):
                await self.enter(message, args[2:])
            elif args == "delete":
                await self.ask_wipe(message.chat.id)
            else:
                await self.menu(message.chat.id)

        @dp.message(Command("spor", "new"))
        async def new(message: Message, command: CommandObject):
            self.met(message.from_user)
            await self.begin(message, command.args or "")

        @dp.message(Command("spory"))
        async def spory(message: Message):
            await self.listing(message.chat.id, message.chat.type == "private")

        @dp.message(Command("top"))
        async def top(message: Message):
            await self.table(message.chat.id, message.chat.type == "private")

        @dp.message(Command("help"))
        async def helping(message: Message):
            await self.help(message.chat.id, message.chat.type == "private")

        @dp.message(Command("settings"))
        async def settings(message: Message):
            await self.say(message.chat.id, *self.settings_view(message.chat.id))

        @dp.message(Command("delete"))
        async def delete(message: Message):
            if message.chat.type != "private":
                await self.say(message.chat.id, "Удаление данных только в личке со мной", kb([("Открыть личку", f"https://t.me/{self.username}?start=delete")]))
                return
            await self.ask_wipe(message.chat.id)

        @dp.message(F.text & F.from_user)
        async def text(message: Message):
            chat, user, alone = message.chat.id, message.from_user.id, message.chat.type == "private"
            reply = message.reply_to_message.message_id if message.reply_to_message else None
            prompt = self.s.prompt(chat, user, reply, alone, self.clock())
            if prompt:
                self.met(message.from_user)
                await self.reply(message, prompt)
            elif alone and not message.text.startswith("/"):
                self.met(message.from_user)
                await self.begin(message, message.text)

        @dp.callback_query()
        async def button(call: CallbackQuery):
            if not call.message or not call.data:
                await call.answer("Сообщение устарело. Откройте /spory")
                return
            self.met(call.from_user)
            try:
                note = await self.press(call, *call.data.split(":"))
            except Refuse as error:
                await self.pop(call, str(error), True)
                return
            await self.pop(call, note or "")
            await self.tick()

        @dp.error(F.update.message.as_("message"))
        async def failed(event, message: Message):
            if isinstance(event.exception, Refuse):
                await self.say(message.chat.id, esc(str(event.exception)), reply=message.message_id)
            else:
                log.error("Сбой обработчика: %s", type(event.exception).__name__, exc_info=self.safe_trace(event.exception))
            return True

        @dp.error()
        async def broken(event):
            log.error("Сбой обработчика: %s", type(event.exception).__name__, exc_info=self.safe_trace(event.exception))
            return True

    @staticmethod
    def safe_trace(error: BaseException):
        """След ошибки без её текста: в тексте может оказаться сообщение человека."""
        return (RuntimeError, RuntimeError(type(error).__name__), error.__traceback__)

    def met(self, user) -> None:
        if user and user.id not in ANON:
            self.s.meet(user.id, user.first_name)

    async def pop(self, call: CallbackQuery, text: str, alert: bool = False) -> None:
        try:
            await call.answer(text[:200] or None, show_alert=alert)
        except TelegramAPIError:
            pass  # нажатие старше срока ответа, само действие уже выполнено

    async def press(self, call: CallbackQuery, what: str, *a: str) -> str | None:
        s, user, msg, now = self.s, call.from_user.id, call.message, self.clock()
        chat, private = msg.chat.id, msg.chat.type == "private"
        # меню
        if what == "new":
            bet = s.draft(None if private else chat, user, now, thread=THREAD.get())
            await self.ask(chat, user, bet["id"], "topic")
            return None
        if what == "list":
            return await self.listing(chat, private)
        if what == "top":
            return await self.table(chat, private)
        if what == "help":
            return await self.help(chat, private)
        if what in ("zones", "zone", "rare"):
            await self.guard(call)
            if what == "zones":
                marks = [(name, f"zone:{i}") for i, (name, _) in enumerate(c.ZONES)]
                await self.edit(msg, "Выберите город с вашим временем", kb(*[marks[i:i + 2] for i in range(0, len(marks), 2)]))
                return None
            s.set_chat(chat, **({"tz": c.ZONES[int(a[0])][1]} if what == "zone" else {"rare": 1 - s.chat(chat)["rare"]}))
            await self.edit(msg, *self.settings_view(chat))
            return "Готово"
        if what == "hush":  # кнопка под самим напоминанием: гасить может любой
            s.set_chat(chat, rare=0)
            await self.buttons(chat, msg.message_id)
            return "Больше не напоминаю. Вернуть можно в /settings"
        if what == "wipe":
            if not private:
                raise Refuse("Удаление только в личке")
            places = s.forget(user, now)
            await self.edit(msg, "Готово, ваших данных у меня больше нет")
            for place in dict.fromkeys(places):
                await self.say(place, "Участник удалил свои данные, его спор закрыт без итога")
            return None

        bid = int(a[0])
        bet = s.bet(bid)
        if bet["chat"] and bet["chat"] != chat:
            raise Refuse("Этот спор живёт в другом чате")
        if not bet["chat"] and not s.role(bet, user) and not (what == "accept" and a[1:] == (bet["token"],)):
            raise Refuse("Этот спор не ваш")  # номер спора можно подделать, ссылку с ключом нет
        # черновик
        if what in ("draft", "duepage", "stakepage", "due", "stake", "flip", "remind", "ask", "drop", "go"):
            bet = s.own_draft(bid, user)
            s.drop_prompt(chat, user)
            page = {"duepage": "due", "stakepage": "stake"}.get(what, "")
            if what == "due":
                word = ["через неделю", "через месяц", "через полгода", "к лету", f"до конца {a[2]} года"][int(a[1])]
                try:
                    s.set(bid, due=s.stamp(chat, dates.parse(word, s.now_in(chat, now), True)))
                except dates.DateError as error:
                    raise Refuse(str(error)) from None
            elif what == "stake":
                s.set(bid, stake=c.STAKES[int(a[1])] if int(a[1]) >= 0 else "")
            elif what == "flip":
                s.set(bid, author_yes=1 - bet["author_yes"])
            elif what == "remind":
                order = list(REMIND)
                s.set(bid, remind=order[(order.index(bet["remind"]) + 1) % len(order)])
            elif what == "ask":
                if a[1] not in ("due", "stake"):
                    raise Refuse("Кнопка устарела")
                await self.ask(chat, user, bid, a[1])
                return None
            elif what == "drop":
                s.erase(bid)
                await self.edit(msg, "Спор отменён")
                return None
            elif what == "go":
                bet = s.publish(bid, user, now)
                await self.edit(msg, f"Условия зафиксированы: {self.topic(bet)}")
                await self.show_open(bet)
                return None
            await self.edit(msg, *self.draft_view(s.bet(bid), page))
            return None
        # спор
        if what == "accept":
            bet = s.accept(bid, user, now)
            await self.edit(msg, f"Соперник найден\n\n{self.topic(bet)}\n\n{self.sides(bet)}")
            return "Забились!"
        if what == "decline":
            s.decline(bid, user)
            await self.edit(msg, "Вызов отклонён, спора не будет")
            return None
        if what == "take":
            s.take(bid, user, a[1] if a[1] in ("a", "r") else "a", now)
            await self.buttons(chat, msg.message_id, self.take_buttons(bet))
            return "Записал вашу сторону"
        if what == "ans":
            got = s.answer(bid, user, a[1] if a[1] in ("a", "r", "draw") else "draw", now)
            if got == "done":
                await self.buttons(chat, msg.message_id)
                if private:
                    return "Ответы сошлись"
            elif got == "wait" and s.bet(bid)["status"] == "asking" and not private:
                await self.edit(msg, *self.ask_view(s.bet(bid)))
            elif got == "clash":
                other = bet["rival"] if user == bet["author"] else bet["author"]
                if private:
                    await self.say(other, f"По спору {self.topic(bet)} ответы не сошлись. Обсудите и поменяйте ответ, согласитесь на ничью или перенесите срок",
                                   self.ask_view(bet)[1])
                return "Ответы не сошлись. Можно поменять ответ, признать ничью или перенести"
            return {"wait": "Записал. Жду второго, ответ можно поменять", "vote": "Не сошлись. Пусть решает чат", "done": "Ответы сошлись"}[got]
        if what == "vote":
            s.vote(bid, user, a[1] if a[1] in ("a", "r") else "a")
            await self.edit(msg, *self.vote_view(bet))
            return "Голос учтён, его можно поменять"
        if what == "move":
            s.party(bet, user)
            if bet["status"] not in ("active", "asking", "voting"):
                raise Refuse("Этот спор уже не перенести")
            await self.say(chat, f"{self.name(user)}, на сколько перенести? Понадобится согласие соперника",
                           kb([("На неделю", f"shift:{bid}:7"), ("На месяц", f"shift:{bid}:30")], [("✍️ Своя дата", f"shift:{bid}:0")]))
            return None
        if what == "shift":
            s.party(bet, user)
            days = int(a[1])
            if not days:
                await self.ask(chat, user, bid, "offer")
                return None
            zone = bet["chat"] or bet["author"]
            base = datetime.fromtimestamp(max(now, bet["due"]), s.tz(bet)).replace(tzinfo=None, hour=12, minute=0, second=0, microsecond=0)
            await self.show_offer(s.offer(bid, user, s.stamp(zone, base + timedelta(days=days)), now))
            await self.buttons(chat, msg.message_id)
            return None
        if what == "offer":
            yes = a[1] == "1"
            bet = s.settle_offer(bid, user, yes, int(a[2]), now)
            await self.buttons(chat, msg.message_id)
            for dest in s.dests(bet):
                await self.say(dest, f"Срок перенесён: {self.topic(bet)}\nВернусь {self.due(bet)}" if yes else f"Перенос не согласован, спор {self.topic(bet)} остаётся как есть")
            return None
        if what == "show":
            await self.show(chat, bet, user)
            return None
        if what == "leave":
            role = s.role(bet, user)
            if role and bet["status"] not in ("draft", "open") and len(a) < 2:
                await self.say(chat, f"{self.name(user)}, точно выйти? Спор {self.topic(bet)} закроется без победителя для обоих",
                               kb([("Да, выйти", f"leave:{bid}:yes")]))
                return None
            got = s.leave(bid, user, now)
            if got == "open":
                await self.edit(msg, "Вызов убран")
                if bet["chat"] and bet["message"] != msg.message_id:
                    await self.buttons(chat, bet["message"])
            elif got == "closed":
                await self.buttons(chat, msg.message_id)
            else:
                await self.buttons(chat, bet["message"], self.take_buttons(bet))
            return "Вы вышли" if got != "open" else None
        if what == "kept":
            s.party(bet, user)
            await self.edit(msg, f"Уговор выполнен: {self.name(bet['rival'] if bet['winner'] == 'a' else bet['author'])} держит слово")
            return None
        raise Refuse("Кнопка устарела")

    # то, что бот пишет сам
    async def send_event(self, dest: int, bet, kind: str) -> None:
        b = bet["id"]
        if kind == "expired":
            text = f"За неделю никто не принял вызов: {self.topic(bet)}. Убираю его"
            if not bet["chat"]:
                await self.say(dest, text, wait=False)
            else:
                await self.buttons(dest, bet["message"])
            self.s.erase(b)
        elif kind == "receipt":
            await self.started(dest, bet)
        elif kind in ("ask", "ask2"):
            await self.say(dest, *self.ask_view(bet, kind == "ask2"), wait=False)
            if kind == "ask" and bet["chat"]:
                await self.buttons(dest, bet["message"])
        elif kind == "vote":
            await self.say(dest, *self.vote_view(bet), wait=False)
        elif kind == "result":
            await self.result(dest, bet, wait=False)
        elif kind == "penalty":
            loser = bet["rival"] if bet["winner"] == "a" else bet["author"]
            await self.say(dest, f"{self.name(loser, True)}, напоминаю про уговор: {esc(bet['stake'])}\n{self.topic(bet)}\n\nБольше напоминать не буду",
                           kb([("Уже сделано", f"kept:{b}")]), wait=False)
        elif kind == "half":
            await self.say(dest, f"<b>Половина срока позади</b>\n\n{self.topic(bet)}\n{self.sides(bet)}\nВскрываем {self.due(bet)}",
                           kb([("Не присылать такое", "hush")]), wait=False)
        elif kind == "year":
            end = {"a": f"Правота была за {esc(self.s.name(bet['author']))}", "r": f"Правота была за {esc(self.s.name(bet['rival']))}", "draw": "Вышла ничья"}
            await self.say(dest, f"<b>Год назад вы забились</b>\n\n{self.topic(bet)}\n{end.get(bet['winner'], 'Спор ещё идёт, вскрываем ' + self.due(bet))}",
                           kb([("Забиться снова", "new")], [("Не присылать такое", "hush")]), wait=False)

    async def tick(self) -> None:
        async with self.lock:
            now = self.clock()
            for event in self.s.due_events(now):
                kind = self.s.claim(event, now)
                if not kind:
                    continue
                try:
                    THREAD.set(self.s.bet(event["bet"])["thread"])
                    await self.send_event(event["dest"], self.s.bet(event["bet"]), kind)
                except TelegramRetryAfter as error:
                    self.s.again(event, now + error.retry_after + 1)
                except TelegramNetworkError as error:
                    if not_sent(error):
                        self.s.again(event, now + 60)
                    else:
                        log.warning("Неясно, дошло ли сообщение: повторно не шлю")
                except Refuse:
                    pass

    async def clockwork(self) -> None:
        cleaned = 0.0
        while True:
            try:
                await self.tick()
                if self.clock() - cleaned > 3600:
                    cleaned = self.clock()
                    self.s.clean(cleaned)
            except Exception as error:
                log.error("Сбой таймера: %s", type(error).__name__, exc_info=self.safe_trace(error))
            await asyncio.sleep(4)

    async def main(self) -> None:
        me = await self.bot.get_me()
        self.username = me.username
        if me.can_read_all_group_messages:
            raise SystemExit("У бота выключен privacy mode, а он обещает не читать переписку. BotFather: /setprivacy, Enable")
        menu = [BotCommand(command="spor", description="Новый спор"), BotCommand(command="spory", description="Открытые споры"),
                BotCommand(command="top", description="Кто чаще прав"), BotCommand(command="settings", description="Часовой пояс и напоминания"),
                BotCommand(command="help", description="Как это работает")]
        await self.bot.set_my_commands(menu, scope=BotCommandScopeAllGroupChats())
        await self.bot.set_my_commands(menu + [BotCommand(command="delete", description="Удалить мои данные")], scope=BotCommandScopeAllPrivateChats())
        task = asyncio.create_task(self.clockwork())
        log.info("Бот @%s запущен", self.username)
        try:
            await self.dp.start_polling(self.bot, allowed_updates=["message", "callback_query", "my_chat_member"])
        finally:
            task.cancel()


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=[
        RotatingFileHandler(config.ROOT / "bot.log", maxBytes=5_000_000, backupCount=2, encoding="utf-8")])
    if not config.BOT_TOKEN:
        raise SystemExit("Нет BOT_TOKEN в zabilis-bot\\.env")
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    asyncio.run(App(bot, Spor(config.ROOT / "zabilis.db"), config.AD).main())


if __name__ == "__main__":
    run()
