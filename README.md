# Веб-симулятор отчётов в Google Таблицу (VPh02)

## О проекте

**Что делает.** Модуль **`GoogleSheetsTableClient`** ([Google Sheets API v4](https://developers.google.com/sheets/api), сервисный аккаунт) для чтения и записи **одной** таблицы. Поверх него — **Flask**-форма: период, подразделение, число случайных строк → псевдо-отчёт записывается на выбранный лист с оформлением (**объединение ячеек** заголовка, **жирный шрифт** и размер, **фон** шапки таблицы, **ширины** столбцов и **границы**). Вместо Tkinter — веб, чтобы проект поднимался на **серверном Linux** без дисплея.

**Как запускать.** Из корня: `cp .env.example .env` (задать `GOOGLE_SPREADSHEET_ID`, при необходимости путь к ключу — см. ниже), затем `docker compose up -d --build`. Проверка: открыть в браузере `http://127.0.0.1:8000` (порт задаётся переменной `APP_PORT`). Остановка: `docker compose down`.

Исходящие запросы к **Google** идут по **HTTPS**. Веб-приложение на типичном развёртывании отдаёт страницы по **HTTP**; **TLS** на стороне приложения не поднимается — при необходимости задаёт **обратный прокси** или ingress.

**Ограничения:** нет операций уровня книги через API (создание/удаление листов, права доступа). Строки отчёта **случайные**, для демонстрации интеграции и форматирования. Имя модуля в репозитории — `google_sheets_crud.py` (роль та же, что у учебного «`google_sheets.py`»).

Код и документирование согласованы с конвенциями [Guide](https://github.com/SpiritWalker84/Guide) (`docs/conventions/`).

## Стек технологий

- Python **3.12** (Docker: `python:3.12-slim`; локально — 3.10+)
- **Google:** `google-api-python-client`, `google-auth`
- **Веб:** Flask **3.x**, Gunicorn
- **Конфигурация:** `python-dotenv` (локально; в контейнере переменные из `env_file` в Compose)

## Структура репозитория

| Путь | Назначение |
|------|------------|
| `src/google_sheets_crud.py` | Клиент таблицы: CRUD по значениям, `resolve_sheet_id`, `batch_spreadsheet_update`; CLI `python …/google_sheets_crud.py` для проверки чтения |
| `src/report_service.py` | Генерация учебного отчёта и публикация с форматированием (`batchUpdate`) |
| `src/web/app.py` | Фабрика `create_app()`, объект `app` для Gunicorn |
| `src/web/templates/index.html` | HTML-форма |
| `Dockerfile` | Образ приложения |
| `docker-compose.yml` | Сервис `web`, монтирование JSON ключа |
| `requirements.txt` | Зависимости |
| `.env.example` | Шаблон переменных (без секретов) |

## Запуск

### Docker Compose (основной способ)

Из корня репозитория:

```bash
cp .env.example .env
# Заполните GOOGLE_SPREADSHEET_ID, при необходимости GOOGLE_SA_JSON_HOST и FLASK_SECRET_KEY

docker compose up -d --build
```

Проверка: в браузере `http://127.0.0.1:8000/` (или `http://<хост>:${APP_PORT}/`).

Логи: `docker compose logs -f`. Остановка: `docker compose down`.

В `docker-compose.yml` ключ с хоста монтируется в `/run/secrets/google-sa.json`, в контейнере задаётся `GOOGLE_APPLICATION_CREDENTIALS=/run/secrets/google-sa.json` (перекрывает значение из `.env`, если там указан путь только для локальной машины).

### Локально (без Docker)

Нужен Python **3.10+** (рекомендуется **3.12**).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Укажите GOOGLE_APPLICATION_CREDENTIALS — путь к JSON на этой машине

export PYTHONPATH=src
gunicorn --bind 127.0.0.1:8000 --chdir src --workers 2 web.app:app
```

Проверка чтения таблицы без веба:

```bash
python src/google_sheets_crud.py
```

## Конфигурация

См. **`.env.example`**.

| Переменная | Обязательность | Описание |
|------------|----------------|----------|
| `GOOGLE_SPREADSHEET_ID` | да (для записи отчёта) | ID из URL: `https://docs.google.com/spreadsheets/d/<ID>/edit` |
| `GOOGLE_APPLICATION_CREDENTIALS` | да **локально** | Путь к JSON сервисного аккаунта на хосте. В Docker задаётся в `docker-compose.yml` внутри контейнера |
| `GOOGLE_SA_JSON_HOST` | нет | Путь к JSON **на хосте** для volume (см. `docker-compose.yml`; по умолчанию — файл в корне репозитория из примера) |
| `APP_PORT` | нет | Порт на хосте (по умолчанию `8000`) |
| `FLASK_SECRET_KEY` | нет | Секрет Flask (для продакшена задайте уникальное значение) |
| `SHEET_TITLE` | нет | Лист по умолчанию в форме (например `Лист1`) |

Таблицу нужно расшарить на **`client_email`** из JSON с правом не ниже редактора. Секреты не коммитьте: [environment-and-secrets](https://github.com/SpiritWalker84/Guide/blob/main/docs/conventions/environment-and-secrets.md).

## Веб-интерфейс (кратко)

- `GET /` — форма (даты «с» / «по», подразделение, число строк, имя листа)
- `POST /generate` — формирование и запись отчёта в Google Таблицу, редирект на `/` с сообщением об успехе или ошибке

## Клиент `GoogleSheetsTableClient` (кратко)

- Чтение: `get_sheet_titles`, `read_range`, `read_sheet_all`, `batch_get`
- Метаданные листов: `get_sheet_title_to_id`, `resolve_sheet_id`
- Запись: `append_rows`, `update_range`, `update_cell`
- Очистка значений: `clear_range`
- Оформление через API: `batch_spreadsheet_update`

Полные контракты — в русскоязычных docstrings в `src/google_sheets_crud.py`.

## Разработка и тесты

Автотесты в репозитории не настроены. Ручная проверка: отправить отчёт из формы и убедиться в данных и оформлении на листе в браузере Google Таблиц.
