from app.constants import Status
from app.states import STATES, get_state


def _targets(code):
    """Возможные новые состояния из code (прогоном обработчиков на «пустой» заявке)."""
    from datetime import date

    from app.models import LeaveRequest

    result = set()
    for spec in get_state(code).actions():
        for hr_done, acc_done in ((False, False), (True, True), (False, True), (True, False)):
            req = LeaveRequest(
                status=code,
                start_date=date(2027, 1, 1),
                end_date=date(2027, 1, 5),
                days_count=5,
                available_days=10,
                hr_order_done=hr_done,
                accounting_calc_done=acc_done,
            )
            fields = {"order_number": "1", "vacation_pay": 1}
            for available in (10, 1):
                req.available_days = available
                try:
                    result.add(spec.handler(req, dict(fields)).value)
                except Exception:  # noqa: BLE001 - условие не выполнено, пробуем другие данные
                    continue
    return result


def test_state_model_is_consistent():
    assert set(STATES) == {s.value for s in Status}
    finals = {c for c in STATES if get_state(c).is_final}
    assert len(finals) >= 3 and len(STATES) >= 7
    graph = {c: _targets(c) for c in STATES}
    assert all(not graph[c] for c in finals)

    reachable, stack = set(), [Status.DRAFT.value]
    while stack:
        cur = stack.pop()
        if cur not in reachable:
            reachable.add(cur)
            stack.extend(graph[cur])
    assert reachable == set(STATES)  # все состояния достижимы из начального

    for code in set(STATES) - finals:  # из каждого неконечного есть путь к конечному
        seen, stack = set(), [code]
        while stack:
            cur = stack.pop()
            if cur not in seen:
                seen.add(cur)
                stack.extend(graph[cur])
        assert seen & finals
