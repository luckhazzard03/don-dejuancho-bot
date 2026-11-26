import logging
from uuid import UUID

from app.domain.interfaces.notification_gateway import (
    NotificationGateway,
)
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.integrations.exceptions import (
    IntegrationDisabledError,
    ProviderRejectedError,
    ProviderUnavailableError,
)
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)


class OutboxWorker:
    """Procesa notificaciones persistentes."""

    def __init__(
        self,
        uow: UnitOfWork,
        gateway: NotificationGateway,
    ) -> None:
        self._notifications = NotificationService(uow)
        self._gateway = gateway

    def run_once(
        self,
        restaurant_id: UUID,
        *,
        limit: int = 20,
    ) -> int:
        if not 1 <= limit <= 100:
            raise ValueError("Limite de procesamiento invalido.")

        processed = 0

        for _ in range(limit):
            notifications = self._notifications.claim(
                restaurant_id,
                limit=1,
            )

            if not notifications:
                break

            notification = notifications[0]
            token = notification.lock_token

            if token is None:
                raise RuntimeError("Notificacion sin bloqueo.")

            try:
                provider_id = self._gateway.send(notification)

                if not isinstance(provider_id, str) or not provider_id.strip():
                    raise ValueError("Identificador externo invalido.")

            except ProviderUnavailableError:
                logger.warning(
                    "Temporary provider failure: %s",
                    notification.id,
                )

                self._notifications.mark_failed(
                    restaurant_id,
                    notification.id,
                    token,
                    retryable=True,
                    delivery_uncertain=False,
                )

            except (
                ProviderRejectedError,
                IntegrationDisabledError,
            ):
                logger.warning(
                    "Notification rejected: %s",
                    notification.id,
                )

                self._notifications.mark_failed(
                    restaurant_id,
                    notification.id,
                    token,
                    retryable=False,
                    delivery_uncertain=False,
                )

            except Exception:  # noqa: BLE001
                logger.warning(
                    "Notification delivery uncertain: %s",
                    notification.id,
                )

                self._notifications.mark_failed(
                    restaurant_id,
                    notification.id,
                    token,
                    retryable=False,
                    delivery_uncertain=True,
                )

            else:
                self._notifications.mark_sent(
                    restaurant_id,
                    notification.id,
                    token,
                    provider_id,
                )

            processed += 1

        return processed

    def recover_stale(
        self,
        restaurant_id: UUID,
    ) -> int:
        return self._notifications.recover_stale(restaurant_id)
