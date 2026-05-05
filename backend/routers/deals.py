"""REST: сделки."""

from __future__ import annotations

import sqlite3
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.crud import CrmRepository
from backend.database import get_db
from backend.schemas import DealCreate, DealResponse, DealUpdate

router = APIRouter()

Conn = Annotated[sqlite3.Connection, Depends(get_db)]


def get_repo(conn: Conn) -> CrmRepository:
    return CrmRepository(conn)


Repo = Annotated[CrmRepository, Depends(get_repo)]


def _clamp_limit(limit: int) -> int:
    return max(1, min(limit, 500))


@router.post("", response_model=DealResponse, status_code=status.HTTP_201_CREATED)
def create_deal(repo: Repo, payload: DealCreate) -> dict:
    try:
        return repo.create_deal(payload)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("", response_model=List[DealResponse])
def list_deals(
    repo: Repo,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    client_id: Optional[int] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    q: Optional[str] = Query(None, description="Поиск по названию и заметкам"),
) -> List[dict]:
    lim = _clamp_limit(limit)
    return repo.list_deals(
        skip=skip,
        limit=lim,
        client_id=client_id,
        status=status_filter,
        search=q,
    )


@router.get("/{deal_id}", response_model=DealResponse)
def get_deal(repo: Repo, deal_id: int) -> dict:
    row = repo.get_deal(deal_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сделка не найдена")
    return row


@router.patch("/{deal_id}", response_model=DealResponse)
def update_deal(repo: Repo, deal_id: int, payload: DealUpdate) -> dict:
    row = repo.update_deal(deal_id, payload)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сделка не найдена")
    return row


@router.delete("/{deal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_deal(repo: Repo, deal_id: int) -> None:
    if not repo.delete_deal(deal_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Сделка не найдена")
