
import unittest

from src.school.failures import (
    AnalysisFailure,
    PermanentAnalysisError,
    TransientAnalysisError,
)


class TestAnalysisFailures(unittest.TestCase):

    def test_permanent_error(self):
        error = PermanentAnalysisError(
            "JSON invalide",
            "INVALID_SCHEMA"
        )

        self.assertEqual(error.error_code, "INVALID_SCHEMA")
        self.assertEqual(str(error), "JSON invalide")
        self.assertIsInstance(error, AnalysisFailure)

    def test_transient_error(self):
        error = TransientAnalysisError(
            "Base de donnees occupee",
            "DB_BUSY"
        )

        self.assertEqual(error.error_code, "DB_BUSY")
        self.assertIsInstance(error, AnalysisFailure)

    def test_error_types_are_distinct(self):
        error = PermanentAnalysisError(
            "Donnees invalides",
            "INVALID_DATA"
        )

        self.assertNotIsInstance(
            error,
            TransientAnalysisError
        )


if __name__ == "__main__":
    unittest.main()
