"""Точка входа FastAPI: мини-CRM."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.database import init_db
from backend.routers import clients, deals, tasks


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Mini CRM",
    description="Клиенты, сделки, задачи (SQLite). Шаг 1 — только API.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(clients.router, prefix="/api/clients", tags=["clients"])
app.include_router(deals.router, prefix="/api/deals", tags=["deals"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["tasks"])


@app.get("/")
def root() -> dict[str, str]:
    """Корень API: подсказки (отдельный UI появится на шаге с Flask)."""
    return {
        "service": "Mini CRM API",
        "docs": "/docs",
        "openapi": "/openapi.json",
        "health": "/health",
        "clients": "/api/clients",
        "deals": "/api/deals",
        "tasks": "/api/tasks",
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
