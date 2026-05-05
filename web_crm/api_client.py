"""HTTP-клиент к FastAPI мини-CRM."""

from __future__ import annotations

import os
from typing import Any, Optional

import httpx


class ApiError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def api_base_url() -> str:
    return os.environ.get("CRM_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


class CrmApiClient:
    def __init__(self, base_url: Optional[str] = None, *, timeout: float = 60.0) -> None:
        self.base = (base_url or api_base_url()).rstrip("/")
        self.timeout = timeout

    def _url(self, path: str) -> str:
        return f"{self.base}{path}"

    @staticmethod
    def _raise(r: httpx.Response) -> None:
        if r.is_success:
            return
        detail: Any
        try:
            body = r.json()
            detail = body.get("detail", body)
            if isinstance(detail, list):
                detail = "; ".join(str(x) for x in detail)
        except Exception:
            detail = r.text or r.reason_phrase
        raise ApiError(str(detail), r.status_code)

    def list_clients(self, **params: Any) -> list[dict[str, Any]]:
        r = httpx.get(self._url("/api/clients"), params=params, timeout=self.timeout)
        self._raise(r)
        return r.json()

    def get_client(self, client_id: int) -> dict[str, Any]:
        r = httpx.get(self._url(f"/api/clients/{client_id}"), timeout=self.timeout)
        self._raise(r)
        return r.json()

    def create_client(self, payload: dict[str, Any]) -> dict[str, Any]:
        r = httpx.post(self._url("/api/clients"), json=payload, timeout=self.timeout)
        self._raise(r)
        return r.json()

    def update_client(self, client_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        r = httpx.patch(self._url(f"/api/clients/{client_id}"), json=payload, timeout=self.timeout)
        self._raise(r)
        return r.json()

    def archive_client(self, client_id: int) -> None:
        r = httpx.delete(self._url(f"/api/clients/{client_id}"), timeout=self.timeout)
        self._raise(r)

    def list_deals(self, **params: Any) -> list[dict[str, Any]]:
        r = httpx.get(self._url("/api/deals"), params=params, timeout=self.timeout)
        self._raise(r)
        return r.json()

    def get_deal(self, deal_id: int) -> dict[str, Any]:
        r = httpx.get(self._url(f"/api/deals/{deal_id}"), timeout=self.timeout)
        self._raise(r)
        return r.json()

    def create_deal(self, payload: dict[str, Any]) -> dict[str, Any]:
        r = httpx.post(self._url("/api/deals"), json=payload, timeout=self.timeout)
        self._raise(r)
        return r.json()

    def update_deal(self, deal_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        r = httpx.patch(self._url(f"/api/deals/{deal_id}"), json=payload, timeout=self.timeout)
        self._raise(r)
        return r.json()

    def delete_deal(self, deal_id: int) -> None:
        r = httpx.delete(self._url(f"/api/deals/{deal_id}"), timeout=self.timeout)
        self._raise(r)

    def list_tasks(self, **params: Any) -> list[dict[str, Any]]:
        r = httpx.get(self._url("/api/tasks"), params=params, timeout=self.timeout)
        self._raise(r)
        return r.json()

    def get_task(self, task_id: int) -> dict[str, Any]:
        r = httpx.get(self._url(f"/api/tasks/{task_id}"), timeout=self.timeout)
        self._raise(r)
        return r.json()

    def create_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        r = httpx.post(self._url("/api/tasks"), json=payload, timeout=self.timeout)
        self._raise(r)
        return r.json()

    def update_task(self, task_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        r = httpx.patch(self._url(f"/api/tasks/{task_id}"), json=payload, timeout=self.timeout)
        self._raise(r)
        return r.json()

    def delete_task(self, task_id: int) -> None:
        r = httpx.delete(self._url(f"/api/tasks/{task_id}"), timeout=self.timeout)
        self._raise(r)
