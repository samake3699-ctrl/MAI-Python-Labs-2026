
class AnalysisFailure(Exception):
    """Проверка ошибок и обработка исключений."""

    def __init__(self, message: str, error_code: str):
        super().__init__(message)
        self.error_code = error_code


class PermanentAnalysisError(AnalysisFailure):
    """Проверка ошибок и обработка исключений."""
    pass


class TransientAnalysisError(AnalysisFailure):
    """Проверка ошибок и обработка исключений."""
    pass
