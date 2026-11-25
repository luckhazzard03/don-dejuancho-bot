from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from app.domain.entities.event import AutomationEvent, MessageEvent
from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.exceptions import ConflictError, NotFoundError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.domain.value_objects import PhoneNumber
from app.workers.retry_policy import RetryPolicy


class EventService:
    """Registro y procesamiento confiable de eventos."""

    LOCK_TIMEOUT_MINUTES = 5

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._retry = RetryPolicy()

    def register_message(
        self,
        restaurant_id: UUID,
        provider_message_id: str,
        sender_phone: PhoneNumber,
        message_type: MessageType,
        payload: dict[str, Any],
        provider_timestamp: datetime | None = None,
    ) -> MessageEvent:
        with self._uow:
            restaurant = self._uow.restaurants.get_by_id(restaurant_id)

            if restaurant is None:
                raise NotFoundError("Restaurante", restaurant_id)

            restaurant.ensure_active()

            existing = self._uow.events.get_message_by_provider_id(
                restaurant_id, provider_message_id
            )

            if existing is not None:
                if (
                    existing.sender_phone != sender_phone
                    or existing.message_type != message_type
                    or existing.payload != payload
                    or existing.provider_timestamp != provider_timestamp
                ):
                    raise ConflictError(
                        "Mensaje duplicado con datos diferentes.",
                        code="MESSAGE_IDEMPOTENCY_CONFLICT",
                    )

                return existing

            message = MessageEvent(
                id=uuid4(),
                restaurant_id=restaurant_id,
                provider_message_id=provider_message_id,
                sender_phone=sender_phone,
                message_type=message_type,
                payload=payload,
                provider_timestamp=provider_timestamp,
            )

            self._uow.events.add_message(message)

            digest = sha256(provider_message_id.encode("utf-8")).hexdigest()

            event = AutomationEvent(
                id=uuid4(),
                restaurant_id=restaurant_id,
                event_type="message.received",
                message_event_id=message.id,
                aggregate_type="message",
                aggregate_id=message.id,
                idempotency_key=f"message:{digest}",
                payload={
                    "message_event_id": str(message.id),
                },
            )

            self._uow.events.add_automation(event)
            self._uow.commit()

            return message

    def get_message(
        self,
        restaurant_id: UUID,
        event_id: UUID,
    ) -> MessageEvent:
        with self._uow:
            event = self._uow.events.get_message(restaurant_id, event_id)

            if event is None:
                raise NotFoundError("Mensaje", event_id)

            return event

    def enqueue_in_transaction(
        self,
        event: AutomationEvent,
    ) -> AutomationEvent:
        existing = self._uow.events.get_automation_by_key(
            event.restaurant_id,
            event.idempotency_key,
        )

        if existing is not None:
            if (
                existing.event_type != event.event_type
                or existing.payload != event.payload
                or existing.aggregate_id != event.aggregate_id
                or existing.aggregate_type != event.aggregate_type
                or existing.message_event_id != event.message_event_id
            ):
                raise ConflictError(
                    "Clave de evento reutilizada.",
                    code="EVENT_IDEMPOTENCY_CONFLICT",
                )

            return existing

        self._uow.events.add_automation(event)

        return event

    def enqueue(
        self,
        event: AutomationEvent,
    ) -> AutomationEvent:
        with self._uow:
            result = self.enqueue_in_transaction(event)
            self._uow.commit()

            return result

    def claim(
        self,
        restaurant_id: UUID,
        worker_id: str,
        *,
        limit: int = 20,
    ) -> list[AutomationEvent]:
        with self._uow:
            events = self._uow.events.claim_automation_events(
                restaurant_id,
                worker_id=worker_id,
                now=datetime.now(UTC),
                limit=limit,
            )

            self._uow.commit()

            return events

    def _get_claimed(
        self,
        restaurant_id: UUID,
        event_id: UUID,
        lock_token: UUID,
    ) -> AutomationEvent:
        event = self._uow.events.get_automation(
            restaurant_id,
            event_id,
            for_update=True,
        )

        if event is None:
            raise NotFoundError("Evento", event_id)

        if event.status != EventStatus.PROCESSING or event.lock_token != lock_token:
            raise ConflictError(
                "El bloqueo del evento ya no es valido.",
                code="EVENT_LOCK_LOST",
            )

        return event

    def _finish(
        self,
        event: AutomationEvent,
        lock_token: UUID,
    ) -> None:
        event.locked_at = None
        event.locked_by = None
        event.lock_token = None

        updated = self._uow.events.update_automation(
            event,
            expected_lock_token=lock_token,
        )

        if not updated:
            raise ConflictError(
                "El bloqueo del evento se perdio.",
                code="EVENT_LOCK_LOST",
            )

        self._uow.commit()

    def complete(
        self,
        restaurant_id: UUID,
        event_id: UUID,
        lock_token: UUID,
    ) -> AutomationEvent:
        with self._uow:
            event = self._get_claimed(restaurant_id, event_id, lock_token)

            event.status = EventStatus.COMPLETED
            event.processed_at = datetime.now(UTC)
            event.last_error = None

            self._finish(event, lock_token)

            return event

    def fail(
        self,
        restaurant_id: UUID,
        event_id: UUID,
        lock_token: UUID,
        *,
        retryable: bool = True,
    ) -> AutomationEvent:
        with self._uow:
            event = self._get_claimed(restaurant_id, event_id, lock_token)

            now = datetime.now(UTC)

            retry_at = self._retry.next_retry_at(
                event.attempts,
                event.max_attempts,
                now,
            )

            event.last_error = "AUTOMATION_PROCESSING_FAILED"

            if retryable and retry_at is not None:
                event.status = EventStatus.FAILED
                event.available_at = retry_at
                event.processed_at = None
            else:
                event.status = EventStatus.DEAD_LETTER
                event.processed_at = now

            self._finish(event, lock_token)

            return event

    def recover_stale(
        self,
        restaurant_id: UUID,
        *,
        limit: int = 100,
    ) -> int:
        with self._uow:
            now = datetime.now(UTC)

            count = self._uow.events.recover_stale_automations(
                restaurant_id,
                locked_before=now - timedelta(minutes=self.LOCK_TIMEOUT_MINUTES),
                now=now,
                limit=limit,
            )

            self._uow.commit()

            return count

    def get_automation_event(
        self,
        restaurant_id: UUID,
        event_id: UUID,
    ) -> AutomationEvent:
        with self._uow:
            event = self._uow.events.get_automation(restaurant_id, event_id)

            if event is None:
                raise NotFoundError("Evento", event_id)

            return event
