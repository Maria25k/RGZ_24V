"""Генератор документов модели состояний: states.dot, state_diagram.png, transitions.md.

Запуск: python docs/build_states.py (нужен установленный Graphviz: команда dot).
"""

import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))

STATES = [  # код, название, описание
    ("draft", "Черновик", "Сотрудник составляет заявление или дорабатывает его после возврата."),
    (
        "on_manager_review",
        "На согласовании у руководителя",
        "Руководитель рассматривает заявление в срок 5 рабочих дней.",
    ),
    (
        "on_hr_check",
        "На проверке в кадровой службе",
        "Кадровая служба сверяет запрошенные дни с остатком отпуска.",
    ),
    (
        "on_processing",
        "В оформлении",
        "Параллельно: кадровая служба оформляет приказ, бухгалтерия рассчитывает отпускные.",
    ),
    (
        "awaiting_ack",
        "Ожидает ознакомления сотрудника",
        "Приказ оформлен, сотрудник должен ознакомиться с ним в течение 3 рабочих дней.",
    ),
    (
        "completed",
        "Отпуск оформлен",
        "Приказ оформлен, отпускные рассчитаны, сотрудник ознакомлен.",
    ),
    ("rejected", "Отказано", "Руководитель или кадровая служба отказали в предоставлении отпуска."),
    (
        "expired",
        "Закрыто по сроку",
        "Заявление закрыто системой из-за истечения срока согласования или ознакомления.",
    ),
    ("cancelled", "Отозвано сотрудником", "Сотрудник отозвал заявление до завершения оформления."),
]
INITIAL, FINALS = "draft", {"completed", "rejected", "expired", "cancelled"}

# текущее состояние, действие, роль, условие, новое состояние
T = [
    ("draft", "submit", "employee", "", "on_manager_review"),
    ("draft", "cancel", "employee", "", "cancelled"),
    ("on_manager_review", "approve", "manager", "", "on_hr_check"),
    ("on_manager_review", "return_for_rework", "manager", "указан comment", "draft"),
    ("on_manager_review", "reject", "manager", "указан comment", "rejected"),
    ("on_manager_review", "expire", "system", "истёк срок 5 рабочих дней", "expired"),
    ("on_manager_review", "cancel", "employee", "", "cancelled"),
    ("on_hr_check", "approve", "hr", "days_count <= available_days", "on_processing"),
    ("on_hr_check", "reject", "hr", "days_count > available_days", "rejected"),
    ("on_hr_check", "cancel", "employee", "", "cancelled"),
    ("on_processing", "issue_order", "hr", "accounting_calc_done = false", "on_processing"),
    ("on_processing", "issue_order", "hr", "accounting_calc_done = true", "awaiting_ack"),
    ("on_processing", "calculate_pay", "accounting", "hr_order_done = false", "on_processing"),
    ("on_processing", "calculate_pay", "accounting", "hr_order_done = true", "awaiting_ack"),
    ("on_processing", "cancel", "employee", "", "cancelled"),
    ("awaiting_ack", "acknowledge", "employee", "", "completed"),
    ("awaiting_ack", "expire", "system", "истёк срок 3 рабочих дня", "expired"),
    ("awaiting_ack", "cancel", "employee", "", "cancelled"),
]
FILL = {
    "draft": "#e8f0fe",
    "completed": "#d4edda",
    "rejected": "#f8d7da",
    "expired": "#fff3cd",
    "cancelled": "#e2e3e5",
}


def edge_label(action, cond):
    return f"{action} [{cond}]" if cond else action


def build_dot():
    o = [
        "digraph states {",
        '  rankdir=LR; fontname="DejaVu Sans"; nodesep=0.5; ranksep=1.1;',
        '  node [shape=box, style="rounded,filled", fillcolor=white, fontname="DejaVu Sans", '
        "fontsize=11];",
        '  edge [fontname="DejaVu Sans", fontsize=10];',
        '  start [shape=circle, label="", width=0.25, style=filled, fillcolor=black];',
        f'  start -> {INITIAL} [label="create"];',
    ]
    for code, title, _ in STATES:
        extra = ", peripheries=2" if code in FILL and code in FINALS else ""
        fill = FILL.get(code, "white")
        o.append(f'  {code} [label="{code}\\n{title}", fillcolor="{fill}"{extra}];')
    for src, act, _role, cond, dst in T:
        o.append(f'  {src} -> {dst} [label="{edge_label(act, cond)}"];')
    o.append("}")
    return "\n".join(o) + "\n"


def build_md():
    o = [
        "# Модель состояний: заявление на отпуск",
        "",
        "## Состояния",
        "",
        "| Код | Название | Описание | Тип |",
        "|---|---|---|---|",
    ]
    for code, title, desc in STATES:
        kind = (
            "начальное" if code == INITIAL else ("конечное" if code in FINALS else "промежуточное")
        )
        o.append(f"| `{code}` | {title} | {desc} | {kind} |")
    o += [
        "",
        "## Таблица переходов",
        "",
        "| № | Текущее состояние | Действие | Роль | Условие перехода | Новое состояние |",
        "|---|---|---|---|---|---|",
    ]
    for i, (src, act, role, cond, dst) in enumerate(T, 1):
        o.append(f"| {i} | `{src}` | `{act}` | `{role}` | {cond or '—'} | `{dst}` |")
    o += [
        "",
        "Создание заявления (`create`, роль `employee`) переводит сущность в `draft`; "
        "в истории `from_status` для этой записи пуст.",
        "",
        "## Параллельные ветви",
        "",
        "В состоянии `on_processing` ветви BPMN («Оформить приказ» у кадровой службы и "
        "«Рассчитать отпускные» у бухгалтерии) отражены полями `hr_order_done` и "
        "`accounting_calc_done`. Действия `issue_order` и `calculate_pay` выставляют свои "
        "поля; статус меняется на `awaiting_ack`, только когда обе ветви завершены.",
        "",
    ]
    return "\n".join(o)


if __name__ == "__main__":
    with open(os.path.join(HERE, "states.dot"), "w", encoding="utf-8") as f:
        f.write(build_dot())
    with open(os.path.join(HERE, "transitions.md"), "w", encoding="utf-8") as f:
        f.write(build_md())
    subprocess.run(
        [
            "dot",
            "-Tpng",
            "-Gdpi=130",
            os.path.join(HERE, "states.dot"),
            "-o",
            os.path.join(HERE, "state_diagram.png"),
        ],
        check=True,
    )
    print("OK")
