
"""Проверка корректности и ожидаемого поведения."""

import json
import tempfile
import unittest

from pathlib import Path

from src.school.failures import PermanentAnalysisError
from src.school.lab4_plugin_demo import (
    FailingPlugin,
    WorkingPlugin,
)
from src.school.lab4_workflow import (
    SAMPLE,
    run_workflow,
)


class TestLab4ReleaseContract(unittest.TestCase):

    def test_packaged_example_exists(self):
        self.assertTrue(SAMPLE.is_file())

        data = json.loads(
            SAMPLE.read_text(encoding="utf-8")
        )

        self.assertIsInstance(data, dict)

    def test_working_plugin_contract(self):
        plugin = WorkingPlugin()

        result = plugin()

        self.assertIsInstance(result, dict)
        self.assertIn("rubric_feedback", result)
        self.assertIn("review_required", result)

    def test_failing_plugin_contract(self):
        plugin = FailingPlugin()

        with self.assertRaises(
            PermanentAnalysisError
        ) as context:
            plugin()

        self.assertEqual(
            context.exception.error_code,
            "PLUGIN_INVALID_DATA",
        )

        self.assertEqual(plugin.calls, 1)

    def test_complete_workflow_with_packaged_example(self):
        with tempfile.TemporaryDirectory() as folder:
            database = (
                Path(folder) / "release_test.sqlite3"
            )

            result = run_workflow(database)

            self.assertEqual(
                result["status"],
                "succeeded",
            )

            self.assertTrue(result["report_saved"])

            self.assertEqual(
                result["teacher_decisions"],
                1,
            )


if __name__ == "__main__":
    unittest.main()
