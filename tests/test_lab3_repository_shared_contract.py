"""Lab 3: meme contrat d'identifiants pour les deux repositories."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from src.school.parser import parse_submission
from src.school.repository import InMemorySubmissionRepository
from src.school.sqlite_submissions import SQLiteSubmissionRepository


SAMPLE = {
    "schema_version": 1,
    "submission_id": "contract-001",
    "student_id": "student-contract",
    "assignment_id": "course-001",
    "submitted_at": "2026-10-24T11:00:00+03:00",
    "text": "Synthetic example",
    "code": "print(1)",
    "template_id": None,
    "ai_declaration": {
        "used": False,
        "verified_by_student": True,
        "tool": None,
        "purpose": None,
    },
}


class TestLab3SharedRepositoryContract(unittest.TestCase):
    def test_in_memory_and_sqlite_satisfy_same_contract(self):
        item = parse_submission(SAMPLE)
        changed = replace(item, code="print(2)")

        with tempfile.TemporaryDirectory() as folder:
            repositories = (
                InMemorySubmissionRepository(),
                SQLiteSubmissionRepository(Path(folder) / "shared.sqlite3"),
            )
            for repo in repositories:
                with self.subTest(repository=type(repo).__name__):
                    self.assertEqual(repo.add(item), "accepted")
                    self.assertEqual(repo.add(item), "duplicate")
                    self.assertEqual(repo.add(changed), "conflict")
                    self.assertEqual(repo.count(), 1)
                    self.assertEqual(repo.get(item.submission_id), item)


if __name__ == "__main__":
    unittest.main()
