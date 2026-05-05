"""Инициализация SQLite и получение соединения."""

from __future__ import annotations

import os
import sqlite3
from typing import Generator

from backend.models import SCHEMA_STATEMENTS
from backend.settings import get_database_path


def _lower_utf8(value: str | None) -> str:
    if value is None:
        return ""
    return str(value).lower()


def register_sql_functions(conn: sqlite3.Connection) -> None:
    """Unicode lowercase для поиска (кириллица); встроенный lower() SQLite в основном ASCII."""
    conn.create_function("lower_utf8", 1, _lower_utf8)


def ensure_database_writable() -> None:
    """Проверяет права на каталог и файл БД до любых INSERT/DELETE.

    Иначе SQLite даёт «attempt to write a readonly database» (часто после Docker,
    если ``data/crm.db`` создан от root).
    """
    path = get_database_path()
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)
    if not os.access(parent, os.W_OK):
        raise PermissionError(
            f"Нет прав на запись в каталог {parent}. "
            'Если базу создавал Docker от root: sudo chown -R "$USER:$USER" data/'
        )
    if path.is_file() and not os.access(path, os.W_OK):
        raise PermissionError(
            f"Файл базы только для чтения: {path}. "
            f'Исправление: sudo chown "$USER:$USER" {path}'
        )


def init_db() -> None:
    """Создаёт файл БД и таблицы, если их ещё нет."""
    path = get_database_path()
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        register_sql_functions(conn)
        for stmt in SCHEMA_STATEMENTS:
            conn.executescript(stmt)
        conn.commit()
    finally:
        conn.close()


def get_connection() -> sqlite3.Connection:
    """Новое соединение с включёнными внешними ключами."""
    conn = sqlite3.connect(get_database_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    register_sql_functions(conn)
    return conn


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Зависимость FastAPI: одно соединение на запрос."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
