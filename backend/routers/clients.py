"""REST: клиенты."""

from __future__ import annotations

import sqlite3
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.crud import CrmRepository
from backend.database import get_db
from backend.schemas import ClientCreate, ClientResponse, ClientUpdate

router = APIRouter()

Conn = Annotated[sqlite3.Connection, Depends(get_db)]


def get_repo(conn: Conn) -> CrmRepository:
    return CrmRepository(conn)


Repo = Annotated[CrmRepository, Depends(get_repo)]


def _clamp_limit(limit: int) -> int:
    return max(1, min(limit, 500))


@router.post("", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
def create_client(repo: Repo, payload: ClientCreate) -> dict:
    try:
        return repo.create_client(payload)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("", response_model=List[ClientResponse])
def list_clients(
    repo: Repo,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    status_filter: Optional[str] = Query(None, alias="status"),
    include_archived: bool = False,
    q: Optional[str] = Query(None, description="Поиск по имени, email, телефону, компании"),
) -> List[dict]:
    lim = _clamp_limit(limit)
    return repo.list_clients(
        skip=skip,
        limit=lim,
        status=status_filter,
        include_archived=include_archived,
        search=q,
    )


@router.get("/{client_id}", response_model=ClientResponse)
def get_client(repo: Repo, client_id: int) -> dict:
    row = repo.get_client(client_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Клиент не найден")
    return row


@router.patch("/{client_id}", response_model=ClientResponse)
def update_client(repo: Repo, client_id: int, payload: ClientUpdate) -> dict:
    row = repo.update_client(client_id, payload)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Клиент не найден")
    return row


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_client(repo: Repo, client_id: int) -> None:
    if not repo.archive_client(client_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Клиент не найден")
