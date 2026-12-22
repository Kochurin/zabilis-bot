"""Тексты, готовые условия и отказы. Списки отказов общие со страницей: rules.json."""
from __future__ import annotations

import json
import re

import config
from dates import norm

RULES = json.loads((config.ROOT / "rules.json").read_text(encoding="utf-8"))
AD_URL = "https://t.me/SkyrimVPN_bot?start=zabilis"
SITE = "https://kochurin.github.io/zabilis-bot/"

STAKES = ["печёт блины на всех", "поёт в голосовом один куплет", "неделю ходит со смешной аватаркой",
          "пишет победителю оду из 8 строк", "месяц первым моет посуду", "говорит в чате «ты был прав» и не спорит"]
HONOR = "просто признаёт, что был неправ"

ZONES = [("Калининград", "Europe/Kaliningrad"), ("Москва", "Europe/Moscow"), ("Минск", "Europe/Minsk"), ("Киев", "Europe/Kyiv"),
         ("Самара", "Europe/Samara"), ("Екатеринбург", "Asia/Yekaterinburg"), ("Алматы", "Asia/Almaty"), ("Омск", "Asia/Omsk"),
         ("Красноярск", "Asia/Krasnoyarsk"), ("Иркутск", "Asia/Irkutsk"), ("Якутск", "Asia/Yakutsk"),
         ("Владивосток", "Asia/Vladivostok"), ("Магадан", "Asia/Magadan"), ("Камчатка", "Asia/Kamchatka"),
         ("Тбилиси", "Asia/Tbilisi"), ("Ереван", "Asia/Yerevan"), ("Берлин", "Europe/Berlin"), ("Лондон", "Europe/London")]
CITY = {zone: name for name, zone in ZONES}

PRIVACY = ("Переписку в группах не читаю: Telegram показывает мне только команды, ответы на мои сообщения и нажатия кнопок. "
           "Поэтому не делайте меня администратором, тогда он начнёт присылать всё подряд")

HELP = ("<b>Как спорить</b>\n"
        "В группе: <code>/spor до лета Ваня не бросит курить</code>. Или ответьте командой /spor на сообщение, с которым не согласны\n"
        "В личке: напишите /spor и отправьте ссылку другу\n\n"
        "Срок пишите обычными словами: «через месяц», «до 1 июня», «к лету». Перед стартом я покажу точную дату. "
        "Спор начинается, когда второй нажал «Забились». Когда срок выйдет, я вернусь и спрошу, кто прав\n\n"
        "<b>Команды</b>\n/spor новый спор\n/spory открытые споры и выход из них\n/top кто чаще прав\n"
        "/settings часовой пояс и напоминания\n/delete удалить мои данные\n\n"
        "<b>Правила</b>\nНа деньги, криптовалюту и подарки не спорим. Опасные и унизительные условия не принимаю\n\n"
        "<b>Что я храню</b>\nСпор, имена и номера аккаунтов участников, их ответы. " + PRIVACY)
AD_BLOCK = (f'\n\n<blockquote><b><a href="{AD_URL}">SkyrimVPN</a></b>\nЭтот бот сделали в SkyrimVPN. Попробовать можно 3 дня бесплатно в Telegram: '
            '@SkyrimVPN_bot\nРеклама</blockquote>')
AD_SIGN = f'\n\nРеклама: <a href="{AD_URL}">SkyrimVPN, 3 дня бесплатно в Telegram</a>'
AD_BUTTON = ("🐉 SkyrimVPN: 3 дня бесплатно (реклама)", AD_URL)

HELLO_GROUP = ("Записываю споры и возвращаюсь в срок, чтобы спросить, кто был прав\n\n"
               "Начать: <code>/spor до лета Ваня не бросит курить</code>\nИли ответьте /spor на сообщение, с которым не согласны\n\n" + PRIVACY)
HELLO = ("<b>Забились</b>\nЗапишу ваш спор с другом, а в назначенный день вернусь и спрошу, кто был прав. Победителю грамота\n\n"
         "Напишите прямо сюда, о чём спорите. Например: <i>до лета Ваня не бросит курить</i>")


def refuse(text: str, field: str) -> str | None:
    """Причина отказа словами или None. field: topic либо stake."""
    t = norm(text)
    for rule in RULES.values():
        if any(re.search(p, t) for p in rule[field]):
            return rule["text"]
    return None
