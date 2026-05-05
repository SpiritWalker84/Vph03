"""
Модели данных SQLite: имена таблиц, статусы и DDL.

Типы SQLite: INTEGER, REAL, TEXT; даты храним как TEXT ISO 8601 (datetime('now')).
"""

from __future__ import annotations

# --- Таблицы ---
TABLE_CLIENTS = "clients"
TABLE_DEALS = "deals"
TABLE_TASKS = "tasks"

# --- Статусы клиента ---
CLIENT_STATUS_ACTIVE = "active"
CLIENT_STATUS_ARCHIVED = "archived"

# --- Статусы сделки ---
DEAL_STATUS_NEW = "new"
DEAL_STATUS_NEGOTIATION = "negotiation"
DEAL_STATUS_WON = "won"
DEAL_STATUS_LOST = "lost"
DEAL_STATUS_CANCELLED = "cancelled"

SQL_CREATE_CLIENTS = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT,
    phone TEXT,
    company TEXT,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'archived')),
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

SQL_CREATE_DEALS = """
CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER REFERENCES clients(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    amount REAL NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'RUB',
    status TEXT NOT NULL DEFAULT 'new'
        CHECK (status IN ('new', 'negotiation', 'won', 'lost', 'cancelled')),
    expected_close TEXT,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

SQL_CREATE_TASKS = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER REFERENCES clients(id) ON DELETE CASCADE,
    deal_id INTEGER REFERENCES deals(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    due_date TEXT,
    done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

SQL_CREATE_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_clients_status ON clients(status);
CREATE INDEX IF NOT EXISTS idx_deals_client ON deals(client_id);
CREATE INDEX IF NOT EXISTS idx_deals_status ON deals(status);
CREATE INDEX IF NOT EXISTS idx_tasks_client ON tasks(client_id);
CREATE INDEX IF NOT EXISTS idx_tasks_deal ON tasks(deal_id);
CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks(done);
"""

SCHEMA_STATEMENTS: tuple[str, ...] = (
    SQL_CREATE_CLIENTS,
    SQL_CREATE_DEALS,
    SQL_CREATE_TASKS,
    SQL_CREATE_INDEXES,
)
