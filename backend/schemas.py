"""Схемы Pydantic для REST API."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class ClientBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=500)
    email: Optional[str] = Field(None, max_length=320)
    phone: Optional[str] = Field(None, max_length=64)
    company: Optional[str] = Field(None, max_length=500)
    status: Literal["active", "archived"] = "active"
    notes: Optional[str] = None


class ClientCreate(ClientBase):
    pass


class ClientUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(None, min_length=1, max_length=500)
    email: Optional[str] = Field(None, max_length=320)
    phone: Optional[str] = Field(None, max_length=64)
    company: Optional[str] = Field(None, max_length=500)
    status: Optional[Literal["active", "archived"]] = None
    notes: Optional[str] = None


class ClientResponse(ClientBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: str


class DealBase(BaseModel):
    client_id: Optional[int] = None
    title: str = Field(..., min_length=1, max_length=500)
    amount: float = Field(0.0, ge=0)
    currency: str = Field("RUB", max_length=16)
    status: Literal["new", "negotiation", "won", "lost", "cancelled"] = "new"
    expected_close: Optional[str] = Field(None, description="Дата ISO YYYY-MM-DD")
    notes: Optional[str] = None


class DealCreate(DealBase):
    pass


class DealUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: Optional[int] = None
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    amount: Optional[float] = Field(None, ge=0)
    currency: Optional[str] = Field(None, max_length=16)
    status: Optional[Literal["new", "negotiation", "won", "lost", "cancelled"]] = None
    expected_close: Optional[str] = None
    notes: Optional[str] = None


class DealResponse(DealBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: str


class TaskBase(BaseModel):
    client_id: Optional[int] = None
    deal_id: Optional[int] = None
    title: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    due_date: Optional[str] = Field(None, description="Дата/время ISO")
    done: bool = False


class TaskCreate(TaskBase):
    pass


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: Optional[int] = None
    deal_id: Optional[int] = None
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    due_date: Optional[str] = None
    done: Optional[bool] = None


class TaskResponse(TaskBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: str
