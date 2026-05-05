"""REST: задачи."""

from __future__ import annotations

import sqlite3
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.crud import CrmRepository
from backend.database import get_db
from backend.schemas import TaskCreate, TaskResponse, TaskUpdate

router = APIRouter()

Conn = Annotated[sqlite3.Connection, Depends(get_db)]


def get_repo(conn: Conn) -> CrmRepository:
    return CrmRepository(conn)


Repo = Annotated[CrmRepository, Depends(get_repo)]


def _clamp_limit(limit: int) -> int:
    return max(1, min(limit, 500))


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(repo: Repo, payload: TaskCreate) -> dict:
    try:
        return repo.create_task(payload)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("", response_model=List[TaskResponse])
def list_tasks(
    repo: Repo,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    client_id: Optional[int] = None,
    deal_id: Optional[int] = None,
    done: Optional[bool] = None,
) -> List[dict]:
    lim = _clamp_limit(limit)
    return repo.list_tasks(
        skip=skip,
        limit=lim,
        client_id=client_id,
        deal_id=deal_id,
        done=done,
    )


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(repo: Repo, task_id: int) -> dict:
    row = repo.get_task(task_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Задача не найдена")
    return row


@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(repo: Repo, task_id: int, payload: TaskUpdate) -> dict:
    row = repo.update_task(task_id, payload)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Задача не найдена")
    return row


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(repo: Repo, task_id: int) -> None:
    if not repo.delete_task(task_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Задача не найдена")
