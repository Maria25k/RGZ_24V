# Модель состояний: заявление на отпуск

## Состояния

| Код | Название | Описание | Тип |
|---|---|---|---|
| `draft` | Черновик | Сотрудник составляет заявление или дорабатывает его после возврата. | начальное |
| `on_manager_review` | На согласовании у руководителя | Руководитель рассматривает заявление в срок 5 рабочих дней. | промежуточное |
| `on_hr_check` | На проверке в кадровой службе | Кадровая служба сверяет запрошенные дни с остатком отпуска. | промежуточное |
| `on_processing` | В оформлении | Параллельно: кадровая служба оформляет приказ, бухгалтерия рассчитывает отпускные. | промежуточное |
| `awaiting_ack` | Ожидает ознакомления сотрудника | Приказ оформлен, сотрудник должен ознакомиться с ним в течение 3 рабочих дней. | промежуточное |
| `completed` | Отпуск оформлен | Приказ оформлен, отпускные рассчитаны, сотрудник ознакомлен. | конечное |
| `rejected` | Отказано | Руководитель или кадровая служба отказали в предоставлении отпуска. | конечное |
| `expired` | Закрыто по сроку | Заявление закрыто системой из-за истечения срока согласования или ознакомления. | конечное |
| `cancelled` | Отозвано сотрудником | Сотрудник отозвал заявление до завершения оформления. | конечное |

## Таблица переходов

| № | Текущее состояние | Действие | Роль | Условие перехода | Новое состояние |
|---|---|---|---|---|---|
| 1 | `draft` | `submit` | `employee` | — | `on_manager_review` |
| 2 | `draft` | `cancel` | `employee` | — | `cancelled` |
| 3 | `on_manager_review` | `approve` | `manager` | — | `on_hr_check` |
| 4 | `on_manager_review` | `return_for_rework` | `manager` | указан comment | `draft` |
| 5 | `on_manager_review` | `reject` | `manager` | указан comment | `rejected` |
| 6 | `on_manager_review` | `expire` | `system` | истёк срок 5 рабочих дней | `expired` |
| 7 | `on_manager_review` | `cancel` | `employee` | — | `cancelled` |
| 8 | `on_hr_check` | `approve` | `hr` | days_count <= available_days | `on_processing` |
| 9 | `on_hr_check` | `reject` | `hr` | days_count > available_days | `rejected` |
| 10 | `on_hr_check` | `cancel` | `employee` | — | `cancelled` |
| 11 | `on_processing` | `issue_order` | `hr` | accounting_calc_done = false | `on_processing` |
| 12 | `on_processing` | `issue_order` | `hr` | accounting_calc_done = true | `awaiting_ack` |
| 13 | `on_processing` | `calculate_pay` | `accounting` | hr_order_done = false | `on_processing` |
| 14 | `on_processing` | `calculate_pay` | `accounting` | hr_order_done = true | `awaiting_ack` |
| 15 | `on_processing` | `cancel` | `employee` | — | `cancelled` |
| 16 | `awaiting_ack` | `acknowledge` | `employee` | — | `completed` |
| 17 | `awaiting_ack` | `expire` | `system` | истёк срок 3 рабочих дня | `expired` |
| 18 | `awaiting_ack` | `cancel` | `employee` | — | `cancelled` |

Создание заявления (`create`, роль `employee`) переводит сущность в `draft`; в истории `from_status` для этой записи пуст.

## Параллельные ветви

В состоянии `on_processing` ветви BPMN («Оформить приказ» у кадровой службы и «Рассчитать отпускные» у бухгалтерии) отражены полями `hr_order_done` и `accounting_calc_done`. Действия `issue_order` и `calculate_pay` выставляют свои поля; статус меняется на `awaiting_ack`, только когда обе ветви завершены.
