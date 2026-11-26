from app.domain.entities.event import NotificationDelivery
from app.domain.enums.notification_status import NotificationStatus
from app.integrations.whatsapp_receipt import WhatsAppReceipt


class DeliveryStatusPolicy:
    """Transiciones de entrega sin regresion de estados."""

    @staticmethod
    def apply(
        notification: NotificationDelivery,
        receipt: WhatsAppReceipt,
    ) -> bool:
        if notification.provider_message_id != receipt.provider_message_id:
            return False

        if notification.status not in {
            NotificationStatus.SENT,
            NotificationStatus.DELIVERED,
            NotificationStatus.READ,
            NotificationStatus.DEAD_LETTER,
        }:
            return False

        if notification.sent_at is None:
            return False

        if (
            notification.status == NotificationStatus.DEAD_LETTER
            and notification.last_error != "WHATSAPP_DELIVERY_FAILED"
        ):
            return False

        timestamp = max(
            receipt.timestamp,
            notification.sent_at,
        )

        if receipt.status == "sent":
            return False

        if receipt.status == "failed":
            if notification.status != NotificationStatus.SENT:
                return False

            notification.status = NotificationStatus.DEAD_LETTER
            notification.last_error = "WHATSAPP_DELIVERY_FAILED"
            notification.next_retry_at = None

            return True

        if receipt.status == "delivered":
            if notification.is_delivered():
                return False

            notification.status = NotificationStatus.DELIVERED
            notification.delivered_at = timestamp
            notification.last_error = None

            return True

        if receipt.status == "read":
            if notification.status == NotificationStatus.READ:
                return False

            if notification.delivered_at is None:
                notification.delivered_at = timestamp

            notification.read_at = max(
                timestamp,
                notification.delivered_at,
            )
            notification.status = NotificationStatus.READ
            notification.last_error = None

            return True

        return False
