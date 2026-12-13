# Таро-Гид — бот + админка

MVP Telegram-бота: aiogram 3 (бот), FastAPI (админка), PostgreSQL + Redis,
планировщик уведомлений, ручная активация подписок, Таро-расклады,
гороскопы (API Aztro + internal fallback).

## Быстрый старт (Docker)

1) Скопируйте `.env.example` в `.env` и задайте переменные:

```bash
cp .env.example .env
```

Обязательно укажите:

- `BOT_TOKEN` — токен Telegram-бота
- `ADMIN_PANEL_TOKEN` — сильный секрет админки (≥16 символов, не `changeme`)
- `ADMIN_IDS` — Telegram ID админов через запятую (опционально для бота)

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

## Структура

- `app/bot` — aiogram-бот, хендлеры и клавиатуры
- `app/admin` — FastAPI-админка (Jinja + CSRF)
- `app/domain` — модели, сервисы, загрузчик seeds
- `app/infra` — БД / Redis
- `app/jobs` — планировщик уведомлений
- `seeds` — JSON/CSV контент и шаблоны

## Контент

В комплекте полные наборы карт и совместимости в `seeds/*.json` (компактная схема
`upright`/`reversed` автоматически мапится на поля модели).
Шаблоны CSV: `seeds/templates/`.

Загрузка:

- кнопка «Загрузить defaults» в админке
- upload JSON/CSV в админке
- `SEED_ON_STARTUP=true`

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
