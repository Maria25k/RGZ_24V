"""Бизнес-логика: создание заявления, выполнение действий, выборки."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.constants import ALL_STATUSES, Role, Status
from app.errors import Forbidden, InvalidState, NotFound, ValidationFailed
from app.models import LeaveRequest, LeaveRequestHistory, number_seq
from app.schemas import ActionRequest, LeaveRequestCreate
from app.states import get_state


def _now() -> datetime:
    return datetime.now(UTC)


def _get_or_404(db: Session, request_id: uuid.UUID, for_update: bool = False) -> LeaveRequest:
    req = db.get(LeaveRequest, request_id, with_for_update=for_update)
    if req is None:
        raise NotFound(f"Заявление {request_id} не найдено")
    return req


def _add_history(
    db: Session,
    req: LeaveRequest,
    *,
    action: str,
    from_status: str | None,
    actor_role: Role,
    actor: str,
    comment: str | None,
) -> None:
    db.add(
        LeaveRequestHistory(
            leave_request_id=req.id,
            action=action,
            from_status=from_status,
            to_status=req.status,
            actor_role=actor_role.value,
            actor=actor,
            comment=comment,
            occurred_at=_now(),
        )
    )


def create_request(db: Session, data: LeaveRequestCreate, role: Role, actor: str) -> LeaveRequest:
    """Создаёт заявление в начальном состоянии и пишет событие создания в историю."""
    if role is not Role.EMPLOYEE:
        raise Forbidden("Создавать заявление может только роль employee")
    now = _now()
    seq_value = db.scalar(select(number_seq.next_value()))
    req = LeaveRequest(
        number=f"VAC-{now.year}-{seq_value:06d}",
        status=Status.DRAFT.value,
        created_at=now,
        updated_at=now,
        employee_name=data.employee_name,
        department=data.department,
        vacation_type=data.vacation_type.value,
        start_date=data.start_date,
        end_date=data.end_date,
        days_count=(data.end_date - data.start_date).days + 1,
        available_days=data.available_days,
        hr_order_done=False,
        accounting_calc_done=False,
    )
    db.add(req)
    db.flush()
    _add_history(
        db,
        req,
        action="create",
        from_status=None,
        actor_role=role,
        actor=actor,
        comment=data.comment,
    )
    db.commit()
    return req


def get_request(db: Session, request_id: uuid.UUID) -> LeaveRequest:
    return _get_or_404(db, request_id)


def list_requests(
    db: Session,
    *,
    statuses: list[str] | None,
    created_from: datetime | None,
    created_to: datetime | None,
    employee_name: str | None,
    department: str | None,
    vacation_type: str | None,
    start_date_from=None,
    start_date_to=None,
    limit: int,
    offset: int,
) -> tuple[list[LeaveRequest], int]:
    if statuses:
        unknown = sorted(set(statuses) - set(ALL_STATUSES))
        if unknown:
            raise ValidationFailed(f"Неизвестные значения status: {', '.join(unknown)}")
    conditions = []
    if statuses:
        conditions.append(LeaveRequest.status.in_(statuses))
    if created_from:
        conditions.append(LeaveRequest.created_at >= created_from)
    if created_to:
        conditions.append(LeaveRequest.created_at <= created_to)
    if employee_name:
        conditions.append(LeaveRequest.employee_name.ilike(f"%{employee_name}%"))
    if department:
        conditions.append(LeaveRequest.department == department)
    if vacation_type:
        conditions.append(LeaveRequest.vacation_type == vacation_type)
    if start_date_from:
        conditions.append(LeaveRequest.start_date >= start_date_from)
    if start_date_to:
        conditions.append(LeaveRequest.start_date <= start_date_to)

    total = db.scalar(select(func.count()).select_from(LeaveRequest).where(*conditions)) or 0
    items = db.scalars(
        select(LeaveRequest)
        .where(*conditions)
        .order_by(LeaveRequest.created_at.desc(), LeaveRequest.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return list(items), total


def available_actions(db: Session, request_id: uuid.UUID, role: Role):
    """Действия роли в текущем состоянии без проверки условий перехода."""
    req = _get_or_404(db, request_id)
    state = get_state(req.status)
    return req.status, state.actions_for(role)


def perform_action(
    db: Session,
    request_id: uuid.UUID,
    action: str,
    role: Role,
    actor: str,
    payload: ActionRequest,
) -> LeaveRequest:
    """Действие в одной транзакции: поля, статус и запись истории."""
    try:
        req = _get_or_404(db, request_id, for_update=True)
        state = get_state(req.status)

        spec = state.get_action(action)
        if spec is None:
            raise InvalidState(f"Действие '{action}' недопустимо в состоянии '{req.status}'")
        if role not in spec.roles:
            raise Forbidden(f"Роль '{role.value}' не вправе выполнять действие '{action}'")

        fields = payload.model_dump(exclude_unset=True, exclude_none=True)
        comment = fields.pop("comment", None)
        if spec.comment_required and not (comment and comment.strip()):
            raise ValidationFailed(f"Для действия '{action}' обязателен comment")
        forbidden = sorted(set(fields) - spec.allowed_fields)
        if forbidden:
            raise ValidationFailed(f"Действие '{action}' не изменяет поля: {', '.join(forbidden)}")
        missing = sorted(spec.required_fields - set(fields))
        if missing:
            raise ValidationFailed(
                f"Для действия '{action}' обязательны поля: {', '.join(missing)}"
            )

        from_status = req.status
        req.status = spec.handler(req, fields).value
        req.updated_at = _now()
        _add_history(
            db,
            req,
            action=action,
            from_status=from_status,
            actor_role=role,
            actor=actor,
            comment=comment,
        )
        db.commit()
        return req
    except Exception:
        db.rollback()
        raise


def get_history(db: Session, request_id: uuid.UUID) -> list[LeaveRequestHistory]:
    _get_or_404(db, request_id)
    return list(
        db.scalars(
            select(LeaveRequestHistory)
            .where(LeaveRequestHistory.leave_request_id == request_id)
            .order_by(LeaveRequestHistory.occurred_at, LeaveRequestHistory.id)
        ).all()
    )
