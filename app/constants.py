"""Справочники приложения: роли, статусы, виды отпуска."""

from enum import StrEnum


class Role(StrEnum):
    EMPLOYEE = "employee"  # Сотрудник
    MANAGER = "manager"  # Руководитель
    HR = "hr"  # Кадровая служба
    ACCOUNTING = "accounting"  # Бухгалтерия
    SYSTEM = "system"  # Система (автоматические шаги, в т. ч. по таймеру)


class Status(StrEnum):
    DRAFT = "draft"
    ON_MANAGER_REVIEW = "on_manager_review"
    ON_HR_CHECK = "on_hr_check"
    ON_PROCESSING = "on_processing"
    AWAITING_ACK = "awaiting_ack"
    COMPLETED = "completed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class VacationType(StrEnum):
    ANNUAL = "annual"  # ежегодный оплачиваемый
    ADDITIONAL = "additional"  # дополнительный оплачиваемый
    UNPAID = "unpaid"  # без сохранения заработной платы
    STUDY = "study"  # учебный


ALL_STATUSES = tuple(s.value for s in Status)
ALL_VACATION_TYPES = tuple(t.value for t in VacationType)
