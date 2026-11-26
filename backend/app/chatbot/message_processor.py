from uuid import UUID

from app.chatbot.context import IncomingMessage
from app.chatbot.factory import ChatbotFactory
from app.domain.entities.event import AutomationEvent
from app.domain.exceptions import ConflictError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.services.event_service import EventService


class MessageProcessor:
    """Procesa mensajes previamente registrados."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._events = EventService(uow)
        self._engine = ChatbotFactory.create(uow)

    def __call__(self, event: AutomationEvent) -> None:
        if event.event_type != "message.received":
            raise ConflictError(
                "Tipo de evento incorrecto.",
                code="INVALID_MESSAGE_EVENT",
            )

        message_id = event.message_event_id

        if message_id is None:
            raise ConflictError(
                "Evento sin mensaje asociado.",
                code="MESSAGE_EVENT_REQUIRED",
            )

        if event.aggregate_id != message_id:
            raise ConflictError(
                "Referencia de mensaje inconsistente.",
                code="MESSAGE_EVENT_MISMATCH",
            )

        if event.payload.get("message_event_id") != str(message_id):
            raise ConflictError(
                "Contenido del evento inconsistente.",
                code="MESSAGE_PAYLOAD_MISMATCH",
            )

        self.process_message(
            event.restaurant_id,
            message_id,
        )

    def process_message(
        self,
        restaurant_id: UUID,
        message_id: UUID,
    ) -> None:
        event = self._events.get_message(
            restaurant_id,
            message_id,
        )

        message = IncomingMessage(
            restaurant_id=event.restaurant_id,
            provider_message_id=event.provider_message_id,
            sender=event.sender_phone,
            text=event.payload.get("text", ""),
            action_id=event.payload.get("action_id"),
        )

        self._engine.process(
            event.id,
            message,
        )
