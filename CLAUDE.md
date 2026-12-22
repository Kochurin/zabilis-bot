# Забились: бот и страница для споров друзей без денег

Репозиторий `Kochurin/zabilis-bot` (публичный), страница https://kochurin.github.io/zabilis-bot/
Общие правила семи проектов: `..\sem-proektov\ОБЩЕЕ.md`. Факты про SkyrimVPN: `..\ads\SKYRIMVPN.md`. План запуска: `zapusk\ПЛАН.md` (в git не входит)

## Решения
- Никаких денег, крипты, подарков как ставок; опасное и унизительное не принимаем. Списки отказов одни на бота и страницу: `rules.json`
- Privacy mode включён, бот с выключенным не стартует. Бота не делать администратором
- Срок всегда показывается точной датой на подтверждении. Пояс чата, по умолчанию Москва
- Реклама хорошо видна везде (владелец, 22.12): /start, /help, меню, итог; в группе строкой под итогом, без отдельных сообщений; плашка на картинках; на странице блоки сверху, у результата и внизу. Выключатель `AD=0`
- Метка VPN `zabilis`, порт просмотра 8806

## Как устроено
- `spor.py`: спор и база `zabilis.db`, без Telegram. Всё, что бот пишет сам, лежит в `events`; событие помечается до отправки (повторов нет). Вопрос в срок имеет запасной повтор через 2 дня
- `bot.py`: aiogram; `dates.py`: сроки словами; `card.py`: картинки Pillow; `content.py`: тексты
- `site/`: страница. `dates.js` и `cards.js` повторяют `dates.py` и `card.py`: менять парой, затем `python tools/compare.py`
- Данные страницы живут после `#` в ссылке, на сервер не уходят. Их мог собрать кто угодно: вывод только через `textContent`, проверка теми же правилами
- Выкладка: `.github/workflows/pages.yml`, push в `main`

## Запуск и проверка
Бот @zabilis_spor_bot заведён 22.12, владелец в BotFather: аккаунт Arianna Baker из TG Hub. Токен в `.env`, запуск `start.vbs`, журнал `bot.log`. Управление: `..\work\bots.ps1 restart zabilis-bot` (входит в `all`, keepalive поднимает сам). Не запускать `python bot.py` руками поверх: будет Conflict. Группа в живом Telegram не проверена.
`python -m pytest -q tests`, `node tests/dates.test.js`, `python tools/compare.py`, `python tools/build.py`

## Скиллы проекта
`tg-bot-ops` (работа бота), `tg-capability-map` (что бот может), `tg-poisk` (название и поиск), `bot-release-check` (перед выпуском), `humanizer-ru` (тексты), `ui-ux-pro-max` (страница)

## graphify
Есть `graphify-out/graph.json`: вопросы по коду сначала через `graphify query`, после правок `graphify update .`
