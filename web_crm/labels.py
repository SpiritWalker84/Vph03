"""Человекочитаемые подписи к кодам статусов API (в БД по-прежнему англ. литералы)."""

from __future__ import annotations

DEAL_STATUS_RU: dict[str, str] = {
    "new": "Новая",
    "negotiation": "Переговоры",
    "won": "Успешно закрыта",
    "lost": "Не состоялась",
    "cancelled": "Отменена",
}

CLIENT_STATUS_RU: dict[str, str] = {
    "active": "Активный",
    "archived": "В архиве",
}


def ru_deal_status(code: object | None) -> str:
    if code is None:
        return "—"
    s = str(code).strip()
    return DEAL_STATUS_RU.get(s, s)


def ru_client_status(code: object | None) -> str:
    if code is None:
        return "—"
    s = str(code).strip()
    return CLIENT_STATUS_RU.get(s, s)

