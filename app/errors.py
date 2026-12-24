"""Прикладные ошибки с кодами ответа HTTP и единым форматом тела."""


class AppError(Exception):
    status_code = 500
    error = "internal_error"

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class NotFound(AppError):
    status_code = 404
    error = "not_found"


class Forbidden(AppError):
    status_code = 403
    error = "forbidden"


class InvalidState(AppError):
    status_code = 409
    error = "invalid_state"


class ConditionNotMet(AppError):
    status_code = 422
    error = "condition_not_met"


class ValidationFailed(AppError):
    status_code = 422
    error = "validation_error"
