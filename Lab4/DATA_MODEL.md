# Схема данных и состояния задачи — ЛР № 4

## 1. Логическая схема

```text
Submission (student_id, assignment_id, ai_declaration, ...)
      |
      | submission_id
      v
AnalysisJob (job_id, submission_id, analyzer_id, status, ...)
      |                                  |
      | job_id                           | job_id
      v                                  v
AnalysisReport (canonical)       JobAttempt (0..N)
      |
      | report_id = job_id в реализации ЛР 3/4
      v
TeacherDecision (0..N, решения преподавателя)
```

*Это логическая схема.* Точные SQL-определения таблиц создаются модулями `sqlite_submissions.py`, `sqlite_jobs.py`, `sqlite_reports.py`, `sqlite_attempts.py` и `teacher_decisions.py`. Для просмотра физической схемы примените:

```powershell
@'
import sqlite3
from contextlib import closing
with closing(sqlite3.connect("data/lab4/end_to_end_demo.sqlite3")) as conn:
    for name, sql in conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type = 'table' ORDER BY name"
    ):
        print(name, "\n", sql, "\n")
'@ | python -
```

## 2. Таблицы, связанные с надёжностью

- `jobs`: конечный автомат задач; данные сохраняются между процессами.
- `analysis_reports`: канонический итоговый отчёт, максимум один для одного `job_id`; запись успешного статуса и отчёта транзакционная.
- `job_attempts`: `(job_id, attempt_no)` как составной идентификатор; `correlation_id`, `analyzer_version`, `status`, `started_at`, `finished_at`, `duration_ms`, `error_code`.
- `teacher_decisions`: отдельный `decision_id` (PK), `report_id` (FK на `analysis_reports(job_id)`), `teacher_id`, `outcome`, `rationale`, `created_at`. Для `policy_violation` мотив обязателен. Множество решений для одного отчёта сохраняется как история.

## 3. Состояния `AnalysisJob`

Используются: `queued`, `running`, `succeeded`, `failed`, `cancelled`, `timed_out`. Типичный успешный путь: `queued → running → succeeded`; при ошибке: `queued → running → failed`. Отмена и тайм-аут проверяются отдельными тестами (`tests/`). Для точного перечня разрешённых переходов смотрите `src/school/jobs.py`; не все переходы между шестью состояниями разрешены.

## 4. Восстановление

При аварии журнал может содержать `running` попытки. В режиме восстановления без активных работников они отмечаются как `interrupted`, а незавершённые задачи переводятся в `failed`. Это не повторный расчёт; канонический отчёт не перезаписывается. Восстановление выполняется отдельно от исполнения задач.

## 5. Результаты анализа и решение человека

`AnalysisReport` не содержит окончательного заключения о нарушении. Разные `TeacherDecision` сохраняются независимо; профессор может запросить объяснения или признать отсутствие проблемы. Учебный CLI не подтверждает, что `teacher_id` принадлежит фактическому пользователю.
