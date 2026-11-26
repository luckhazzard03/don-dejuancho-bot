from app.domain.entities.event import NotificationDelivery
from app.domain.interfaces.notification_gateway import (
    NotificationGateway,
)
from app.integrations.whatsapp_client import WhatsAppClient


class WhatsAppGateway(NotificationGateway):
    """Adaptador de notificaciones hacia WhatsApp."""

    def __init__(self, client: WhatsAppClient) -> None:
        self._client = client

    def send(
        self,
        notification: NotificationDelivery,
    ) -> str:
        return self._client.send_message(
            recipient=notification.recipient_phone,
            payload=notification.payload,
        )
