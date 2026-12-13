# Таро-Гид — бот + админка

MVP Telegram-бота: aiogram 3 (бот), FastAPI (админка), PostgreSQL + Redis,
планировщик уведомлений, ручная активация подписок, Таро-расклады,
гороскопы (AstroWay RU + FreeHoroscopeAPI fallback + локальный контент, кэш Redis/Postgres).

## Быстрый старт (Docker)

1) Скопируйте `.env.example` в `.env` и задайте переменные:

```bash
cp .env.example .env
```

Обязательно укажите:

- `BOT_TOKEN` — токен Telegram-бота
- `ADMIN_PANEL_TOKEN` — сильный секрет админки (≥16 символов, не `changeme`)
- `ADMIN_IDS` — Telegram ID админов через запятую: команда `/admin` и кнопка «🛠 Админ» в меню только для них

Для локального запуска без Docker в `DATABASE_URL` / `REDIS_URL` используйте `localhost`.

2) Поднимите инфраструктуру:

```bash
docker compose up --build
```

Сервисы: `db`, `redis`, `app-bot`, `app-admin`, `app-jobs`.

Порты Postgres/Redis **не** публикуются на хост (только внутренняя сеть compose).
Админка: http://localhost:8000

3) Загрузите контент в админке (раздел «Контент») или включите `SEED_ON_STARTUP=true`.

4) В Telegram отправьте боту `/start`.

## Гороскопы

- Основной API: [AstroWay](https://api.astroway.info/en/free/horoscope/) (`lang=ru`, daily/weekly/monthly, без ключа)
- Запасной API: FreeHoroscopeAPI (EN), затем локальные русские шаблоны по знаку
- Кэш: Redis (TTL по периоду) + таблица `horoscopes_cache` в Postgres
- Рассылка: раз в минуту проверяет локальное время пользователя (TZ + час из профиля); дневной каждый день, недельный по понедельникам, месячный 1-го числа
- UX: после регистрации — «Включить уведомления»; кнопка «🔔 Уведомления» в меню и `/notifications` (типы, время, пояс, текущий статус)

## Админ-статистика

В боте: `/admin` или кнопка «🛠 Админ» (видны только ID из `ADMIN_IDS`) — сводка по пользователям,
активности, знакам, подпискам/триалу, использованию функций и открытым тикетам «Оплатил».

В веб-админке те же цифры на `/dashboard` (вход по `ADMIN_PANEL_TOKEN`).

Учёт использования: таблица `events` (лёгкий лог раскладов/гороскопов/совместимости) +
колонка `users.last_active_at`. Схема дополняется аддитивно при старте (`create_all` +
`IF NOT EXISTS`), без поломки существующей БД.

## Структура

- `app/bot` — aiogram-бот, хендлеры и клавиатуры
- `app/admin` — FastAPI-админка (Jinja + CSRF)
- `app/domain` — модели, сервисы (в т.ч. stats/events), загрузчик seeds
- `app/infra` — БД / Redis
- `app/jobs` — планировщик уведомлений
- `seeds` — JSON/CSV контент и шаблоны
- `tests` — pytest (моки + опциональный live smoke `RUN_LIVE_HOROSCOPE_API=1`)

## Контент

В комплекте полные наборы карт и совместимости в `seeds/*.json` (компактная схема
`upright`/`reversed` автоматически мапится на поля модели).
Шаблоны CSV: `seeds/templates/`.

Загрузка:

- кнопка «Загрузить defaults» в админке
- upload JSON/CSV в админке
- `SEED_ON_STARTUP=true`

## Изображения

Файлы лежат в `app/static/` (~3 МБ суммарно, JPEG):

| Путь | Содержание |
|---|---|
| `app/static/tarot/01.jpg` … `78.jpg` | 78 карт Rider–Waite–Smith |
| `app/static/zodiac/{aries…pisces}.jpg` | 12 знаков зодиака |
| `app/static/banners/start.jpg` | обложка для `/start` |

- **Карты:** колода Rider–Waite–Smith (1909), скачана с [Wikimedia Commons](https://commons.wikimedia.org/wiki/Category:Rider-Waite_tarot_deck), лицензия **Public Domain**. Подробности: `app/static/ASSETS_LICENSE.md`.
- **Знаки и баннер:** сгенерированы скриптом `scripts/fetch_assets.py` (CC0).
- В seeds поле `image_url` (например `tarot/01.jpg`) привязывает карту к файлу; при отсутствии поля путь выводится из `id`.
- Бот шлёт картинки через `FSInputFile` / повёрнутый JPEG для перевёрнутых карт; `file_id` кэшируется в Redis. Если файла нет или отправка упала — остаётся текстовый ответ.
- В админке на дашборде есть превью ассетов (`/assets/...`).
- Повторная загрузка/оптимизация: `python scripts/fetch_assets.py`

## Локально без Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=.
cp .env.example .env   # поправьте URL на localhost
uvicorn app.admin.main:app --host 127.0.0.1 --port 8000
python -m app.bot.main
python -m app.jobs.scheduler
```

## Лицензия

MIT
