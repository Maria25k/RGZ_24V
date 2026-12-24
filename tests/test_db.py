import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.database import get_engine
from tests.conftest import headers


def test_history_is_append_only(client, make_request):
    make_request()
    with pytest.raises(DBAPIError), get_engine().begin() as conn:
        conn.execute(text("UPDATE leave_request_history SET comment = 'x'"))
    with pytest.raises(DBAPIError), get_engine().begin() as conn:
        conn.execute(text("DELETE FROM leave_request_history"))


def test_status_check_constraint(client, make_request):
    rid = make_request()["id"]
    with pytest.raises(DBAPIError), get_engine().begin() as conn:
        conn.execute(text("UPDATE leave_requests SET status = 'bogus' WHERE id = :i"), {"i": rid})


def test_unknown_route_uses_unified_error(client):
    resp = client.get("/nope", headers=headers("employee"))
    assert resp.status_code == 404
    assert set(resp.json()) == {"error", "detail"}
