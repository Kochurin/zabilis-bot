# Забились

«До лета ты не бросишь курить». Запишите спор с другом, а в назначенный срок выясните, кто был прав. Победителю грамота. Без денег.

**[Попробовать в браузере](https://kochurin.github.io/zabilis-bot/)** · **[Открыть бота в Telegram](https://t.me/zabilis_spor_bot?start=github)**

[![Реклама: SkyrimVPN, 3 дня бесплатно в Telegram](docs/vpn.png)](https://t.me/SkyrimVPN_bot?start=zabilis)

![Расписка о споре и грамота победителю](docs/screen.png)

## Что здесь есть

**Страница** работает без бота и без регистрации. Пишете спор, срок словами («к лету», «через месяц») и шуточное условие, получаете расписку картинкой и ссылку. Друг открывает ссылку и жмёт «Забились». В срок отмечаете правого и получаете грамоту. Всё хранится в самой ссылке и в браузере, сервера нет.

**Telegram-бот** [@zabilis_spor_bot](https://t.me/zabilis_spor_bot) делает то же в чате и сам возвращается в срок:

- спор начинается командой `/spor` или ответом на сообщение, в личке отправляется другу по ссылке;
- остальные занимают стороны, пока не прошла половина срока;
- в срок бот спрашивает спорщиков; не сошлись, голосует чат; можно перенести или признать ничью;
- одно напоминание проигравшему, таблица «кто чаще прав», годовщина спора;
- деньги, криптовалюта, подарки, опасные и унизительные условия не принимаются;
- работает с включённым privacy mode и переписку не читает; `/delete` стирает данные.

## Запуск бота

```
pip install -r requirements.txt
copy .env.example .env      # вписать BOT_TOKEN от @BotFather
python bot.py               # или start.vbs, чтобы без окна
```

Privacy mode не выключайте: бот не запустится без него.

## Страница и проверки

```
pip install -r requirements.txt fonttools brotli pytest
python -m pytest -q tests           # даты, правила, перезапуск, проход бота с поддельным Telegram
node tests/dates.test.js            # те же даты и отказы в JavaScript
python tools/compare.py             # бот и страница называют одну дату
python tools/build.py               # собрать dist/
python -m http.server --directory dist 8806
```

Кнопка на бота появляется на странице после того, как в настройках репозитория задана переменная `BOT_USERNAME` (Settings → Variables → Actions) и заново запущена сборка. `AD=0` там же или в `.env` убирает всю рекламу.

## Лицензии

Код: [MIT](LICENSE). Шрифты [Caveat](https://github.com/googlefonts/caveat), [Golos Text](https://github.com/googlefonts/golos-text), Yeseva One: SIL OFL 1.1.

---

Реклама: проект сделали в [SkyrimVPN, 3 дня бесплатно в Telegram](https://t.me/SkyrimVPN_bot?start=zabilis)
