"""FastAPI-приложение «Управление отпусками»."""

import uuid
from datetime import date, datetime
from typing import Annotated
from urllib.parse import unquote

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import service
from app.constants import Role
from app.database import get_db
from app.errors import AppError, Forbidden
from app.schemas import (
    ActionInfo,
    ActionRequest,
    AvailableActions,
    HistoryItem,
    LeaveRequestCreate,
    LeaveRequestList,
    LeaveRequestOut,
)

app = FastAPI(
    title="Управление отпусками",
    description="Учебная модель процесса согласования и оформления отпуска.",
    version="1.0.0",
)

API = "/api/v1/leave-requests"


def _error(status_code: int, error: str, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": error, "detail": detail})


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return _error(exc.status_code, exc.error, exc.detail)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    parts = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"] if p not in ("body",))
        parts.append(f"{loc}: {err['msg']}" if loc else err["msg"])
    return _error(422, "validation_error", "; ".join(parts))


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    names = {404: "not_found", 405: "method_not_allowed"}
    return _error(exc.status_code, names.get(exc.status_code, "http_error"), str(exc.detail))


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    return _error(500, "internal_error", "Внутренняя ошибка сервера")


def get_role(x_role: Annotated[str | None, Header()] = None) -> Role:
    if not x_role:
        raise Forbidden("Не передан заголовок X-Role")
    try:
        return Role(x_role.strip().lower())
    except ValueError:
        allowed = ", ".join(r.value for r in Role)
        raise Forbidden(f"Неизвестная роль '{x_role}'. Допустимые: {allowed}") from None


def get_actor(
    role: Annotated[Role, Depends(get_role)],
    x_actor: Annotated[str | None, Header()] = None,
) -> str:
    """Имя исполнителя; кириллицу можно передавать в виде %D0%98... (percent-encoding)."""
    name = unquote(x_actor).strip() if x_actor else ""
    return name or role.value


DbDep = Annotated[Session, Depends(get_db)]
RoleDep = Annotated[Role, Depends(get_role)]
ActorDep = Annotated[str, Depends(get_actor)]


@app.post(API, response_model=LeaveRequestOut, status_code=201, tags=["Заявления"])
def create_leave_request(data: LeaveRequestCreate, db: DbDep, role: RoleDep, actor: ActorDep):
    return service.create_request(db, data, role, actor)


@app.get(API, response_model=LeaveRequestList, tags=["Заявления"])
def list_leave_requests(
    db: DbDep,
    status: Annotated[list[str] | None, Query(description="Можно передать несколько раз")] = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    employee_name: str | None = None,
    department: str | None = None,
    vacation_type: str | None = None,
    start_date_from: date | None = None,
    start_date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = service.list_requests(
        db,
        statuses=status,
        created_from=created_from,
        created_to=created_to,
        employee_name=employee_name,
        department=department,
        vacation_type=vacation_type,
        start_date_from=start_date_from,
        start_date_to=start_date_to,
        limit=limit,
        offset=offset,
    )
    return LeaveRequestList(
        items=[LeaveRequestOut.model_validate(i) for i in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@app.get(API + "/{request_id}", response_model=LeaveRequestOut, tags=["Заявления"])
def get_leave_request(request_id: uuid.UUID, db: DbDep):
    return service.get_request(db, request_id)


@app.get(API + "/{request_id}/actions", response_model=AvailableActions, tags=["Действия"])
def get_available_actions(request_id: uuid.UUID, db: DbDep, role: RoleDep):
    status, specs = service.available_actions(db, request_id, role)
    return AvailableActions(
        status=status,
        role=role.value,
        actions=[ActionInfo(action=s.code, description=s.description) for s in specs],
    )


@app.post(API + "/{request_id}/actions/{action}", response_model=LeaveRequestOut, tags=["Действия"])
def run_action(
    request_id: uuid.UUID,
    action: str,
    db: DbDep,
    role: RoleDep,
    actor: ActorDep,
    payload: ActionRequest | None = None,
):
    return service.perform_action(db, request_id, action, role, actor, payload or ActionRequest())


@app.get(API + "/{request_id}/history", response_model=list[HistoryItem], tags=["Заявления"])
def get_history(request_id: uuid.UUID, db: DbDep):
    return service.get_history(db, request_id)


@app.get("/health", tags=["Служебное"])
def health(db: DbDep):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "db": "error",
                "error": "db_unavailable",
                "detail": "База данных недоступна",
            },
        )
    return {"status": "ok", "db": "ok"}
