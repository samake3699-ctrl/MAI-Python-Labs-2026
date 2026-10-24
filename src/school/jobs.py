
"""Modèle des tâches d'analyse pour le laboratoire 3."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"


ALLOWED_TRANSITIONS = {
    JobStatus.QUEUED: {JobStatus.RUNNING, JobStatus.CANCELLED},
    JobStatus.RUNNING: {
        JobStatus.SUCCEEDED,
        JobStatus.FAILED,
        JobStatus.TIMED_OUT,
        JobStatus.CANCELLED,
    },
}


@dataclass(slots=True)
class AnalysisJob:
    job_id: str
    submission_id: str
    submission_hash: str
    analyzer_id: str
    config_hash: str
    attempt_no: int = 1
    status: JobStatus = JobStatus.QUEUED
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        required = (
            self.job_id,
            self.submission_id,
            self.submission_hash,
            self.analyzer_id,
            self.config_hash,
        )

        if any(
            not isinstance(value, str) or not value.strip()
            for value in required
        ):
            raise ValueError(
                "Chaque identifiant et hash doit être non vide"
            )

        if self.attempt_no < 1:
            raise ValueError("attempt_no doit être >= 1")

    def transition(
        self,
        new_status: JobStatus,
        *,
        error: str | None = None,
    ) -> None:
        """Changer de statut selon les transitions autorisées."""

        if new_status not in ALLOWED_TRANSITIONS.get(
            self.status, set()
        ):
            raise ValueError(
                f"Transition interdite : "
                f"{self.status.value} -> {new_status.value}"
            )

        now = datetime.now(timezone.utc)

        if new_status is JobStatus.RUNNING:
            self.started_at = now
        else:
            self.finished_at = now

        self.status = new_status
        self.error = error
