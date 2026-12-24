from tests.conftest import headers

API = "/api/v1/leave-requests"


def act(client, rid, action, role, body=None):
    return client.post(f"{API}/{rid}/actions/{action}", json=body or {}, headers=headers(role))


def test_health_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 500
    assert resp.json() == {"status": "ok", "db": "ok"}


def test_create_request(client, payload):
    resp = client.post(
        API, json=payload, headers=headers("employee", "%D0%98%D0%B2%D0%B0%D0%BD%D0%BE%D0%B2")
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "draft"
    assert body["number"].startswith("VAC-")
    assert body["days_count"] == 14
    assert body["hr_order_done"] is False and body["accounting_calc_done"] is False

    history = client.get(f"{API}/{body['id']}/history").json()
    assert len(history) == 1
    assert history[0]["action"] == "create"
    assert history[0]["from_status"] is None and history[0]["to_status"] == "draft"
    assert history[0]["actor"] == "Иванов" and history[0]["actor_role"] == "employee"


def test_create_validates_input_with_unified_error(client, payload):
    payload["end_date"] = "2026-12-01"
    resp = client.post(API, json=payload, headers=headers("employee"))
    assert resp.status_code == 422
    assert resp.json()["error"] == "validation_error"
    assert "detail" in resp.json()


def test_get_not_found(client):
    resp = client.get(f"{API}/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404
    assert resp.json()["error"] == "not_found"


def test_action_submit_changes_status_and_writes_history(client, make_request):
    rid = make_request()["id"]
    resp = act(client, rid, "submit", "employee", {"comment": "Прошу отпуск"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "on_manager_review"
    history = client.get(f"{API}/{rid}/history").json()
    assert [h["action"] for h in history] == ["create", "submit"]
    assert history[1]["from_status"] == "draft"
    assert history[1]["comment"] == "Прошу отпуск"


def test_action_not_allowed_in_state_returns_409(client, make_request):
    rid = make_request()["id"]
    resp = act(client, rid, "approve", "manager")  # заявление ещё в черновике
    assert resp.status_code == 409
    assert resp.json()["error"] == "invalid_state"


def test_action_wrong_role_returns_403(client, make_request):
    rid = make_request()["id"]
    resp = act(client, rid, "submit", "hr")
    assert resp.status_code == 403
    assert resp.json()["error"] == "forbidden"
    assert client.post(f"{API}/{rid}/actions/submit", json={}).status_code == 403  # нет X-Role


def test_available_actions_depend_on_role(client, make_request):
    rid = make_request()["id"]
    act(client, rid, "submit", "employee")
    manager = client.get(f"{API}/{rid}/actions", headers=headers("manager")).json()
    assert {a["action"] for a in manager["actions"]} == {"approve", "return_for_rework", "reject"}
    system = client.get(f"{API}/{rid}/actions", headers=headers("system")).json()
    assert [a["action"] for a in system["actions"]] == ["expire"]
    hr = client.get(f"{API}/{rid}/actions", headers=headers("hr")).json()
    assert hr["actions"] == []


def test_return_for_rework_requires_comment_and_allows_resubmit(client, make_request):
    rid = make_request()["id"]
    act(client, rid, "submit", "employee")
    assert act(client, rid, "return_for_rework", "manager").status_code == 422
    resp = act(client, rid, "return_for_rework", "manager", {"comment": "Измените даты"})
    assert resp.json()["status"] == "draft"
    resp = act(
        client, rid, "submit", "employee", {"start_date": "2027-02-01", "end_date": "2027-02-07"}
    )
    assert resp.json()["status"] == "on_manager_review"
    assert resp.json()["days_count"] == 7


def test_hr_condition_not_met_returns_422(client, make_request):
    rid = make_request(available_days=5)["id"]  # запрошено 14 дней
    act(client, rid, "submit", "employee")
    act(client, rid, "approve", "manager")
    resp = act(client, rid, "approve", "hr")
    assert resp.status_code == 422
    assert resp.json()["error"] == "condition_not_met"
    assert client.get(f"{API}/{rid}").json()["status"] == "on_hr_check"  # откат транзакции
    resp = act(client, rid, "reject", "hr", {"comment": "Не хватает дней"})
    assert resp.json()["status"] == "rejected"


def test_full_happy_path_with_parallel_branches(client, make_request):
    rid = make_request()["id"]
    act(client, rid, "submit", "employee")
    act(client, rid, "approve", "manager")
    assert act(client, rid, "approve", "hr").json()["status"] == "on_processing"

    assert act(client, rid, "issue_order", "hr").status_code == 422  # нужен order_number
    resp = act(client, rid, "issue_order", "hr", {"order_number": "П-15/2027"})
    assert resp.json()["status"] == "on_processing"
    assert resp.json()["hr_order_done"] is True
    assert act(client, rid, "issue_order", "hr", {"order_number": "X"}).status_code == 409

    resp = act(client, rid, "calculate_pay", "accounting", {"vacation_pay": 41234.5})
    assert resp.json()["status"] == "awaiting_ack"
    assert resp.json()["vacation_pay"] == 41234.5

    assert act(client, rid, "acknowledge", "employee").json()["status"] == "completed"
    assert act(client, rid, "cancel", "employee").status_code == 409  # конечное состояние
    history = client.get(f"{API}/{rid}/history").json()
    assert history[-1]["to_status"] == "completed"
    assert len(history) == 7


def test_expire_by_system_and_cancel_from_several_states(client, make_request):
    first = make_request()["id"]
    act(client, first, "submit", "employee")
    assert act(client, first, "expire", "system").json()["status"] == "expired"

    second = make_request()["id"]
    assert act(client, second, "cancel", "employee").json()["status"] == "cancelled"
    third = make_request()["id"]
    act(client, third, "submit", "employee")
    assert act(client, third, "cancel", "employee").json()["status"] == "cancelled"


def test_list_filters_pagination_and_sorting(client, make_request):
    make_request(employee_name="Петров Пётр", department="Бухгалтерия")
    second = make_request(employee_name="Сидоров Сидор")
    act(client, second["id"], "submit", "employee")
    make_request()

    body = client.get(API, params={"limit": 2}).json()
    assert body["total"] == 3 and len(body["items"]) == 2
    created = [i["created_at"] for i in body["items"]]
    assert created == sorted(created, reverse=True)

    assert client.get(API, params={"status": ["on_manager_review"]}).json()["total"] == 1
    both = client.get(API, params={"status": ["draft", "on_manager_review"]}).json()
    assert both["total"] == 3
    assert client.get(API, params={"department": "Бухгалтерия"}).json()["total"] == 1
    assert client.get(API, params={"employee_name": "петров"}).json()["total"] == 1
    assert client.get(API, params={"limit": 101}).status_code == 422
    assert client.get(API, params={"status": "nope"}).status_code == 422
