"""Схемы запросов и ответов (Pydantic)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator, model_validator

from app.constants import VacationType

Money = Annotated[
    Decimal, Field(ge=0, max_digits=12, decimal_places=2), PlainSerializer(float, when_used="json")
]


class LeaveRequestCreate(BaseModel):
    """Создание заявления: сотрудник указывает даты, вид отпуска и свой остаток дней."""

    model_config = ConfigDict(extra="forbid")

    employee_name: str = Field(min_length=1, max_length=200, examples=["Иванов Иван"])
    department: str = Field(min_length=1, max_length=200, examples=["Отдел продаж"])
    vacation_type: VacationType
    start_date: date
    end_date: date
    available_days: int = Field(
        ge=0, le=365, description="Остаток дней отпуска по данным сотрудника"
    )
    comment: str | None = None

    @field_validator("employee_name", "department")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("не может быть пустым")
        return value

    @model_validator(mode="after")
    def _dates_order(self) -> "LeaveRequestCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date не может быть раньше start_date")
        return self


class ActionRequest(BaseModel):
    """Тело действия: комментарий и поля, которые действие вправе изменить."""

    model_config = ConfigDict(extra="forbid")

    comment: str | None = None
    employee_name: str | None = Field(default=None, min_length=1, max_length=200)
    department: str | None = Field(default=None, min_length=1, max_length=200)
    vacation_type: VacationType | None = None
    start_date: date | None = None
    end_date: date | None = None
    available_days: int | None = Field(default=None, ge=0, le=365)
    order_number: str | None = Field(default=None, min_length=1, max_length=50)
    vacation_pay: Money | None = None

    @field_validator("order_number", "employee_name", "department")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("не может быть пустым")
        return value


class LeaveRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    number: str
    status: str
    created_at: datetime
    updated_at: datetime
    employee_name: str
    department: str
    vacation_type: str
    start_date: date
    end_date: date
    days_count: int
    available_days: int
    hr_order_done: bool
    order_number: str | None
    accounting_calc_done: bool
    vacation_pay: Annotated[
        Decimal | None, PlainSerializer(lambda v: None if v is None else float(v), when_used="json")
    ]


class LeaveRequestList(BaseModel):
    items: list[LeaveRequestOut]
    total: int
    limit: int
    offset: int


class ActionInfo(BaseModel):
    action: str
    description: str


class AvailableActions(BaseModel):
    status: str
    role: str
    actions: list[ActionInfo]


class HistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    leave_request_id: uuid.UUID
    action: str
    from_status: str | None
    to_status: str
    actor_role: str
    actor: str
    comment: str | None
    occurred_at: datetime
