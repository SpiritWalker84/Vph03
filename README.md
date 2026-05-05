# Мини-CRM и интеграция Google (VPh03)

## О проекте

**Что делает.** Учёт **клиентов**, **сделок** и **задач** с REST API на **FastAPI** и SQLite (`data/crm.db`). Веб-интерфейс на **Flask** ходит в API по HTTP (`CRM_API_BASE_URL`). Выгрузка отчётов в **новую Google Таблицу**: книгу создаёт **OAuth** (личный аккаунт, Drive API), лист заполняет **сервисный аккаунт** (Sheets API); доступ роботу выдаётся автоматически после создания файла. Общие клиенты **`GoogleDrive`**, **`GoogleDriveClient`**, **`GoogleSheetsTableClient`** и CLI лежат в пакете **`google_integration/`**.

**Как запускать.** Из корня: `cp .env.example .env` (при необходимости заполнить секреты и OAuth — см. ниже), затем `docker compose up -d --build`. Проверка: API **`http://127.0.0.1:${CRM_API_PORT:-8000}`** (Swagger: `/docs`), UI **`http://127.0.0.1:${CRM_WEB_PORT:-5000}`**. Остановка: `docker compose down`.

Исходящие запросы к **Google** идут по **HTTPS**. Страницы CRM отдаются по **HTTP**; **TLS** на стороне приложения не поднимается — при необходимости задаёт **обратный прокси** или ingress.

**Ограничения:** сводка на главной странице UI считает до **500** записей на тип сущности; при смешении валют в сделках итоги по суммам в отчёте даются **по валютам отдельно**. Автотесты в репозитории не настроены.

