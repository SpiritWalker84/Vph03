"""Выгрузка отчётов в новую Google Таблицу.

Новая книга создаётся через **OAuth** (личный аккаунт Google, Drive API), затем на файл автоматически выдаётся
доступ **Редактор** для ``client_email`` сервисного аккаунта, после чего таблица заполняется через Sheets API от имени робота.

На сервере без браузера задайте ``GOOGLE_OAUTH_REFRESH_TOKEN`` в окружении вместе с тем же JSON OAuth-клиента,
либо положите действующий ``token.pickle`` (см. модуль ``google_integration.google_drive_crud``).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, List, Sequence

from google_integration.google_drive_crud import GoogleDrive
from google_integration.google_sheets_crud import GoogleSheetsTableClient

from web_crm.google_settings import resolve_path, resolve_token_path
from web_crm.labels import CLIENT_STATUS_RU, DEAL_STATUS_RU


def _sheet_url(spreadsheet_id: str) -> str:
    return f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit"


def _service_account_email(sa_json_path: str) -> str:
    with open(sa_json_path, encoding="utf-8") as fh:
        data = json.load(fh)
    email = (data.get("client_email") or "").strip()
    if not email:
        raise RuntimeError("В JSON сервисного аккаунта отсутствует поле client_email.")
    return email


def _pad_grid(grid: Sequence[Sequence[Any]]) -> List[List[Any]]:
    ncol = max((len(r) for r in grid), default=1)
    return [list(r) + [""] * (ncol - len(r)) for r in grid]


def _write_grid_and_header_style(
    gs: GoogleSheetsTableClient,
    sheet_title: str,
    grid: Sequence[Sequence[Any]],
) -> None:
    padded = _pad_grid(grid)
    nrow = len(padded)
    ncol = len(padded[0]) if padded else 1
    end_col = GoogleSheetsTableClient._col_index_to_a1_letters(ncol)
    rng = f"{sheet_title}!A1:{end_col}{nrow}"
    # RAW — не парсить как формулы; иначе телефоны "+7 …" дают #ERROR! при USER_ENTERED.
    gs.update_range(rng, padded, value_input_option="RAW")
    sid = gs.resolve_sheet_id(sheet_title)
    gs.batch_spreadsheet_update(
        [
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sid,
                        "startRowIndex": 0,
                        "endRowIndex": 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": ncol,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "textFormat": {"bold": True},
                            "backgroundColor": {"red": 0.93, "green": 0.95, "blue": 1.0},
                        }
                    },
                    "fields": "userEnteredFormat(textFormat,backgroundColor)",
                }
            }
        ]
    )


def _drive_and_sheet(settings: dict[str, str], spreadsheet_title: str) -> tuple[str, GoogleSheetsTableClient, str]:
    sa_path = resolve_path(settings["service_account_json"], must_exist=True)
    oauth_path = resolve_path(settings["oauth_client_json"], must_exist=True)
    tok_path = resolve_token_path(settings)
    folder_raw = (settings.get("folder_id") or "").strip()
    parent_folder_id = folder_raw or None

    drive = GoogleDrive(oauth_path, token_path=tok_path)
    created = drive.create_google_spreadsheet(spreadsheet_title, parent_folder_id=parent_folder_id)
    spreadsheet_id = str(created["id"])

    drive.grant_writer_permission(spreadsheet_id, _service_account_email(sa_path))

    gs = GoogleSheetsTableClient(spreadsheet_id, credentials_path=sa_path)
    titles = gs.get_sheet_titles()
    if not titles:
        raise RuntimeError("В новой таблице нет листов.")
    sheet_title = titles[0]
    return spreadsheet_id, gs, sheet_title


def publish_clients_report(settings: dict[str, str], clients: list[dict[str, Any]]) -> str:
    title = f"CRM Клиенты {datetime.now().strftime('%Y-%m-%d %H-%M')}"
    spreadsheet_id, gs, sheet_title = _drive_and_sheet(settings, title)

    headers = ["ID", "Имя", "Email", "Телефон", "Компания", "Статус", "Создан"]
    rows: list[list[Any]] = []
    for c in clients:
        rows.append(
            [
                c.get("id"),
                c.get("name"),
                c.get("email") or "",
                c.get("phone") or "",
                c.get("company") or "",
                CLIENT_STATUS_RU.get(str(c.get("status") or ""), c.get("status")),
                c.get("created_at"),
            ]
        )
    total = len(clients)
    with_co = sum(1 for c in clients if (c.get("company") or "").strip())
    without_co = total - with_co
    active = sum(1 for c in clients if c.get("status") == "active")
    archived = sum(1 for c in clients if c.get("status") == "archived")
    companies = [(c.get("company") or "").strip() for c in clients if (c.get("company") or "").strip()]
    top_c, top_n = "", 0
    if companies:
        top_c, top_n = Counter(companies).most_common(1)[0]
    summary = [
        [],
        ["Аналитика"],
        ["Всего клиентов", total],
        ["С указанной компанией", with_co],
        ["Без компании", without_co],
        ["Активных", active],
        ["В архиве", archived],
        ["Самая частая компания", top_c, top_n if top_c else ""],
    ]
    grid: list[list[Any]] = [headers] + rows + summary
    _write_grid_and_header_style(gs, sheet_title, grid)
    return _sheet_url(spreadsheet_id)


def publish_deals_report(settings: dict[str, str], deals: list[dict[str, Any]]) -> str:
    title = f"CRM Сделки {datetime.now().strftime('%Y-%m-%d %H-%M')}"
    spreadsheet_id, gs, sheet_title = _drive_and_sheet(settings, title)

    headers = [
        "ID",
        "Клиент ID",
        "Название",
        "Сумма",
        "Валюта",
        "Статус",
        "Закрытие",
        "Заметки",
        "Создана",
    ]
    rows = []
    amounts_by_currency: dict[str, list[float]] = defaultdict(list)
    for d in deals:
        amt = float(d.get("amount") or 0)
        cur = str(d.get("currency") or "").strip() or "—"
        amounts_by_currency[cur].append(amt)
        rows.append(
            [
                d.get("id"),
                d.get("client_id"),
                d.get("title"),
                amt,
                d.get("currency"),
                DEAL_STATUS_RU.get(str(d.get("status") or ""), d.get("status")),
                d.get("expected_close") or "",
                d.get("notes") or "",
                d.get("created_at"),
            ]
        )
    by_status = Counter(str(d.get("status") or "") for d in deals)
    summary_lines: list[list[Any]] = [[], ["Аналитика"], ["Всего сделок", len(deals)], []]
    summary_lines.append(["По валютам"])
    summary_lines.append(["Валюта", "Сделок", "Сумма", "Средняя"])
    for cur in sorted(amounts_by_currency.keys()):
        vals = amounts_by_currency[cur]
        subtotal = sum(vals)
        avg_c = subtotal / len(vals) if vals else 0.0
        summary_lines.append([cur, len(vals), round(subtotal, 2), round(avg_c, 2)])
    if len(amounts_by_currency) > 1:
        summary_lines.append([])
        summary_lines.append(
            [
                "Без курса валют общая сумма и одна средняя по всем строкам не отражают деньги — см. блок «По валютам».",
            ]
        )
    summary_lines.append([])
    for st, cnt in sorted(by_status.items()):
        if st:
            label = DEAL_STATUS_RU.get(st, st)
            summary_lines.append(["Статус: " + label, cnt])
    grid = [headers] + rows + summary_lines
    _write_grid_and_header_style(gs, sheet_title, grid)
    return _sheet_url(spreadsheet_id)


def publish_tasks_report(settings: dict[str, str], tasks: list[dict[str, Any]]) -> str:
    title = f"CRM Задачи {datetime.now().strftime('%Y-%m-%d %H-%M')}"
    spreadsheet_id, gs, sheet_title = _drive_and_sheet(settings, title)

    headers = ["ID", "Клиент ID", "Сделка ID", "Заголовок", "Срок", "Выполнено", "Создана"]
    rows = []
    for t in tasks:
        rows.append(
            [
                t.get("id"),
                t.get("client_id"),
                t.get("deal_id"),
                t.get("title"),
                t.get("due_date") or "",
                "да" if t.get("done") else "нет",
                t.get("created_at"),
            ]
        )
    done_n = sum(1 for t in tasks if t.get("done"))
    pending = len(tasks) - done_n
    summary = [
        [],
        ["Аналитика"],
        ["Всего задач", len(tasks)],
        ["Выполнено", done_n],
        ["Не выполнено", pending],
    ]
    grid = [headers] + rows + summary
    _write_grid_and_header_style(gs, sheet_title, grid)
    return _sheet_url(spreadsheet_id)
