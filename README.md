# Управление отпусками (РГЗ, вариант 24)

[![pipeline](https://github.com/OWNER/REPO/actions/workflows/pipeline.yml/badge.svg)](https://github.com/OWNER/REPO/actions/workflows/pipeline.yml)

Учебная модель процесса «Заявление на отпуск»: сотрудник → руководитель → кадровая служба →
(параллельно) приказ и расчёт отпускных → ознакомление сотрудника.
Стек: Python 3.12, FastAPI, SQLAlchemy 2.x, PostgreSQL 16, Docker, GitHub Actions.

> Замените `OWNER/REPO` в бейдже на свой репозиторий.

## Запуск в Docker

```bash
cp .env.example .env          # задайте POSTGRES_PASSWORD
docker compose up -d --build  # db -> migrate (создаёт схему) -> app
curl http://localhost:8000/health
```

Документация API (Swagger): http://localhost:8000/docs. Остановить: `docker compose down` (`-v` — удалить данные).

## Локальная разработка и тесты

```bash
pip install -r requirements-dev.txt
export POSTGRES_PASSWORD=... POSTGRES_HOST=localhost   # PostgreSQL 16 на localhost:5432,
export POSTGRES_USER=vacation POSTGRES_DB=vacation     # либо DATABASE_URL=postgresql+psycopg://...
python -m scripts.create_schema
ruff check .
pytest
```

## Роли и заголовки

`X-Role`: `employee`, `manager`, `hr`, `accounting`, `system`. `X-Actor` — имя исполнителя
(по умолчанию равно роли; кириллицу передавайте в percent-encoding, например `%D0%98%D0%B2%D0%B0%D0%BD`).

## Пример сценария

```bash
H='-H Content-Type:application/json'
ID=$(curl -s -X POST localhost:8000/api/v1/leave-requests $H -H 'X-Role: employee' -H 'X-Actor: Ivanov' \
  -d '{"employee_name":"Иванов Иван","department":"Продажи","vacation_type":"annual","start_date":"2027-01-11","end_date":"2027-01-24","available_days":20}' | jq -r .id)
curl -s -X POST localhost:8000/api/v1/leave-requests/$ID/actions/submit $H -H 'X-Role: employee'
curl -s -X POST localhost:8000/api/v1/leave-requests/$ID/actions/approve $H -H 'X-Role: manager'
curl -s -X POST localhost:8000/api/v1/leave-requests/$ID/actions/approve $H -H 'X-Role: hr'
curl -s -X POST localhost:8000/api/v1/leave-requests/$ID/actions/issue_order $H -H 'X-Role: hr' -d '{"order_number":"П-15"}'
curl -s -X POST localhost:8000/api/v1/leave-requests/$ID/actions/calculate_pay $H -H 'X-Role: accounting' -d '{"vacation_pay":41234.50}'
curl -s -X POST localhost:8000/api/v1/leave-requests/$ID/actions/acknowledge $H -H 'X-Role: employee'
curl -s localhost:8000/api/v1/leave-requests/$ID/history
```

## Эндпоинты

| Метод и путь | Назначение |
|---|---|
| `POST /api/v1/leave-requests` | создать заявление (роль `employee`), 201 |
| `GET /api/v1/leave-requests/{id}` | получить заявление |
| `GET /api/v1/leave-requests` | список: `status` (несколько), `created_from`, `created_to`, `employee_name`, `department`, `vacation_type`, `start_date_from/to`, `limit` ≤ 100, `offset`; ответ с `total` |
| `GET /api/v1/leave-requests/{id}/actions` | действия роли из `X-Role` в текущем состоянии |
| `POST /api/v1/leave-requests/{id}/actions/{action}` | выполнить действие |
| `GET /api/v1/leave-requests/{id}/history` | история действий |
| `GET /health` | `SELECT 1` в БД; 503 при недоступной БД |

Ошибки: 404, 403, 409, 422 в формате `{"error": "<код>", "detail": "<описание>"}`.

## Документация

- `docs/leave_process.bpmn`, `docs/leave_process.png` — BPMN to-be (генератор `docs/build_bpmn.py`);
- `docs/states.dot`, `docs/state_diagram.png` — диаграмма состояний, `docs/transitions.md` — состояния и таблица переходов (генератор `docs/build_states.py`);
- `docs/pipeline_before.yml` — вариант конвейера «до» (последовательно, без кэша) для замера времени.

## Секреты

В Settings → Secrets and variables → Actions создайте секрет `POSTGRES_PASSWORD`.
