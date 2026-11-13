
class AnalysisFailure(Exception):
    """Erreur produite pendant une analyse."""

    def __init__(self, message: str, error_code: str):
        super().__init__(message)
        self.error_code = error_code


class PermanentAnalysisError(AnalysisFailure):
    """Erreur qui ne doit pas être réessayée automatiquement."""
    pass


class TransientAnalysisError(AnalysisFailure):
    """Erreur temporaire qui peut être réessayée."""
    pass
