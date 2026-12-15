
"""Проверка корректности и ожидаемого поведения."""

import tempfile
import unittest

from pathlib import Path

from src.school.jobs import AnalysisJob, JobStatus
from src.school.sqlite_jobs import SQLiteJobRepository
from src.school.sqlite_reports import SQLiteReportRepository
from src.school.recovery import recover_interrupted_jobs


class SimulatedCrash(RuntimeError):
    """Проверка корректности и ожидаемого поведения."""
    pass


class TestCrashWindows(unittest.TestCase):

    def create_running_job(self, database):
        jobs = SQLiteJobRepository(database)
        reports = SQLiteReportRepository(database)

        job = AnalysisJob(
            job_id="crash-job-001",
            submission_id="crash-sub-001",
            submission_hash="crash-hash",
            analyzer_id="demo",
            config_hash="config-v1",
        )

        jobs.add(job)

        job.transition(JobStatus.RUNNING)
        jobs.update_status(job)

        return jobs, reports, job

    def test_crash_before_report_save(self):
        """Восстановление состояния после прерывания."""

        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "crash1.sqlite3"

            jobs, reports, job = self.create_running_job(
                database
            )

            def interrupted_operation():
                result = {"score": 0.80}

                # Пояснение к реализации компонента.
                # Формирование и сохранение результатов анализа.
                raise SimulatedCrash(
                    "Crash before report save"
                )

            with self.assertRaises(SimulatedCrash):
                interrupted_operation()

            self.assertEqual(
                jobs.get(job.job_id).status,
                JobStatus.RUNNING,
            )

            self.assertIsNone(
                reports.get(job.job_id)
            )

            recovery = recover_interrupted_jobs(database)

            self.assertEqual(
                recovery["running_recovered"], 1
            )

            self.assertEqual(
                jobs.get(job.job_id).status,
                JobStatus.FAILED,
            )

            self.assertIsNone(
                reports.get(job.job_id)
            )

    def test_crash_after_save_before_confirmation(self):
        """Восстановление состояния после прерывания."""

        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "crash2.sqlite3"

            jobs, reports, job = self.create_running_job(
                database
            )

            result = {"score": 0.90}

            def interrupted_operation():
                # Формирование и сохранение результатов анализа.
                # Пояснение к реализации компонента.
                reports.complete_success(
                    job.job_id,
                    result,
                )

                # Формирование и сохранение результатов анализа.
                # Пояснение к реализации компонента.
                # Пояснение к реализации компонента.
                raise SimulatedCrash(
                    "Crash after commit"
                )

            with self.assertRaises(SimulatedCrash):
                interrupted_operation()

            self.assertEqual(
                reports.count(), 1
            )

            self.assertEqual(
                jobs.get(job.job_id).status,
                JobStatus.SUCCEEDED,
            )

            # Восстановление состояния после прерывания.
            recovery = recover_interrupted_jobs(database)

            self.assertEqual(
                recovery["running_recovered"], 0
            )

            self.assertEqual(
                reports.count(), 1
            )

            self.assertEqual(
                reports.get(job.job_id)["result"]["score"],
                0.90,
            )

            # Повторная запись не должна
            # Формирование и сохранение результатов анализа.
            with self.assertRaises(ValueError):
                reports.complete_success(
                    job.job_id,
                    result,
                )

            self.assertEqual(
                reports.count(), 1
            )


if __name__ == "__main__":
    unittest.main()
