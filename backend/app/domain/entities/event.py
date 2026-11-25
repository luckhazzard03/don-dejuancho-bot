from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.enums.notification_status import NotificationStatus
from app.domain.enums.notification_type import NotificationType
from app.domain.value_objects.phone_number import PhoneNumber


@dataclass(slots=True)
class MessageEvent:
    """Mensaje entrante recibido desde WhatsApp."""

    id: UUID
    restaurant_id: UUID
    provider_message_id: str
    sender_phone: PhoneNumber
    message_type: MessageType
    payload: dict[str, Any] = field(repr=False)
    conversation_id: UUID | None = None
    status: EventStatus = EventStatus.PENDING
    attempts: int = 0
    provider_timestamp: datetime | None = None
    processed_at: datetime | None = None
    last_error: str | None = field(default=None, repr=False)

    def is_processed(self) -> bool:
        return self.status == EventStatus.COMPLETED


@dataclass(slots=True)
class AutomationEvent:
    """Evento persistente para procesamiento asincrono."""

    id: UUID
    restaurant_id: UUID
    event_type: str
    idempotency_key: str
    payload: dict[str, Any] = field(repr=False)
    message_event_id: UUID | None = None
    aggregate_type: str | None = None
    aggregate_id: UUID | None = None
    status: EventStatus = EventStatus.PENDING
    attempts: int = 0
    max_attempts: int = 5
    available_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    locked_at: datetime | None = None
    locked_by: str | None = None
    lock_token: UUID | None = None
    processed_at: datetime | None = None
    last_error: str | None = field(default=None, repr=False)

    def can_retry(self) -> bool:
        return (
            self.status
            in {
                EventStatus.PENDING,
                EventStatus.FAILED,
            }
            and self.attempts < self.max_attempts
        )


@dataclass(slots=True)
class NotificationDelivery:
    """Registro de una notificacion saliente."""

    id: UUID
    restaurant_id: UUID
    notification_type: NotificationType
    recipient_phone: PhoneNumber
    idempotency_key: str
    payload: dict[str, Any] = field(repr=False)
    automation_event_id: UUID | None = None
    order_id: UUID | None = None
    provider_message_id: str | None = None
    status: NotificationStatus = NotificationStatus.PENDING
    attempts: int = 0
    max_attempts: int = 5
    next_retry_at: datetime | None = None
    locked_at: datetime | None = None
    lock_token: UUID | None = None
    sent_at: datetime | None = None
    delivered_at: datetime | None = None
    read_at: datetime | None = None
    last_error: str | None = field(default=None, repr=False)

    def is_delivered(self) -> bool:
        return self.status in {
            NotificationStatus.DELIVERED,
            NotificationStatus.READ,
        }

    def can_retry(self) -> bool:
        return (
            self.status
            in {
                NotificationStatus.PENDING,
                NotificationStatus.FAILED,
            }
            and self.attempts < self.max_attempts
        )
