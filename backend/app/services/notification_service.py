from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.domain.entities.event import NotificationDelivery
from app.domain.enums.notification_status import NotificationStatus
from app.domain.exceptions import ConflictError, NotFoundError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.workers.retry_policy import RetryPolicy


class NotificationService:
    """Gestion confiable de notificaciones salientes."""

    LOCK_TIMEOUT_MINUTES = 5

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._retry = RetryPolicy()

    def enqueue_in_transaction(
        self,
        notification: NotificationDelivery,
    ) -> NotificationDelivery:
        existing = self._uow.events.get_notification_by_key(
            notification.restaurant_id,
            notification.idempotency_key,
        )

        if existing is not None:
            if (
                existing.recipient_phone != notification.recipient_phone
                or existing.notification_type != notification.notification_type
                or existing.payload != notification.payload
                or existing.order_id != notification.order_id
                or existing.automation_event_id != notification.automation_event_id
            ):
                raise ConflictError(
                    "Clave de notificacion reutilizada.",
                    code="NOTIFICATION_IDEMPOTENCY_CONFLICT",
                )

            return existing

        self._uow.events.add_notification(notification)

        return notification

    def enqueue(
        self,
        notification: NotificationDelivery,
    ) -> NotificationDelivery:
        with self._uow:
            result = self.enqueue_in_transaction(notification)
            self._uow.commit()

            return result

    def claim(
        self,
        restaurant_id: UUID,
        *,
        limit: int = 20,
    ) -> list[NotificationDelivery]:
        with self._uow:
            notifications = self._uow.events.claim_notifications(
                restaurant_id,
                now=datetime.now(UTC),
                limit=limit,
            )

            self._uow.commit()

            return notifications

    def _get_claimed(
        self,
        restaurant_id: UUID,
        notification_id: UUID,
        lock_token: UUID,
    ) -> NotificationDelivery:
        notification = self._uow.events.get_notification(
            restaurant_id,
            notification_id,
            for_update=True,
        )

        if notification is None:
            raise NotFoundError("Notificacion", notification_id)

        if (
            notification.status != NotificationStatus.PROCESSING
            or notification.lock_token != lock_token
        ):
            raise ConflictError(
                "Bloqueo de notificacion invalido.",
                code="NOTIFICATION_LOCK_LOST",
            )

        return notification

    def _finish(
        self,
        notification: NotificationDelivery,
        lock_token: UUID,
    ) -> None:
        notification.locked_at = None
        notification.lock_token = None

        updated = self._uow.events.update_notification(
            notification,
            expected_lock_token=lock_token,
        )

        if not updated:
            raise ConflictError(
                "El bloqueo de notificacion se perdio.",
                code="NOTIFICATION_LOCK_LOST",
            )

        self._uow.commit()

    def mark_sent(
        self,
        restaurant_id: UUID,
        notification_id: UUID,
        lock_token: UUID,
        provider_message_id: str,
    ) -> NotificationDelivery:
        with self._uow:
            notification = self._get_claimed(
                restaurant_id,
                notification_id,
                lock_token,
            )

            notification.status = NotificationStatus.SENT
            notification.provider_message_id = provider_message_id
            notification.sent_at = datetime.now(UTC)
            notification.next_retry_at = None
            notification.last_error = None

            self._finish(notification, lock_token)

            return notification

    def mark_failed(
        self,
        restaurant_id: UUID,
        notification_id: UUID,
        lock_token: UUID,
        *,
        retryable: bool = False,
        delivery_uncertain: bool = True,
    ) -> NotificationDelivery:
        with self._uow:
            notification = self._get_claimed(
                restaurant_id,
                notification_id,
                lock_token,
            )

            retry_at = self._retry.next_retry_at(
                notification.attempts,
                notification.max_attempts,
                datetime.now(UTC),
            )

            if delivery_uncertain:
                notification.status = NotificationStatus.DEAD_LETTER
                notification.next_retry_at = None
                notification.last_error = "NOTIFICATION_DELIVERY_UNCERTAIN"

            elif retryable and retry_at is not None:
                notification.status = NotificationStatus.FAILED
                notification.next_retry_at = retry_at
                notification.last_error = "NOTIFICATION_SEND_FAILED"

            else:
                notification.status = NotificationStatus.DEAD_LETTER
                notification.next_retry_at = None
                notification.last_error = "NOTIFICATION_SEND_FAILED"

            self._finish(notification, lock_token)

            return notification

    def recover_stale(
        self,
        restaurant_id: UUID,
        *,
        limit: int = 100,
    ) -> int:
        with self._uow:
            now = datetime.now(UTC)

            count = self._uow.events.recover_stale_notifications(
                restaurant_id,
                locked_before=now - timedelta(minutes=self.LOCK_TIMEOUT_MINUTES),
                now=now,
                limit=limit,
            )

            self._uow.commit()

            return count

    def get_notification(
        self,
        restaurant_id: UUID,
        notification_id: UUID,
    ) -> NotificationDelivery:
        with self._uow:
            notification = self._uow.events.get_notification(
                restaurant_id, notification_id
            )

            if notification is None:
                raise NotFoundError("Notificacion", notification_id)

            return notification
