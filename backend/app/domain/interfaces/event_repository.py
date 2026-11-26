from abc import ABC, abstractmethod
from datetime import datetime
from uuid import UUID

from app.domain.entities.event import (
    AutomationEvent,
    MessageEvent,
    NotificationDelivery,
)


class EventRepository(ABC):
    """Contrato de persistencia de eventos y notificaciones."""

    @abstractmethod
    def add_message(self, event: MessageEvent) -> None:
        """Registra un mensaje entrante."""

    @abstractmethod
    def get_message(
        self,
        restaurant_id: UUID,
        event_id: UUID,
        *,
        for_update: bool = False,
    ) -> MessageEvent | None:
        """Consulta un mensaje entrante."""

    @abstractmethod
    def get_message_by_provider_id(
        self,
        restaurant_id: UUID,
        provider_message_id: str,
    ) -> MessageEvent | None:
        """Identifica mensajes duplicados."""

    @abstractmethod
    def update_message(self, event: MessageEvent) -> None:
        """Actualiza un mensaje entrante."""

    @abstractmethod
    def add_automation(self, event: AutomationEvent) -> None:
        """Registra un evento de automatizacion."""

    @abstractmethod
    def get_automation(
        self,
        restaurant_id: UUID,
        event_id: UUID,
        *,
        for_update: bool = False,
    ) -> AutomationEvent | None:
        """Consulta un evento de automatizacion."""

    @abstractmethod
    def get_automation_by_key(
        self,
        restaurant_id: UUID,
        idempotency_key: str,
    ) -> AutomationEvent | None:
        """Consulta un evento mediante su clave de idempotencia."""

    @abstractmethod
    def claim_automation_events(
        self,
        restaurant_id: UUID,
        *,
        worker_id: str,
        now: datetime,
        limit: int = 20,
    ) -> list[AutomationEvent]:
        """Reserva atomicamente eventos elegibles."""

    @abstractmethod
    def update_automation(
        self,
        event: AutomationEvent,
        *,
        expected_lock_token: UUID,
    ) -> bool:
        """Actualiza un evento si conserva el bloqueo esperado."""

    @abstractmethod
    def recover_stale_automations(
        self,
        restaurant_id: UUID,
        *,
        locked_before: datetime,
        now: datetime,
        limit: int = 100,
    ) -> int:
        """Recupera eventos con bloqueos vencidos."""

    @abstractmethod
    def add_notification(
        self,
        notification: NotificationDelivery,
    ) -> None:
        """Registra una notificacion saliente."""

    @abstractmethod
    def get_notification(
        self,
        restaurant_id: UUID,
        notification_id: UUID,
        *,
        for_update: bool = False,
    ) -> NotificationDelivery | None:
        """Consulta una notificacion."""

    @abstractmethod
    def get_notification_by_key(
        self,
        restaurant_id: UUID,
        idempotency_key: str,
    ) -> NotificationDelivery | None:
        """Consulta una notificacion por clave de idempotencia."""

    @abstractmethod
    def get_notification_by_provider_id(
        self,
        restaurant_id: UUID,
        provider_message_id: str,
    ) -> NotificationDelivery | None:
        """Consulta una notificacion mediante el ID del proveedor."""

    @abstractmethod
    def claim_notifications(
        self,
        restaurant_id: UUID,
        *,
        now: datetime,
        limit: int = 20,
    ) -> list[NotificationDelivery]:
        """Reserva atomicamente notificaciones elegibles."""

    @abstractmethod
    def update_notification(
        self,
        notification: NotificationDelivery,
        *,
        expected_lock_token: UUID,
    ) -> bool:
        """Actualiza una notificacion con bloqueo vigente."""

    @abstractmethod
    def recover_stale_notifications(
        self,
        restaurant_id: UUID,
        *,
        locked_before: datetime,
        now: datetime,
        limit: int = 100,
    ) -> int:
        """Recupera notificaciones con bloqueos vencidos."""

    def apply_delivery_receipt(
        self,
        restaurant_id: UUID,
        provider_message_id: str,
        status: str,
        timestamp: datetime,
    ) -> bool:
        """Actualiza la entrega confirmada por el proveedor."""
        raise NotImplementedError
