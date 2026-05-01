"""
Генерация учебного «отчёта» со случайными строками и публикация в Google Таблицу с базовым оформлением.

Использует GoogleSheetsTableClient: запись значений и batchUpdate (объединение ячеек, шрифты, границы).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, List

from google_sheets_crud import GoogleSheetsTableClient

# Строка заголовка таблицы с данными (0-based индекс строки на листе).
_HEADER_ROW_INDEX = 4
# Число колонок отчёта (A..E).
_COL_COUNT = 5


@dataclass(frozen=True)
class ReportParams:
    """Параметры формы: период, отдел, число случайных строк."""

    date_from: date
    date_to: date
    department: str
    row_count: int


def _random_date_between(d0: date, d1: date) -> date:
    """Равномерная случайная дата в диапазоне [d0, d1]."""
    if d0 > d1:
        raise ValueError("date_from позже date_to.")
    delta = (d1 - d0).days
    return d0 + timedelta(days=random.randint(0, delta))


def build_report_values(params: ReportParams) -> List[List[Any]]:
    """
    Собирает сетку значений: заголовок «документа», метаданные, шапка таблицы, случайные строки.

    Строки идут в порядке, ожидаемом publish_report: merge и форматирование рассчитаны на этот макет.
    """
    categories = (
        "Закупки",
        "Логистика",
        "Зарплата",
        "Реклама",
        "Налоги",
        "Сервис",
        "Прочее",
    )
    titles = ("к доп. согласованию", "по плану", "сверх лимита", "-", "уточнить")

    title = f"Сводный отчёт — {params.department}"
    period_label = f"Период: {params.date_from.isoformat()} — {params.date_to.isoformat()}"
    dept_label = f"Подразделение: {params.department}"

    grid: List[List[Any]] = [
        [title, "", "", "", ""],
        [period_label, "", "", "", ""],
        [dept_label, "", "", "", ""],
        ["", "", "", "", ""],
        ["Дата", "Категория", "Сумма, ₽", "Кол-во", "Примечание"],
    ]

    for _ in range(max(0, params.row_count)):
        row_date = _random_date_between(params.date_from, params.date_to)
        cat = random.choice(categories)
        amount = round(random.uniform(1_000, 250_000), 2)
        qty = random.randint(1, 120)
        note = random.choice(titles)
        grid.append(
            [
                row_date.isoformat(),
                cat,
                amount,
                qty,
                note,
            ]
        )

    return grid


def _formatting_requests(sheet_id: int, end_row_index_exclusive: int) -> List[dict[str, Any]]:
    """
    Запросы batchUpdate: заголовок (merge + стиль), шапка таблицы, ширины колонок, сетка границ.

    end_row_index_exclusive — индекс строки сразу после последней заполненной (как endRowIndex в GridRange API).
    """
    data_end = end_row_index_exclusive

    gray = {"red": 0.9, "green": 0.9, "blue": 0.9}
    black = {"red": 0.2, "green": 0.2, "blue": 0.2}

    border = {
        "style": "SOLID",
        "width": 1,
        "color": black,
    }

    return [
        {
            "mergeCells": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": _COL_COUNT,
                },
                "mergeType": "MERGE_ALL",
            }
        },
        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": 0,
                    "endRowIndex": 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": _COL_COUNT,
                },
                "cell": {
                    "userEnteredFormat": {
                        "horizontalAlignment": "CENTER",
                        "verticalAlignment": "MIDDLE",
                        "textFormat": {"bold": True, "fontSize": 14},
                    }
                },
                "fields": "userEnteredFormat(horizontalAlignment,verticalAlignment,textFormat)",
            }
        },
        {
            "repeatCell": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": _HEADER_ROW_INDEX,
                    "endRowIndex": _HEADER_ROW_INDEX + 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": _COL_COUNT,
                },
                "cell": {
                    "userEnteredFormat": {
                        "horizontalAlignment": "CENTER",
                        "verticalAlignment": "MIDDLE",
                        "textFormat": {"bold": True},
                        "backgroundColor": gray,
                    }
                },
                "fields": "userEnteredFormat(horizontalAlignment,verticalAlignment,textFormat,backgroundColor)",
            }
        },
        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "COLUMNS",
                    "startIndex": 0,
                    "endIndex": _COL_COUNT,
                },
                "properties": {"pixelSize": 140},
                "fields": "pixelSize",
            }
        },
        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": sheet_id,
                    "dimension": "COLUMNS",
                    "startIndex": 2,
                    "endIndex": 3,
                },
                "properties": {"pixelSize": 110},
                "fields": "pixelSize",
            }
        },
        {
            "updateBorders": {
                "range": {
                    "sheetId": sheet_id,
                    "startRowIndex": _HEADER_ROW_INDEX,
                    "endRowIndex": data_end,
                    "startColumnIndex": 0,
                    "endColumnIndex": _COL_COUNT,
                },
                "top": border,
                "bottom": border,
                "left": border,
                "right": border,
                "innerHorizontal": border,
                "innerVertical": border,
            }
        },
    ]


def publish_report(
    client: GoogleSheetsTableClient,
    sheet_title: str,
    params: ReportParams,
) -> int:
    """
    Очищает верхнюю область листа, записывает отчёт и применяет оформление.

    Возвращает число строк данных (без учёта служебных строк заголовка).
    """
    if params.row_count < 0 or params.row_count > 500:
        raise ValueError("row_count должен быть в диапазоне 0..500.")

    sheet_title = sheet_title.strip()

    grid = build_report_values(params)
    row_count_total = len(grid)
    end_row = row_count_total

    sheet_id = client.resolve_sheet_id(sheet_title)
    # Запас по строкам для очистки старых данных.
    client.clear_range(f"{sheet_title}!A1:Z500")
    end_col_letter = GoogleSheetsTableClient._col_index_to_a1_letters(_COL_COUNT)
    client.update_range(f"{sheet_title}!A1:{end_col_letter}{end_row}", grid)

    fmt = _formatting_requests(sheet_id, end_row)
    client.batch_spreadsheet_update(fmt)
    return params.row_count


def default_sheet_title() -> str:
    """Имя листа из окружения или «Лист1» (локаль для RU Google Sheets)."""
    import os

    return (os.environ.get("SHEET_TITLE") or "Лист1").strip()
