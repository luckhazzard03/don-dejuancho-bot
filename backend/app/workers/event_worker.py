import logging
from collections.abc import Callable, Mapping
from uuid import UUID

from app.domain.entities.event import AutomationEvent
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.services.event_service import EventService

logger = logging.getLogger(__name__)

EventHandler = Callable[[AutomationEvent], None]


class EventWorker:
    """Procesamiento asincrono de eventos persistentes."""

    def __init__(
        self,
        uow: UnitOfWork,
        worker_id: str,
        handlers: Mapping[str, EventHandler],
    ) -> None:
        if not worker_id.strip():
            raise ValueError("Identificador de worker invalido.")

        self._events = EventService(uow)
        self._worker_id = worker_id
        self._handlers = dict(handlers)

    def run_once(
        self,
        restaurant_id: UUID,
        *,
        limit: int = 20,
    ) -> int:
        if not 1 <= limit <= 100:
            raise ValueError("Limite invalido.")

        processed = 0

        for _ in range(limit):
            events = self._events.claim(
                restaurant_id,
                self._worker_id,
                limit=1,
            )

            if not events:
                break

            event = events[0]
            token = event.lock_token

            if token is None:
                raise RuntimeError("Evento sin bloqueo.")

            handler = self._handlers.get(event.event_type)

            if handler is None:
                logger.warning(
                    "Unsupported automation event: %s",
                    event.id,
                )

                self._events.fail(
                    restaurant_id,
                    event.id,
                    token,
                    retryable=False,
                )

                processed += 1
                continue

            try:
                handler(event)

            except Exception:  # noqa: BLE001
                logger.warning(
                    "Automation processing failed: %s",
                    event.id,
                )

                self._events.fail(
                    restaurant_id,
                    event.id,
                    token,
                    retryable=True,
                )

            else:
                self._events.complete(
                    restaurant_id,
                    event.id,
                    token,
                )

            processed += 1

        return processed

    def recover_stale(
        self,
        restaurant_id: UUID,
    ) -> int:
        return self._events.recover_stale(restaurant_id)
