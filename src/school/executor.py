
"""Exécuteur borné pour les analyses du TP3."""

from concurrent.futures import Future, ThreadPoolExecutor
import math
from threading import BoundedSemaphore, Event, Lock, Timer
from typing import Callable, TypeVar

from .jobs import AnalysisJob, JobStatus
from .cancellation import AnalysisCancelled, CancellationToken

T = TypeVar("T")


class QueueFullError(RuntimeError):
    """Aucune place disponible pour une nouvelle analyse."""


class AnalysisTimedOut(TimeoutError):
    """Le délai d'exécution de l'analyse a été dépassé."""


class BoundedJobExecutor:
    """Exécuter des tâches avec une concurrence et une file limitées."""

    def __init__(
        self,
        concurrency_limit: int = 3,
        queue_limit: int = 10,
    ):
        if (
            type(concurrency_limit) is not int
            or type(queue_limit) is not int
            or concurrency_limit < 1
            or queue_limit < 0
        ):
            raise ValueError(
                "Limites de concurrence ou de file invalides"
            )

        self.concurrency_limit = concurrency_limit
        self.queue_limit = queue_limit

        self._pool = ThreadPoolExecutor(
            max_workers=concurrency_limit
        )

        self._slots = BoundedSemaphore(
            concurrency_limit + queue_limit
        )

        self._lock = Lock()
        self._closed = False
        self._futures: dict[str, Future] = {}
        self._jobs: dict[str, AnalysisJob] = {}
        self._tokens: dict[str, CancellationToken] = {}

    @staticmethod
    def _execute(
        job: AnalysisJob,
        analyzer: Callable[[], T],
    ) -> T:
        job.transition(JobStatus.RUNNING)

        try:
            result = analyzer()

        except AnalysisTimedOut as exc:
            job.transition(
                JobStatus.TIMED_OUT,
                error="ANALYSIS_TIMED_OUT",
            )
            raise

        except AnalysisCancelled as exc:
            job.transition(
                JobStatus.CANCELLED,
                error=str(exc),
            )
            raise

        except Exception as exc:
            job.transition(
                JobStatus.FAILED,
                error=str(exc),
            )
            raise
        else:
            job.transition(JobStatus.SUCCEEDED)
            return result

    def submit(
        self,
        job: AnalysisJob,
        analyzer: Callable[[], T],
        *,
        stop_token: CancellationToken | None = None,
    ) -> Future[T]:
        """Soumettre une tâche sans attendre."""

        if not self._slots.acquire(blocking=False):
            raise QueueFullError(
                "File d'attente pleine : tâche refusée"
            )

        try:
            with self._lock:
                if self._closed:
                    raise RuntimeError("Exécuteur fermé")

                if job.status is not JobStatus.QUEUED:
                    raise ValueError(
                        "La tâche doit être en attente"
                    )

                if job.job_id in self._futures:
                    raise ValueError(
                        "Identifiant de tâche déjà utilisé"
                    )

                future = self._pool.submit(
                    self._execute,
                    job,
                    analyzer,
                )

                self._futures[job.job_id] = future
                self._jobs[job.job_id] = job

                if stop_token is not None:
                    self._tokens[job.job_id] = stop_token

            future.add_done_callback(
                lambda _: self._slots.release()
            )

            return future

        except Exception:
            self._slots.release()
            raise


    def cancel(self, job_id: str) -> bool:
        """Annuler une tâche qui n'a pas encore commencé."""

        with self._lock:
            if job_id not in self._futures:
                raise KeyError(
                    f"Tâche inconnue : {job_id}"
                )

            future = self._futures[job_id]

            # False : tâche déjà en cours ou terminée.
            if not future.cancel():
                return False

            # True : tâche annulée avant son démarrage.
            job = self._jobs[job_id]
            job.transition(JobStatus.CANCELLED)

            return True


    def wait(
        self,
        job_id: str,
        timeout_seconds: float,
    ):
        """Attendre le résultat pendant une durée limitée."""

        import math

        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError(
                "Le délai doit être un nombre positif et fini"
            )

        with self._lock:
            if job_id not in self._futures:
                raise KeyError(
                    f"Tâche inconnue : {job_id}"
                )

            future = self._futures[job_id]

        # Si le délai expire, future.result() lève
        # TimeoutError. La tâche continue à s'exécuter.
        return future.result(timeout=timeout_seconds)


    def submit_cooperative(
        self,
        job: AnalysisJob,
        analyzer: Callable[[CancellationToken], T],
        *,
        timeout_seconds: float | None = None,
    ) -> Future[T]:
        """Exécuter une tâche coopérative, avec deadline facultative.

        Le timeout commence au démarrage effectif du worker, pas dans la file.
        Le watchdog signale l'arrêt, mais ne tue jamais le thread Python.
        La transition TIMED_OUT n'a lieu qu'à la sortie du worker : aucun
        rapport de succès tardif ne peut alors remplacer ce statut.
        """
        if timeout_seconds is not None and (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds doit être positif et fini")

        token = CancellationToken()

        def run() -> T:
            expired = Event()
            watchdog: Timer | None = None

            if timeout_seconds is not None:
                def on_deadline() -> None:
                    expired.set()
                    token.request_stop()

                # Création dans run() : l'attente en file ne consomme
                # pas le budget d'exécution du job.
                watchdog = Timer(timeout_seconds, on_deadline)
                watchdog.daemon = True
                watchdog.start()

            try:
                token.checkpoint()
                result = analyzer(token)
                token.checkpoint()
                if expired.is_set():
                    raise AnalysisTimedOut("Délai d'exécution dépassé")
                return result

            except AnalysisCancelled as exc:
                if expired.is_set():
                    raise AnalysisTimedOut("Délai d'exécution dépassé") from exc
                raise

            finally:
                if watchdog is not None:
                    watchdog.cancel()

        return self.submit(
            job,
            run,
            stop_token=token,
        )

    def request_stop(self, job_id: str) -> bool:
        """Demander l'arrêt sans tuer brutalement le thread."""

        with self._lock:
            if job_id not in self._futures:
                raise KeyError(
                    f"Tâche inconnue : {job_id}"
                )

            future = self._futures[job_id]
            token = self._tokens.get(job_id)

            if token is None or future.done():
                return False

            token.request_stop()
            return True


    def shutdown(self, wait: bool = True) -> None:
        """Fermer l'exécuteur."""

        with self._lock:
            self._closed = True

        self._pool.shutdown(wait=wait)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.shutdown(wait=True)
