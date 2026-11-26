from copy import deepcopy
from uuid import uuid4

from app.chatbot.responses import ChatbotResponse
from app.domain.entities.event import (
    AutomationEvent,
    MessageEvent,
    NotificationDelivery,
)
from app.domain.enums.notification_type import NotificationType
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.services.notification_service import NotificationService


class ResponseOutbox:
    """Persiste respuestas sin realizar llamadas externas."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._notifications = NotificationService(uow)

    def enqueue(
        self,
        event: MessageEvent,
        automation: AutomationEvent,
        response: ChatbotResponse,
    ) -> tuple[NotificationDelivery, ...]:
        notifications = []

        for index, payload in enumerate(response.messages):
            notification = NotificationDelivery(
                id=uuid4(),
                restaurant_id=event.restaurant_id,
                notification_type=(NotificationType.CHATBOT_RESPONSE),
                recipient_phone=event.sender_phone,
                idempotency_key=(f"chatbot:notification:{event.id}:{index}"),
                automation_event_id=automation.id,
                payload=deepcopy(payload),
            )

            result = self._notifications.enqueue_in_transaction(notification)

            notifications.append(result)

        return tuple(notifications)
