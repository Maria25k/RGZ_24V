"""Модели SQLAlchemy: заявление на отпуск и история действий по нему."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    DDL,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Sequence,
    String,
    Text,
    Uuid,
    event,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.constants import ALL_STATUSES, ALL_VACATION_TYPES
from app.database import Base

# Источник человекочитаемых номеров заявлений (VAC-2026-000001)
number_seq = Sequence("leave_request_number_seq", metadata=Base.metadata)


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


class LeaveRequest(Base):
    """Заявление на отпуск."""

    __tablename__ = "leave_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # Поля предметной области
    employee_name: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[str] = mapped_column(String(200), nullable=False)
    vacation_type: Mapped[str] = mapped_column(String(16), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days_count: Mapped[int] = mapped_column(Integer, nullable=False)
    available_days: Mapped[int] = mapped_column(Integer, nullable=False)

    # Результаты параллельных ветвей: кадровая служба и бухгалтерия
    hr_order_done: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    order_number: Mapped[str | None] = mapped_column(String(50))
    accounting_calc_done: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    vacation_pay: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))

    __table_args__ = (
        CheckConstraint(_in_list("status", ALL_STATUSES), name="ck_leave_requests_status"),
        CheckConstraint(
            _in_list("vacation_type", ALL_VACATION_TYPES),
            name="ck_leave_requests_vacation_type",
        ),
        CheckConstraint("end_date >= start_date", name="ck_leave_requests_dates"),
        CheckConstraint("days_count > 0", name="ck_leave_requests_days_count"),
        CheckConstraint("available_days >= 0", name="ck_leave_requests_available_days"),
        CheckConstraint(
            "vacation_pay IS NULL OR vacation_pay >= 0", name="ck_leave_requests_vacation_pay"
        ),
        Index("ix_leave_requests_status", "status"),
        Index("ix_leave_requests_created_at", "created_at"),
    )


class LeaveRequestHistory(Base):
    """История действий. Записи только добавляются (защита триггером в PostgreSQL)."""

    __tablename__ = "leave_request_history"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    leave_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("leave_requests.id"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(16), nullable=False)
    actor: Mapped[str] = mapped_column(String(200), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "from_status IS NULL OR " + _in_list("from_status", ALL_STATUSES),
            name="ck_history_from_status",
        ),
        CheckConstraint(_in_list("to_status", ALL_STATUSES), name="ck_history_to_status"),
        Index("ix_leave_request_history_leave_request_id", "leave_request_id"),
    )


_FORBID_FUNCTION = DDL(
    """
    CREATE OR REPLACE FUNCTION forbid_history_change() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION 'leave_request_history is append-only';
    END;
    $$ LANGUAGE plpgsql
    """
)
_FORBID_TRIGGER = DDL(
    """
    CREATE TRIGGER trg_history_append_only
    BEFORE UPDATE OR DELETE ON leave_request_history
    FOR EACH ROW EXECUTE FUNCTION forbid_history_change()
    """
)
event.listen(
    LeaveRequestHistory.__table__, "after_create", _FORBID_FUNCTION.execute_if(dialect="postgresql")
)
event.listen(
    LeaveRequestHistory.__table__, "after_create", _FORBID_TRIGGER.execute_if(dialect="postgresql")
)
