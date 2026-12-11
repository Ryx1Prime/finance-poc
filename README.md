# Мои финансы: прототип личного кабинета

Учебный proof of concept: внешняя авторизация (Keycloak, OpenID Connect), отдельный сервис данных
(учебный Bank API), кеширование (Redis) и разделение данных между пользователями.
Все данные вымышленные.

## Как это работает

```
Браузер ──► Сайт (FastAPI, :8000) ──► Bank API (FastAPI, :8001) ──► PostgreSQL
              │       │
              │       └──► Redis (сессии и кеш)
              └──► Keycloak (:8080): вход, токены, согласие на права
```

- Вход: Authorization Code Flow с PKCE. Пароль вводится только в Keycloak.
- Токены хранятся на сервере в Redis, браузер получает только номер сессии.
- Bank API проверяет подпись, срок, издателя, аудиторию и права (scopes) токена и отдаёт
  только данные его владельца.
- Сводки за месяц кешируются в Redis на 2 минуты (ключ содержит идентификатор пользователя).

## Требования

Docker (с Compose), [uv](https://docs.astral.sh/uv/), git, make.

## Запуск с нуля

```bash
git clone https://github.com/Ryx1Prime/finance-poc && cd finance-poc

# 1. Секреты
cp .env.example .env
for k in POSTGRES_PASSWORD KEYCLOAK_ADMIN_PASSWORD FINANCE_WEB_SECRET WEB_SESSION_SECRET; do
  sed -i "s/^$k=.*/$k=$(openssl rand -hex 16)/" .env
done
sed -i "s/^TEST_USER_PASSWORD=.*/TEST_USER_PASSWORD=$(openssl rand -hex 6)Aa1/" .env

# 2. Имя keycloak должно указывать на локальный компьютер
echo "127.0.0.1 keycloak" | sudo tee -a /etc/hosts

# 3. Настройки Keycloak и инфраструктура
python3 scripts/build_realm.py
make up

# 4. База банка и тестовые данные
cd bank_api
uv sync
uv run alembic upgrade head
uv run python ../scripts/seed_bank.py
```

Дальше два терминала:

```bash
cd bank_api && uv run uvicorn app.main:app --port 8001
cd web && uv sync && uv run uvicorn app.main:app --port 8000
```

Откройте http://localhost:8000 (именно `localhost`). Пользователи: alice, bob, carol, dave, erin,
frank, grace, heidi, ivan, judy. Пароль у всех: значение `TEST_USER_PASSWORD` из `.env`.

## Тесты и замеры

```bash
cd bank_api && uv run pytest -v     # 10 тестов: токены, права, изоляция данных
cd web && uv run pytest -v          # 20 тестов: вход, сессии, страница, кеш
```

Замер времени с кешем и без: инструкция в начале `scripts/measure_cache.py`.

## Структура

| Папка | Что внутри |
|---|---|
| `keycloak/` | `realm-export.json`: клиент, права, экран согласия (пользователи добавляются скриптом) |
| `bank_api/` | Bank API: модели, миграции, проверка токена, эндпоинты, тесты |
| `web/` | сайт: вход, сессии, страница, кеш, тесты |
| `scripts/` | генератор realm с 10 пользователями, генератор данных банка, замер кеша |

## Ограничения прототипа

Keycloak работает в режиме разработки (http), у Redis нет пароля, сайт и банк запускаются вне
контейнеров, токен не обновляется в фоне (при истечении выполняется повторный вход). В
промышленной системе нужны HTTPS, отдельная база для Keycloak, секреты в защищённом хранилище,
ограничение частоты запросов и CSRF-защита форм.