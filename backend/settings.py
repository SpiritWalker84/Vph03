"""Пути и настройки приложения из окружения."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def get_database_path() -> Path:
    """Путь к файлу SQLite; по умолчанию ``data/crm.db`` относительно корня репозитория."""
    raw = (os.environ.get("CRM_DATABASE_PATH") or "data/crm.db").strip()
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
