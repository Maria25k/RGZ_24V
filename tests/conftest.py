import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import Base, get_engine
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def _schema():
    """Схему обычно создаёт scripts.create_schema; create_all безопасен при повторе."""
    Base.metadata.create_all(get_engine())


@pytest.fixture(autouse=True)
def _clean_db(_schema):
    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE leave_request_history, leave_requests"))


@pytest.fixture
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def headers(role: str, actor: str | None = None) -> dict[str, str]:
    return {"X-Role": role, "X-Actor": actor or f"{role}-user"}


@pytest.fixture
def payload():
    return {
        "employee_name": "Иванов Иван",
        "department": "Отдел продаж",
        "vacation_type": "annual",
        "start_date": "2027-01-11",
        "end_date": "2027-01-24",  # 14 дней
        "available_days": 20,
    }


@pytest.fixture
def make_request(client, payload):
    def _make(**overrides):
        resp = client.post(
            "/api/v1/leave-requests", json={**payload, **overrides}, headers=headers("employee")
        )
        assert resp.status_code == 201, resp.text
        return resp.json()

    return _make
