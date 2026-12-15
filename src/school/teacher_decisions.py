
"""Пояснение к реализации компонента."""

from __future__ import annotations

import sqlite3

from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .sqlite_reports import SQLiteReportRepository


ALLOWED_OUTCOMES = {
    "no_issue",
    "needs_clarification",
    "policy_violation",
}


@dataclass(frozen=True)
class TeacherDecision:
    """Пояснение к реализации компонента."""

    decision_id: str
    report_id: str
    teacher_id: str
    outcome: str
    rationale: str

    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    def __post_init__(self):
        if not self.decision_id.strip():
            raise ValueError("decision_id obligatoire")

        if not self.report_id.strip():
            raise ValueError("report_id obligatoire")

        if not self.teacher_id.strip():
            raise ValueError("teacher_id obligatoire")

        if self.outcome not in ALLOWED_OUTCOMES:
            raise ValueError(
                f"Decision Неизвестная : {self.outcome}"
            )

        if (
            self.outcome == "policy_violation"
            and not self.rationale.strip()
        ):
            raise ValueError(
                "Для нарушения требуется непустое обоснование"
            )

        if (
            self.created_at.tzinfo is None
            or self.created_at.utcoffset() is None
        ):
            raise ValueError(
                "created_at должен содержать часовой пояс"
            )


class SQLiteTeacherDecisionRepository:
    """Пояснение к реализации компонента."""

    def __init__(self, database_path: str | Path):
        self.path = Path(database_path)

        # Формирование и сохранение результатов анализа.
        # Управление заданиями и ограничением конкурентного выполнения.
        SQLiteReportRepository(self.path)

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS
                    teacher_decisions (
                        decision_id TEXT PRIMARY KEY,

                        report_id TEXT NOT NULL
                            REFERENCES analysis_reports(job_id),

                        teacher_id TEXT NOT NULL
                            CHECK (length(trim(teacher_id)) > 0),

                        outcome TEXT NOT NULL
                            CHECK (
                                outcome IN (
                                    'no_issue',
                                    'needs_clarification',
                                    'policy_violation'
                                )
                            ),

                        rationale TEXT NOT NULL,

                        created_at TEXT NOT NULL,

                        CHECK (
                            outcome != 'policy_violation'
                            OR length(trim(rationale)) > 0
                        )
                    )
                """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=5,
        )

        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")

        return connection

    @staticmethod
    def _from_row(row: sqlite3.Row) -> TeacherDecision:
        return TeacherDecision(
            decision_id=row["decision_id"],
            report_id=row["report_id"],
            teacher_id=row["teacher_id"],
            outcome=row["outcome"],
            rationale=row["rationale"],
            created_at=datetime.fromisoformat(
                row["created_at"]
            ),
        )

    def add(self, decision: TeacherDecision) -> None:
        """Пояснение к реализации компонента."""

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    INSERT INTO teacher_decisions (
                        decision_id,
                        report_id,
                        teacher_id,
                        outcome,
                        rationale,
                        created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    decision.decision_id,
                    decision.report_id,
                    decision.teacher_id,
                    decision.outcome,
                    decision.rationale,
                    decision.created_at.isoformat(),
                ))

    def get(
        self,
        decision_id: str,
    ) -> TeacherDecision | None:
        """Пояснение к реализации компонента."""

        with closing(self._connect()) as connection:
            row = connection.execute("""
                SELECT *
                FROM teacher_decisions
                WHERE decision_id = ?
            """, (decision_id,)).fetchone()

        if row is None:
            return None

        return self._from_row(row)

    def list_for_report(
        self,
        report_id: str,
    ) -> list[TeacherDecision]:
        """Пояснение к реализации компонента."""

        with closing(self._connect()) as connection:
            rows = connection.execute("""
                SELECT *
                FROM teacher_decisions
                WHERE report_id = ?
                ORDER BY created_at, decision_id
            """, (report_id,)).fetchall()

        return [
            self._from_row(row)
            for row in rows
        ]

    def count(self) -> int:
        """Пояснение к реализации компонента."""

        with closing(self._connect()) as connection:
            return connection.execute("""
                SELECT COUNT(*)
                FROM teacher_decisions
            """).fetchone()[0]