Код и документирование по духу согласованы с конвенциями [Guide](https://github.com/SpiritWalker84/Guide) (`docs/conventions/`).

## Стек технологий

- Python **3.12** (Docker: `python:3.12-slim`; локально — версия из образа / 3.10+ при совместимости зависимостей)
- **API:** FastAPI, Pydantic v2, Uvicorn, **SQLite**
- **UI:** Flask **3.x**, HTTP-клиент **httpx**
- **Google:** `google-api-python-client`, `google-auth`, `google-auth-oauthlib`
- **Конфигурация:** `python-dotenv` (локально; в Compose переменные из `env_file`)

## Структура репозитория

| Путь | Назначение |
|------|------------|
| `backend/` | FastAPI: `main.py`, роутеры `/api/clients`, `/api/deals`, `/api/tasks`; CRUD, схемы, БД |
| `backend/seed_demo.py` | Засев демонстрационных данных (`python -m backend.seed_demo`, опция `--fresh`) |
| `web_crm/` | Flask: `app.py`, шаблоны, вызов API, публикация отчётов (`report_publish.py`) |
| `google_integration/` | Drive/Sheets клиенты и CLI (`google_drive_crud`, `google_sheets_crud`) |
| `data/` | SQLite (`*.db`), при необходимости ключи Google и `crm_google_settings.json` (не коммитить секреты) |
| `Dockerfile`, `docker-compose.yml` | Сервисы `api` и `web`, том `./data` |
| `requirements.txt` | Зависимости |
| `.env.example` | Шаблон переменных окружения |
| `Makefile` | Опционально: `make venv`, `make install`, `make oauth-export-refresh-token` |

## Запуск

### Docker Compose (основной способ)

Из корня репозитория:

```bash
cp .env.example .env
# При необходимости: FLASK_SECRET_KEY, GOOGLE_* для отчётов (см. раздел «Конфигурация»)

docker compose up -d --build
```

- API: `http://127.0.0.1:8000/` (если не переопределён `CRM_API_PORT`), документация OpenAPI: `/docs`.
- Интерфейс CRM: `http://127.0.0.1:5000/` (порт хоста задаётся `CRM_WEB_PORT`).

Логи: `docker compose logs -f`. Остановка: `docker compose down`.

Каталог **`./data`** монтируется в **`api`** и **`web`** как **`/app/data`**: одна база SQLite и файлы настроек Google не теряются при пересборке. Если контейнеры создавали файлы от root и на хосте не удаётся писать в `data/`, выполните на хосте `sudo chown -R "$USER:$USER" data/`.

### Локально (без Docker)

Нужен установленный Python и зависимости из `requirements.txt`.

```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

В одном терминале — API:

```bash
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

В другом — UI (адрес API должен совпадать с `CRM_API_BASE_URL` в `.env`):

```bash
export CRM_API_BASE_URL=http://127.0.0.1:8000
flask --app web_crm.app:create_app run --host 127.0.0.1 --port 5000
```

### Засев демо-данных

Docker (рекомендуется при работе через Compose — та же БД):

```bash
docker compose exec api python -m backend.seed_demo
docker compose exec api python -m backend.seed_demo --fresh
```

Локально:

```bash
.venv/bin/python -m backend.seed_demo
.venv/bin/python -m backend.seed_demo --fresh
```

Опции: `--clients`, `--max-deals-per-client`, `--orphan-deals`, `--tasks`, `--seed`. **`--fresh`** — предварительно очистить клиентов, сделки и задачи.

## Конфигурация

Полный перечень комментариев — в **`.env.example`**. Ниже — типичные переменные для Compose и локального UI.

| Переменная | Обязательность | Описание |
|------------|----------------|----------|
| `CRM_DATABASE_PATH` | для локального API без Docker | Путь к SQLite (в образе API переопределяется на `/app/data/crm.db`) |
| `CRM_API_PORT` | нет | Порт API на хосте (по умолчанию `8000`) |
| `CRM_WEB_PORT` | нет | Порт Flask UI на хосте (по умолчанию `5000`) |
| `CRM_API_BASE_URL` | да для локального Flask | Базовый URL FastAPI без завершального `/` (в Compose для `web` задан `http://api:8000`) |
| `FLASK_SECRET_KEY` | желательно в проде | Секрет сессии Flask |
| `GOOGLE_OAUTH_CLIENT_SECRET_JSON` | для отчётов из UI в Docker | Путь к JSON OAuth-клиента (часто `data/client_secret….json`) |
| `GOOGLE_OAUTH_TOKEN_PICKLE` | альтернатива refresh | Путь к `token.pickle` после локального входа |
| `GOOGLE_OAUTH_REFRESH_TOKEN` | альтернатива pickle | Refresh-токен (удобно для контейнера без браузера) |
| `GOOGLE_APPLICATION_CREDENTIALS` | локально при CLI Sheets | Путь к JSON сервисного аккаунта |
| `GOOGLE_SPREADSHEET_ID` | для CLI `google_sheets_crud` | ID таблицы из URL (проверка чтения без UI) |

Остальные ключи (в т.ч. устаревшие или вспомогательные для других сценариев развёртывания) см. в **`.env.example`**.

Пути к ключам и настройки формы **`/settings/google`** сохраняются в **`data/crm_google_settings.json`** (файл не коммитить). Секреты не коммитьте: [environment-and-secrets](https://github.com/SpiritWalker84/Guide/blob/main/docs/conventions/environment-and-secrets.md).

**OAuth без браузера в контейнере:** один раз выполните локально вход (см. CLI ниже), положите **`data/token.pickle`** на том `./data`, либо задайте **`GOOGLE_OAUTH_REFRESH_TOKEN`** в `.env` и перезапустите `web`. Переменные из оболочки хоста в контейнер не попадают — нужен **`env_file: .env`** в Compose.

## Веб-интерфейс (кратко)

- **`/`** — панель со сводкой (цифры запрашиваются у API).
- **`/clients`**, **`/deals`**, **`/tasks`** — списки, фильтры, создание и правка.
- **`/settings/google`** — пути к JSON OAuth и сервисного аккаунта, `token.pickle`, опционально ID папки Drive для новых книг.
- Кнопки **«Отчёт»** на списках — создание новой таблицы через OAuth и заполнение через сервисный аккаунт.

## Google: CLI из корня репозитория

Запускайте из виртуального окружения с установленными зависимостями. Имя модуля указывайте **одной строкой**: `google_integration.google_drive_crud`.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # один раз

# после локального входа — вывести строку для GOOGLE_OAUTH_REFRESH_TOKEN:
.venv/bin/python -m google_integration.google_drive_crud oauth-export-refresh-token

# создать тестовую таблицу от имени пользователя (откроется браузер):
.venv/bin/python -m google_integration.google_drive_crud oauth-create-sheet

# проверка чтения таблицы сервисным аккаунтом (нужен GOOGLE_SPREADSHEET_ID и ключ):
.venv/bin/python -m google_integration.google_sheets_crud
```

Опционально те же шаги через **`make venv`**, **`make install`**, **`make oauth-export-refresh-token`** (см. `Makefile`).

## Разработка и тесты

Автотесты в репозитории не настроены. Ручная проверка: CRUD в UI, выгрузка отчёта, при необходимости вызовы из раздела «Google: CLI».
