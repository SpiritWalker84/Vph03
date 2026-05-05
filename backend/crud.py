"""CRUD и поиск по клиентам, сделкам и задачам (SQLite)."""

from __future__ import annotations

import sqlite3
from typing import Any, List, Optional

from backend.schemas import ClientCreate, ClientUpdate, DealCreate, DealUpdate, TaskCreate, TaskUpdate


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    if "done" in d:
        d["done"] = bool(d["done"])
    return d


class CrmRepository:
    """Репозиторий мини-CRM; ожидает активное соединение с включёнными FK."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._c = conn

    # --- Клиенты ---

    def create_client(self, data: ClientCreate) -> dict[str, Any]:
        cur = self._c.execute(
            """
            INSERT INTO clients (name, email, phone, company, status, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (data.name, data.email, data.phone, data.company, data.status, data.notes),
        )
        row = self._require_client(cur.lastrowid)
        return _row_to_dict(row)

    def get_client(self, client_id: int) -> Optional[dict[str, Any]]:
        cur = self._c.execute("SELECT * FROM clients WHERE id = ?", (client_id,))
        row = cur.fetchone()
        return _row_to_dict(row) if row else None

    def _require_client(self, client_id: Optional[int]) -> sqlite3.Row:
        cur = self._c.execute("SELECT * FROM clients WHERE id = ?", (client_id,))
        row = cur.fetchone()
        if row is None:
            raise KeyError("client_not_found")
        return row

    def list_clients(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        status: Optional[str] = None,
        include_archived: bool = False,
        search: Optional[str] = None,
    ) -> List[dict[str, Any]]:
        q = ["SELECT * FROM clients WHERE 1=1"]
        params: list[Any] = []
        if not include_archived:
            q.append("AND status != 'archived'")
        if status:
            q.append("AND status = ?")
            params.append(status)
        if search and search.strip():
            pat = f"%{search.strip().lower()}%"
            q.append(
                "AND (lower_utf8(name) LIKE ? OR lower_utf8(COALESCE(email,'')) LIKE ? "
                "OR lower_utf8(COALESCE(company,'')) LIKE ? OR lower_utf8(COALESCE(phone,'')) LIKE ?)"
            )
            params.extend([pat, pat, pat, pat])
        q.append("ORDER BY id DESC LIMIT ? OFFSET ?")
        params.extend([limit, skip])
        cur = self._c.execute(" ".join(q), params)
        return [_row_to_dict(r) for r in cur.fetchall()]

    def update_client(self, client_id: int, data: ClientUpdate) -> Optional[dict[str, Any]]:
        fields = data.model_dump(exclude_unset=True)
        if not fields:
            return self.get_client(client_id)
        cols = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values())
        values.append(client_id)
        self._c.execute(f"UPDATE clients SET {cols} WHERE id = ?", values)
        return self.get_client(client_id)

    def archive_client(self, client_id: int) -> bool:
        cur = self._c.execute(
            "UPDATE clients SET status = 'archived' WHERE id = ?",
            (client_id,),
        )
        return cur.rowcount > 0

    def delete_client_hard(self, client_id: int) -> bool:
        cur = self._c.execute("DELETE FROM clients WHERE id = ?", (client_id,))
        return cur.rowcount > 0

    # --- Сделки ---

    def create_deal(self, data: DealCreate) -> dict[str, Any]:
        cur = self._c.execute(
            """
            INSERT INTO deals (client_id, title, amount, currency, status, expected_close, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.client_id,
                data.title,
                data.amount,
                data.currency,
                data.status,
                data.expected_close,
                data.notes,
            ),
        )
        return self._require_deal_dict(cur.lastrowid)

    def get_deal(self, deal_id: int) -> Optional[dict[str, Any]]:
        cur = self._c.execute("SELECT * FROM deals WHERE id = ?", (deal_id,))
        row = cur.fetchone()
        return _row_to_dict(row) if row else None

    def _require_deal_dict(self, deal_id: Optional[int]) -> dict[str, Any]:
        d = self.get_deal(int(deal_id or 0))
        if d is None:
            raise KeyError("deal_not_found")
        return d

    def list_deals(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        client_id: Optional[int] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[dict[str, Any]]:
        q = ["SELECT * FROM deals WHERE 1=1"]
        params: list[Any] = []
        if client_id is not None:
            q.append("AND client_id = ?")
            params.append(client_id)
        if status:
            q.append("AND status = ?")
            params.append(status)
        if search and search.strip():
            pat = f"%{search.strip().lower()}%"
            q.append(
                "AND (lower_utf8(title) LIKE ? OR lower_utf8(COALESCE(notes,'')) LIKE ?)"
            )
            params.extend([pat, pat])
        q.append("ORDER BY id DESC LIMIT ? OFFSET ?")
        params.extend([limit, skip])
        cur = self._c.execute(" ".join(q), params)
        return [_row_to_dict(r) for r in cur.fetchall()]

    def update_deal(self, deal_id: int, data: DealUpdate) -> Optional[dict[str, Any]]:
        fields = data.model_dump(exclude_unset=True)
        if not fields:
            return self.get_deal(deal_id)
        cols = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values())
        values.append(deal_id)
        self._c.execute(f"UPDATE deals SET {cols} WHERE id = ?", values)
        return self.get_deal(deal_id)

    def delete_deal(self, deal_id: int) -> bool:
        cur = self._c.execute("DELETE FROM deals WHERE id = ?", (deal_id,))
        return cur.rowcount > 0

    # --- Задачи ---

    def create_task(self, data: TaskCreate) -> dict[str, Any]:
        cur = self._c.execute(
            """
            INSERT INTO tasks (client_id, deal_id, title, description, due_date, done)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                data.client_id,
                data.deal_id,
                data.title,
                data.description,
                data.due_date,
                1 if data.done else 0,
            ),
        )
        return self._require_task_dict(cur.lastrowid)

    def get_task(self, task_id: int) -> Optional[dict[str, Any]]:
        cur = self._c.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
        row = cur.fetchone()
        return _row_to_dict(row) if row else None

    def _require_task_dict(self, task_id: Optional[int]) -> dict[str, Any]:
        t = self.get_task(int(task_id or 0))
        if t is None:
            raise KeyError("task_not_found")
        return t

    def list_tasks(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        client_id: Optional[int] = None,
        deal_id: Optional[int] = None,
        done: Optional[bool] = None,
    ) -> List[dict[str, Any]]:
        q = ["SELECT * FROM tasks WHERE 1=1"]
        params: list[Any] = []
        if client_id is not None:
            q.append("AND client_id = ?")
            params.append(client_id)
        if deal_id is not None:
            q.append("AND deal_id = ?")
            params.append(deal_id)
        if done is not None:
            q.append("AND done = ?")
            params.append(1 if done else 0)
        q.append("ORDER BY id DESC LIMIT ? OFFSET ?")
        params.extend([limit, skip])
        cur = self._c.execute(" ".join(q), params)
        return [_row_to_dict(r) for r in cur.fetchall()]

    def update_task(self, task_id: int, data: TaskUpdate) -> Optional[dict[str, Any]]:
        fields = data.model_dump(exclude_unset=True)
        if not fields:
            return self.get_task(task_id)
        if "done" in fields:
            fields["done"] = 1 if fields["done"] else 0
        cols = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values())
        values.append(task_id)
        self._c.execute(f"UPDATE tasks SET {cols} WHERE id = ?", values)
        return self.get_task(task_id)

    def delete_task(self, task_id: int) -> bool:
        cur = self._c.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cur.rowcount > 0
