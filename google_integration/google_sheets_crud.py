"""
Клиент Google Sheets API v4 для CRUD-операций над диапазонами таблицы.

Аутентификация — сервисный аккаунт (JSON ключ путь через окружение или явный аргумент).
Таблица должна быть расшарена на email сервисного аккаунта с правами не ниже «Редактор».

Из корня репозитория: ``python -m google_integration.google_sheets_crud`` — проверка чтения таблицы.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Mapping, Optional, Sequence

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# Область доступа: чтение и запись значений и метаданных таблицы.
_SCOPES: tuple[str, ...] = ("https://www.googleapis.com/auth/spreadsheets",)


def _resolve_credentials_path(explicit: Optional[str]) -> str:
    """Возвращает путь к JSON ключу: явный аргумент или GOOGLE_APPLICATION_CREDENTIALS."""
    path = explicit or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not path:
        msg = (
            "Укажите путь к JSON ключу сервисного аккаунта: аргумент credentials_path "
            "или переменную окружения GOOGLE_APPLICATION_CREDENTIALS."
        )
        raise ValueError(msg)
    if not os.path.isfile(path):
        msg = f"Файл учётных данных не найден: {path}"
        raise FileNotFoundError(msg)
    return path


class GoogleSheetsTableClient:
    """
    Клиент для работы с одной Google Таблицей через API.

    Композиция: держит spreadsheet_id и lazily-собранный ресурс API. Секреты не хранятся в коде —
    только путь к файлу или переменная окружения.
    """

    def __init__(
        self,
        spreadsheet_id: str,
        *,
        credentials_path: Optional[str] = None,
        scopes: Sequence[str] = _SCOPES,
    ) -> None:
        """
        Параметры:
            spreadsheet_id: идентификатор таблицы из URL.
            credentials_path: путь к JSON ключу; если None — берётся из окружения.
            scopes: OAuth-области; по умолчанию полный доступ к Sheets для сервисного аккаунта.
        """
        if not spreadsheet_id or not spreadsheet_id.strip():
            raise ValueError("spreadsheet_id не может быть пустым.")
        self._spreadsheet_id = spreadsheet_id.strip()
        cred_path = _resolve_credentials_path(credentials_path)
        credentials = service_account.Credentials.from_service_account_file(
            cred_path,
            scopes=list(scopes),
        )
        self._service = build("sheets", "v4", credentials=credentials, cache_discovery=False)

    @property
    def spreadsheet_id(self) -> str:
        """ID таблицы."""
        return self._spreadsheet_id

    def _values(self) -> Any:
        return self._service.spreadsheets().values()

    def _spreadsheets(self) -> Any:
        return self._service.spreadsheets()

    def get_sheet_titles(self) -> List[str]:
        """Возвращает названия всех листов таблицы в порядке следования."""
        try:
            meta = (
                self._spreadsheets()
                .get(spreadsheetId=self._spreadsheet_id, fields="sheets.properties.title")
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(f"Не удалось прочитать метаданные таблицы: {exc}") from exc
        sheets = meta.get("sheets") or []
        return [s["properties"]["title"] for s in sheets if s.get("properties", {}).get("title")]

    def read_range(self, range_a1: str) -> List[List[Any]]:
        """
        Читает значения из диапазона в нотации A1 (например 'Лист1!A1:D10' или 'Лист1').

        Если указано только имя листа, API возвращает заполненный прямоугольник данных на этом листе.
        """
        range_a1 = range_a1.strip()
        if not range_a1:
            raise ValueError("range_a1 не может быть пустым.")
        try:
            result = (
                self._values()
                .get(spreadsheetId=self._spreadsheet_id, range=range_a1)
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(f"Ошибка чтения диапазона {range_a1!r}: {exc}") from exc
        return list(result.get("values") or [])

    def read_sheet_all(self, sheet_title: Optional[str] = None) -> List[List[Any]]:
        """
        Читает все заполненные ячейки листа.

        Если sheet_title не задан, используется первый лист книги.
        """
        titles = self.get_sheet_titles()
        if not titles:
            return []
        name = sheet_title.strip() if sheet_title else titles[0]
        if sheet_title and name not in titles:
            raise ValueError(f"Лист {name!r} не найден. Доступны: {titles}")
        return self.read_range(name)

    def append_rows(
        self,
        range_a1: str,
        rows: Sequence[Sequence[Any]],
        *,
        value_input_option: str = "USER_ENTERED",
        insert_data_option: Optional[str] = None,
    ) -> Mapping[str, Any]:
        """
        Добавляет строки в таблицу после последней заполненной строки в указанном диапазоне.

        value_input_option: RAW | USER_ENTERED (как ввод пользователя, формулы разбираются).
        insert_data_option: опционально OVERWRITE | INSERT_ROWS для метода append API.
        """
        if not rows:
            raise ValueError("rows не могут быть пустыми.")
        body = {"values": [list(r) for r in rows]}
        append_kwargs: dict[str, Any] = {
            "spreadsheetId": self._spreadsheet_id,
            "range": range_a1.strip(),
            "valueInputOption": value_input_option,
            "body": body,
        }
        if insert_data_option is not None:
            append_kwargs["insertDataOption"] = insert_data_option
        try:
            return self._values().append(**append_kwargs).execute()
        except HttpError as exc:
            raise RuntimeError(f"Ошибка добавления строк в {range_a1!r}: {exc}") from exc

    def update_range(
        self,
        range_a1: str,
        rows: Sequence[Sequence[Any]],
        *,
        value_input_option: str = "USER_ENTERED",
    ) -> Mapping[str, Any]:
        """
        Перезаписывает значения в диапазоне A1; размер данных должен соответствовать области.

        Для частичного обновления укажите узкий диапазон (например одну ячейку).
        """
        if not rows:
            raise ValueError("rows не могут быть пустыми.")
        body = {"values": [list(r) for r in rows]}
        try:
            return (
                self._values()
                .update(
                    spreadsheetId=self._spreadsheet_id,
                    range=range_a1.strip(),
                    valueInputOption=value_input_option,
                    body=body,
                )
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(f"Ошибка обновления диапазона {range_a1!r}: {exc}") from exc

    def update_cell(
        self,
        sheet_title: str,
        row: int,
        col: int,
        value: Any,
        *,
        value_input_option: str = "USER_ENTERED",
    ) -> Mapping[str, Any]:
        """
        Обновляет одну ячейку по 1-based координатам строки и столбца (как в UI таблицы).
        """
        if row < 1 or col < 1:
            raise ValueError("row и col должны быть >= 1.")
        # Преобразуем индекс столбца в буквы A, B, ..., Z, AA, ...
        col_letters = self._col_index_to_a1_letters(col)
        cell = f"{col_letters}{row}"
        full = f"{sheet_title}!{cell}"
        return self.update_range(full, [[value]], value_input_option=value_input_option)

    @staticmethod
    def _col_index_to_a1_letters(col: int) -> str:
        """Преобразует 1-based номер столбца в буквенную часть A1 (A=1)."""
        letters: List[str] = []
        n = col
        while n > 0:
            n, rem = divmod(n - 1, 26)
            letters.append(chr(65 + rem))
        return "".join(reversed(letters))

    def clear_range(self, range_a1: str) -> Mapping[str, Any]:
        """Удаляет значения в диапазоне (ячейки остаются, становятся пустыми)."""
        range_a1 = range_a1.strip()
        if not range_a1:
            raise ValueError("range_a1 не может быть пустым.")
        try:
            return (
                self._values()
                .clear(spreadsheetId=self._spreadsheet_id, range=range_a1, body={})
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(f"Ошибка очистки диапазона {range_a1!r}: {exc}") from exc

    def batch_get(self, ranges: Sequence[str]) -> List[Mapping[str, Any]]:
        """Читает несколько диапазонов за один запрос (метод spreadsheets.values.batchGet)."""
        if not ranges:
            raise ValueError("ranges не могут быть пустыми.")
        cleaned = [r.strip() for r in ranges if r and r.strip()]
        if len(cleaned) != len(ranges):
            raise ValueError("Все диапазоны должны быть непустыми строками.")
        try:
            result = (
                self._values()
                .batchGet(spreadsheetId=self._spreadsheet_id, ranges=cleaned)
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(f"Ошибка batchGet: {exc}") from exc
        return list(result.get("valueRanges") or [])

    def get_sheet_title_to_id(self) -> Dict[str, int]:
        """
        Возвращает соответствие названия листа и его sheetId (нужно для batchUpdate: merge, форматы).
        """
        try:
            meta = (
                self._spreadsheets()
                .get(
                    spreadsheetId=self._spreadsheet_id,
                    fields="sheets.properties(sheetId,title)",
                )
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(f"Не удалось прочитать свойства листов: {exc}") from exc
        result: Dict[str, int] = {}
        for sheet in meta.get("sheets") or []:
            props = sheet.get("properties") or {}
            title = props.get("title")
            sid = props.get("sheetId")
            if title is not None and sid is not None:
                result[str(title)] = int(sid)
        return result

    def resolve_sheet_id(self, sheet_title: str) -> int:
        """Возвращает sheetId по названию листа или бросает ValueError."""
        mapping = self.get_sheet_title_to_id()
        sid = mapping.get(sheet_title.strip())
        if sid is None:
            raise ValueError(f"Лист {sheet_title!r} не найден. Доступны: {list(mapping)}")
        return sid

    def batch_spreadsheet_update(self, requests: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
        """
        Выполняет произвольные запросы spreadsheets.batchUpdate (оформление, merge, размеры колонок).

        Документация по полям запросов: Google Sheets API v4 batchUpdate.
        """
        if not requests:
            raise ValueError("requests не могут быть пустыми.")
        body = {"requests": list(requests)}
        try:
            return (
                self._spreadsheets()
                .batchUpdate(spreadsheetId=self._spreadsheet_id, body=body)
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(f"Ошибка batchUpdate: {exc}") from exc


def main() -> None:
    """Точка входа: вывод всех заполненных ячеек по каждому листу (проверка подключения)."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None  # type: ignore[assignment]
    if load_dotenv:
        load_dotenv()

    spreadsheet_id = os.environ.get("GOOGLE_SPREADSHEET_ID", "").strip()
    if not spreadsheet_id:
        raise SystemExit(
            "Задайте GOOGLE_SPREADSHEET_ID в .env или окружении (ID из URL таблицы)."
        )

    client = GoogleSheetsTableClient(spreadsheet_id)

    titles = client.get_sheet_titles()
    if not titles:
        print("В таблице нет листов или нет доступа к метаданным.")
        return

    for title in titles:
        print(f"=== Лист: {title!r} ===")
        rows = client.read_sheet_all(title)
        if not rows:
            print("(пусто)")
            continue
        for row in rows:
            print(row)


if __name__ == "__main__":
    main()
