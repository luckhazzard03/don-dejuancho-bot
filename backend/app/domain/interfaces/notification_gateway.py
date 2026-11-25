from abc import ABC, abstractmethod

from app.domain.entities.event import NotificationDelivery


class NotificationGateway(ABC):
    """Contrato de entrega de notificaciones."""

    @abstractmethod
    def send(
        self,
        notification: NotificationDelivery,
    ) -> str:
        """Entrega una notificacion y retorna el ID externo."""
