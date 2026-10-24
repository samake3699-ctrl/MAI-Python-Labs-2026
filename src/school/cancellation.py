
"""Annulation coopérative des analyses du Lab 3."""

from threading import Event


class AnalysisCancelled(Exception):
    """Une analyse s'est arrêtée à la demande de l'utilisateur."""


class CancellationToken:
    """Signal d'arrêt partagé entre l'exécuteur et l'analyse."""

    def __init__(self) -> None:
        self._event = Event()

    def request_stop(self) -> None:
        """Demander l'arrêt de l'analyse."""
        self._event.set()

    @property
    def stop_requested(self) -> bool:
        return self._event.is_set()

    def checkpoint(self) -> None:
        """Interrompre l'analyse si un arrêt a été demandé."""
        if self.stop_requested:
            raise AnalysisCancelled(
                "Arrêt demandé par l'utilisateur"
            )
