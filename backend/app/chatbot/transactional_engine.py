from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.chatbot.context import IncomingMessage
from app.chatbot.message_validator import (
    PersistedMessageValidator,
)
from app.chatbot.response_outbox import ResponseOutbox
from app.chatbot.responses import ChatbotResponse
from app.chatbot.strategies.base import ConversationStrategy
from app.domain.entities.event import AutomationEvent
from app.domain.enums.conversation_state import ConversationState
from app.domain.enums.event_status import EventStatus
from app.domain.exceptions import ConflictError, NotFoundError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.services.conversation_service import ConversationService


class TransactionalChatbotEngine:
    """Procesamiento atomico de mensajes conversacionales."""

    def __init__(
        self,
        uow: UnitOfWork,
        strategy: ConversationStrategy,
    ) -> None:
        self._uow = uow
        self._strategy = strategy
        self._conversations = ConversationService(uow)
        self._outbox = ResponseOutbox(uow)

    @staticmethod
    def _restore_response(
        event: AutomationEvent,
    ) -> ChatbotResponse:
        payload = event.payload

        return ChatbotResponse(
            conversation_id=UUID(payload["conversation_id"]),
            state=ConversationState(payload["state"]),
            messages=tuple(payload["messages"]),
            requires_human=payload["requires_human"],
        )

    def process(
        self,
        event_id: UUID,
        message: IncomingMessage,
    ) -> ChatbotResponse:
        with self._uow:
            event = self._uow.events.get_message(
                message.restaurant_id,
                event_id,
                for_update=True,
            )

            if event is None:
                raise NotFoundError("Mensaje", event_id)

            PersistedMessageValidator.validate(
                event,
                message,
            )

            key = f"chatbot:response:{event.id}"

            previous = self._uow.events.get_automation_by_key(
                message.restaurant_id,
                key,
            )

            if previous is not None:
                return self._restore_response(previous)

            if event.status == EventStatus.COMPLETED:
                raise ConflictError(
                    "El mensaje ya fue procesado.",
                    code="MESSAGE_ALREADY_PROCESSED",
                )

            if event.status not in {
                EventStatus.PENDING,
                EventStatus.FAILED,
            }:
                raise ConflictError(
                    "El mensaje no puede procesarse.",
                    code="MESSAGE_INVALID_STATUS",
                )

            conversation = self._conversations.get_or_create_in_transaction(
                message.restaurant_id,
                message.sender,
            )

            conversation.register_customer_message()

            response = self._strategy.process(
                message,
                conversation,
            )

            if response.conversation_id != conversation.id:
                raise ConflictError(
                    "Respuesta conversacional inconsistente.",
                    code="CHATBOT_RESPONSE_MISMATCH",
                )

            if response.state != conversation.state:
                raise ConflictError(
                    "Estado conversacional inconsistente.",
                    code="CHATBOT_STATE_MISMATCH",
                )

            now = datetime.now(UTC)

            self._uow.conversations.update(conversation)

            event.conversation_id = conversation.id
            event.status = EventStatus.COMPLETED
            event.attempts += 1
            event.processed_at = now
            event.last_error = None

            self._uow.events.update_message(event)

            automation = AutomationEvent(
                id=uuid4(),
                restaurant_id=message.restaurant_id,
                event_type="chatbot.response.created",
                idempotency_key=key,
                message_event_id=event.id,
                aggregate_type="conversation",
                aggregate_id=conversation.id,
                status=EventStatus.COMPLETED,
                processed_at=now,
                payload={
                    "conversation_id": str(response.conversation_id),
                    "state": response.state.value,
                    "messages": list(response.messages),
                    "requires_human": response.requires_human,
                },
            )

            self._uow.events.add_automation(automation)

            self._outbox.enqueue(
                event,
                automation,
                response,
            )

            self._uow.commit()

            return response
