from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDMixin
from app.db.types import enum_type
from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.enums.notification_status import NotificationStatus
from app.domain.enums.notification_type import NotificationType


class MessageEvent(UUIDMixin, TimestampMixin, Base):
    """Mensaje entrante recibido desde WhatsApp."""

    __tablename__ = "message_events"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "conversation_id"],
            [
                "conversation_sessions.restaurant_id",
                "conversation_sessions.id",
            ],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "provider_message_id",
            name="uq_message_events_provider_id",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_message_events_restaurant_id",
        ),
        CheckConstraint(
            "attempts >= 0",
            name="attempts_non_negative",
        ),
        Index(
            "ix_message_events_status_created",
            "status",
            "created_at",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "restaurants.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    conversation_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
        index=True,
    )

    provider_message_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    sender_phone: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )

    message_type: Mapped[MessageType] = mapped_column(
        enum_type(MessageType, "message_type"),
        nullable=False,
    )

    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    status: Mapped[EventStatus] = mapped_column(
        enum_type(EventStatus, "message_event_status"),
        default=EventStatus.PENDING,
        server_default=EventStatus.PENDING.value,
        nullable=False,
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    provider_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    def is_processed(self) -> bool:
        return self.status == EventStatus.COMPLETED


class AutomationEvent(UUIDMixin, TimestampMixin, Base):
    """Evento persistente para procesamiento asíncrono."""

    __tablename__ = "automation_events"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "message_event_id"],
            ["message_events.restaurant_id", "message_events.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_automation_events_restaurant_id",
        ),
        UniqueConstraint(
            "restaurant_id",
            "idempotency_key",
            name="uq_automation_events_idempotency",
        ),
        CheckConstraint(
            "attempts >= 0",
            name="attempts_non_negative",
        ),
        CheckConstraint(
            "max_attempts > 0",
            name="max_attempts_positive",
        ),
        Index(
            "ix_automation_events_pending",
            "status",
            "available_at",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "restaurants.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    message_event_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
        index=True,
    )

    event_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    aggregate_type: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    aggregate_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
    )

    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        server_default=text("'{}'::jsonb"),
        nullable=False,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    status: Mapped[EventStatus] = mapped_column(
        enum_type(EventStatus, "automation_event_status"),
        default=EventStatus.PENDING,
        server_default=EventStatus.PENDING.value,
        nullable=False,
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    max_attempts: Mapped[int] = mapped_column(
        Integer,
        default=5,
        server_default="5",
        nullable=False,
    )

    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    locked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    locked_by: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    lock_token: Mapped[UUID | None] = mapped_column(
        nullable=True,
    )

    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    def can_retry(self) -> bool:
        return (
            self.status
            in {
                EventStatus.PENDING,
                EventStatus.FAILED,
            }
            and self.attempts < self.max_attempts
        )


class NotificationDelivery(UUIDMixin, TimestampMixin, Base):
    """Seguimiento de mensajes enviados por WhatsApp."""

    __tablename__ = "notification_deliveries"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "automation_event_id"],
            [
                "automation_events.restaurant_id",
                "automation_events.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "order_id"],
            ["orders.restaurant_id", "orders.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "idempotency_key",
            name="uq_notification_deliveries_idempotency",
        ),
        UniqueConstraint(
            "restaurant_id",
            "provider_message_id",
            name="uq_notification_deliveries_provider_id",
        ),
        CheckConstraint(
            "attempts >= 0",
            name="attempts_non_negative",
        ),
        CheckConstraint(
            "max_attempts > 0",
            name="max_attempts_positive",
        ),
        Index(
            "ix_notification_deliveries_status_retry",
            "status",
            "next_retry_at",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "restaurants.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    automation_event_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
        index=True,
    )

    order_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
        index=True,
    )

    notification_type: Mapped[NotificationType] = mapped_column(
        enum_type(NotificationType, "notification_type"),
        nullable=False,
    )

    recipient_phone: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    provider_message_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )

    status: Mapped[NotificationStatus] = mapped_column(
        enum_type(NotificationStatus, "notification_status"),
        default=NotificationStatus.PENDING,
        server_default=NotificationStatus.PENDING.value,
        nullable=False,
    )

    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    max_attempts: Mapped[int] = mapped_column(
        Integer,
        default=5,
        server_default="5",
        nullable=False,
    )

    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    locked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    lock_token: Mapped[UUID | None] = mapped_column(
        nullable=True,
    )

    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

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
