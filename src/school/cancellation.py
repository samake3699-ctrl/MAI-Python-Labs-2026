
"""Управление временем выполнения и остановкой операций."""

from threading import Event


class AnalysisCancelled(Exception):
    """Управление временем выполнения и остановкой операций."""


class CancellationToken:
    """Управление временем выполнения и остановкой операций."""

    def __init__(self) -> None:
        self._event = Event()

    def request_stop(self) -> None:
        """Управление временем выполнения и остановкой операций."""
        self._event.set()

    def wait_for_stop(self, timeout: float | None = None) -> bool:
        """Управление временем выполнения и остановкой операций."""
        return self._event.wait(timeout)

    @property
    def stop_requested(self) -> bool:
        return self._event.is_set()

    def checkpoint(self) -> None:
        """Управление временем выполнения и остановкой операций."""
        if self.stop_requested:
            raise AnalysisCancelled(
                "Пользователь запросил остановку"
            )
