import logging
from threading import Event
from time import monotonic
from typing import Protocol
from uuid import UUID

from sqlalchemy.exc import OperationalError

from app.core.config import Settings

logger = logging.getLogger(__name__)


class RunnableWorker(Protocol):
    """Contrato compartido por los workers."""

    def run_once(
        self,
        restaurant_id: UUID,
        *,
        limit: int = 20,
    ) -> int: ...

    def recover_stale(
        self,
        restaurant_id: UUID,
    ) -> int: ...


class WorkerRunner:
    """Ejecuta un worker hasta recibir una orden de parada."""

    def __init__(
        self,
        worker: RunnableWorker,
        restaurant_id: UUID,
        settings: Settings,
        stop_event: Event,
    ) -> None:
        self._worker = worker
        self._restaurant_id = restaurant_id
        self._settings = settings
        self._stop = stop_event

    def _recover(self) -> None:
        recovered = self._worker.recover_stale(
            self._restaurant_id,
        )

        if recovered:
            logger.info(
                "Recovered records: %s",
                recovered,
            )

    def _process_batch(self) -> int:
        processed = 0

        for _ in range(self._settings.worker_batch_size):
            if self._stop.is_set():
                break

            count = self._worker.run_once(
                self._restaurant_id,
                limit=1,
            )

            if not count:
                break

            processed += count

        return processed

    def run(self) -> None:
        logger.info("Worker started.")

        next_recovery = monotonic()

        try:
            while not self._stop.is_set():
                try:
                    now = monotonic()

                    if now >= next_recovery:
                        self._recover()

                        next_recovery = (
                            monotonic() + self._settings.worker_recovery_seconds
                        )

                    processed = self._process_batch()

                    if processed:
                        logger.info(
                            "Processed records: %s",
                            processed,
                        )
                    else:
                        self._stop.wait(
                            self._settings.worker_poll_seconds,
                        )

                except OperationalError:
                    logger.warning("Database temporarily unavailable.")

                    self._stop.wait(
                        self._settings.worker_error_seconds,
                    )

        finally:
            logger.info("Worker stopped.")
