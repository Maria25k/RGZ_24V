"""Модель состояний заявления на отпуск — паттерн «Состояние» (State).

Один класс на состояние. Класс определяет, какие действия допустимы из этого
состояния, какие роли их выполняют и в какое состояние ведёт каждое действие.
Объект состояния создаётся по значению status при каждом запросе (get_state).
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, ClassVar

from app.constants import Role, Status
from app.errors import ConditionNotMet, InvalidState, ValidationFailed
from app.models import LeaveRequest

FieldMap = dict[str, Any]
Handler = Callable[[LeaveRequest, FieldMap], Status]

# Поля, которые сотрудник может менять при подаче и повторной подаче заявления
EDITABLE_BY_EMPLOYEE = frozenset(
    {"employee_name", "department", "vacation_type", "start_date", "end_date", "available_days"}
)


@dataclass(frozen=True)
class ActionSpec:
    """Описание действия, доступного из состояния."""

    code: str
    roles: frozenset[Role]
    description: str
    handler: Handler
    allowed_fields: frozenset[str] = field(default_factory=frozenset)
    required_fields: frozenset[str] = field(default_factory=frozenset)
    comment_required: bool = False


def _apply_fields(req: LeaveRequest, fields: FieldMap) -> None:
    """Записывает переданные поля в заявление и пересчитывает число дней."""
    for name, value in fields.items():
        setattr(req, name, str(value) if name == "vacation_type" else value)
    if req.end_date < req.start_date:
        raise ValidationFailed("end_date не может быть раньше start_date")
    req.days_count = (req.end_date - req.start_date).days + 1


class State(ABC):
    """Базовый класс состояния."""

    code: ClassVar[Status]
    title: ClassVar[str]
    description: ClassVar[str]

    @abstractmethod
    def actions(self) -> list[ActionSpec]:
        """Действия, допустимые из этого состояния (у конечных — пусто)."""

    @property
    def is_final(self) -> bool:
        return not self.actions()

    def get_action(self, code: str) -> ActionSpec | None:
        return next((a for a in self.actions() if a.code == code), None)

    def actions_for(self, role: Role) -> list[ActionSpec]:
        return [a for a in self.actions() if role in a.roles]


class Draft(State):
    code = Status.DRAFT
    title = "Черновик"
    description = "Сотрудник составляет заявление или дорабатывает его после возврата."

    def actions(self) -> list[ActionSpec]:
        return [
            ActionSpec(
                "submit",
                frozenset({Role.EMPLOYEE}),
                "Подать заявление руководителю",
                self.submit,
                allowed_fields=EDITABLE_BY_EMPLOYEE,
            ),
            ActionSpec("cancel", frozenset({Role.EMPLOYEE}), "Отозвать заявление", self.cancel),
        ]

    def submit(self, req: LeaveRequest, fields: FieldMap) -> Status:
        _apply_fields(req, fields)
        return Status.ON_MANAGER_REVIEW

    def cancel(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.CANCELLED


class OnManagerReview(State):
    code = Status.ON_MANAGER_REVIEW
    title = "На согласовании у руководителя"
    description = "Руководитель рассматривает заявление в срок 5 рабочих дней."

    def actions(self) -> list[ActionSpec]:
        return [
            ActionSpec("approve", frozenset({Role.MANAGER}), "Согласовать", self.approve),
            ActionSpec(
                "return_for_rework",
                frozenset({Role.MANAGER}),
                "Вернуть сотруднику на доработку",
                self.return_for_rework,
                comment_required=True,
            ),
            ActionSpec(
                "reject",
                frozenset({Role.MANAGER}),
                "Отказать",
                self.reject,
                comment_required=True,
            ),
            ActionSpec(
                "expire",
                frozenset({Role.SYSTEM}),
                "Закрыть по истечении срока согласования",
                self.expire,
            ),
            ActionSpec("cancel", frozenset({Role.EMPLOYEE}), "Отозвать заявление", self.cancel),
        ]

    def approve(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.ON_HR_CHECK

    def return_for_rework(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.DRAFT

    def reject(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.REJECTED

    def expire(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.EXPIRED

    def cancel(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.CANCELLED


class OnHrCheck(State):
    code = Status.ON_HR_CHECK
    title = "На проверке в кадровой службе"
    description = "Кадровая служба сверяет запрошенные дни с остатком отпуска."

    def actions(self) -> list[ActionSpec]:
        balance = frozenset({"available_days"})
        return [
            ActionSpec(
                "approve",
                frozenset({Role.HR}),
                "Подтвердить, что дней достаточно, и передать на оформление",
                self.approve,
                allowed_fields=balance,
            ),
            ActionSpec(
                "reject",
                frozenset({Role.HR}),
                "Отказать: дней отпуска недостаточно",
                self.reject,
                allowed_fields=balance,
                comment_required=True,
            ),
            ActionSpec("cancel", frozenset({Role.EMPLOYEE}), "Отозвать заявление", self.cancel),
        ]

    def approve(self, req: LeaveRequest, fields: FieldMap) -> Status:
        _apply_fields(req, fields)
        if req.days_count > req.available_days:
            raise ConditionNotMet(
                f"Недостаточно дней отпуска: запрошено {req.days_count}, "
                f"доступно {req.available_days}"
            )
        req.hr_order_done = False
        req.accounting_calc_done = False
        return Status.ON_PROCESSING

    def reject(self, req: LeaveRequest, fields: FieldMap) -> Status:
        _apply_fields(req, fields)
        if req.days_count <= req.available_days:
            raise ConditionNotMet(
                f"Дней достаточно (запрошено {req.days_count}, доступно {req.available_days}): "
                "отказ по этой причине невозможен"
            )
        return Status.REJECTED

    def cancel(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.CANCELLED


class OnProcessing(State):
    code = Status.ON_PROCESSING
    title = "В оформлении"
    description = (
        "Параллельно: кадровая служба оформляет приказ, бухгалтерия рассчитывает отпускные."
    )

    def actions(self) -> list[ActionSpec]:
        return [
            ActionSpec(
                "issue_order",
                frozenset({Role.HR}),
                "Оформить приказ об отпуске",
                self.issue_order,
                allowed_fields=frozenset({"order_number"}),
                required_fields=frozenset({"order_number"}),
            ),
            ActionSpec(
                "calculate_pay",
                frozenset({Role.ACCOUNTING}),
                "Рассчитать отпускные",
                self.calculate_pay,
                allowed_fields=frozenset({"vacation_pay"}),
                required_fields=frozenset({"vacation_pay"}),
            ),
            ActionSpec("cancel", frozenset({Role.EMPLOYEE}), "Отозвать заявление", self.cancel),
        ]

    @staticmethod
    def _next(req: LeaveRequest) -> Status:
        """Статус меняется, только когда завершены обе параллельные ветви."""
        if req.hr_order_done and req.accounting_calc_done:
            return Status.AWAITING_ACK
        return Status.ON_PROCESSING

    def issue_order(self, req: LeaveRequest, fields: FieldMap) -> Status:
        if req.hr_order_done:
            raise InvalidState("Приказ уже оформлен")
        req.order_number = fields["order_number"]
        req.hr_order_done = True
        return self._next(req)

    def calculate_pay(self, req: LeaveRequest, fields: FieldMap) -> Status:
        if req.accounting_calc_done:
            raise InvalidState("Отпускные уже рассчитаны")
        req.vacation_pay = fields["vacation_pay"]
        req.accounting_calc_done = True
        return self._next(req)

    def cancel(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.CANCELLED


class AwaitingAck(State):
    code = Status.AWAITING_ACK
    title = "Ожидает ознакомления сотрудника"
    description = "Приказ оформлен, сотрудник должен ознакомиться с ним в течение 3 рабочих дней."

    def actions(self) -> list[ActionSpec]:
        return [
            ActionSpec(
                "acknowledge",
                frozenset({Role.EMPLOYEE}),
                "Ознакомиться с приказом",
                self.acknowledge,
            ),
            ActionSpec(
                "expire",
                frozenset({Role.SYSTEM}),
                "Закрыть по истечении срока ознакомления",
                self.expire,
            ),
            ActionSpec("cancel", frozenset({Role.EMPLOYEE}), "Отозвать заявление", self.cancel),
        ]

    def acknowledge(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.COMPLETED

    def expire(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.EXPIRED

    def cancel(self, req: LeaveRequest, fields: FieldMap) -> Status:
        return Status.CANCELLED


class _FinalState(State):
    """Конечное состояние: действий нет."""

    def actions(self) -> list[ActionSpec]:
        return []


class Completed(_FinalState):
    code = Status.COMPLETED
    title = "Отпуск оформлен"
    description = "Приказ оформлен, отпускные рассчитаны, сотрудник ознакомлен."


class Rejected(_FinalState):
    code = Status.REJECTED
    title = "Отказано"
    description = "Руководитель или кадровая служба отказали в предоставлении отпуска."


class Expired(_FinalState):
    code = Status.EXPIRED
    title = "Закрыто по сроку"
    description = "Заявление закрыто системой из-за истечения срока согласования или ознакомления."


class Cancelled(_FinalState):
    code = Status.CANCELLED
    title = "Отозвано сотрудником"
    description = "Сотрудник отозвал заявление до завершения оформления."


_STATE_CLASSES: tuple[type[State], ...] = (
    Draft,
    OnManagerReview,
    OnHrCheck,
    OnProcessing,
    AwaitingAck,
    Completed,
    Rejected,
    Expired,
    Cancelled,
)
STATES: dict[str, type[State]] = {cls.code.value: cls for cls in _STATE_CLASSES}


def get_state(status: str) -> State:
    """Восстанавливает объект состояния по значению status."""
    try:
        return STATES[status]()
    except KeyError:
        raise ValueError(f"Неизвестный статус: {status}") from None
