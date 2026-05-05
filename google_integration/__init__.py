"""
Интеграция Google Drive и Google Sheets (учебные клиенты).

CLI из корня репозитория::

    python -m google_integration.google_drive_crud
    python -m google_integration.google_sheets_crud

Тяжёлые импорты отложены (``__getattr__``), чтобы ``python -m google_integration.google_drive_crud``
не вызывал RuntimeWarning из-за преждевременной загрузки подмодуля.
"""

from __future__ import annotations

import importlib
from typing import Any, Final

__all__: Final = [
    "GoogleDrive",
    "GoogleDriveClient",
    "GoogleDriveOAuthClient",
    "GoogleSheetsTableClient",
]

_LAZY_EXPORTS: Final[dict[str, tuple[str, str]]] = {
    "GoogleDrive": ("google_integration.google_drive_crud", "GoogleDrive"),
    "GoogleDriveClient": ("google_integration.google_drive_crud", "GoogleDriveClient"),
    "GoogleDriveOAuthClient": ("google_integration.google_drive_crud", "GoogleDriveOAuthClient"),
    "GoogleSheetsTableClient": ("google_integration.google_sheets_crud", "GoogleSheetsTableClient"),
}


def __getattr__(name: str) -> Any:
    if name not in _LAZY_EXPORTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    mod_path, attr = _LAZY_EXPORTS[name]
    mod = importlib.import_module(mod_path)
    return getattr(mod, attr)


def __dir__() -> list[str]:
    return sorted(list(__all__))
