from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.chatbot.context import IncomingMessage
from app.chatbot.transactional_engine import (
    TransactionalChatbotEngine,
)
from app.domain.enums.conversation_state import ConversationState
from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from app.domain.value_objects import PhoneNumber


@pytest.fixture
def environment():
    uow = MagicMock()
    strategy = MagicMock()

    message = IncomingMessage(
        restaurant_id=uuid4(),
        provider_message_id="wamid.transaction.test",
        sender=PhoneNumber("3001234567"),
        text="menu",
    )

    event = SimpleNamespace(
        id=uuid4(),
        sender_phone=message.sender,
        restaurant_id=message.restaurant_id,
        message_type=MessageType.TEXT,
        payload={"text": message.text, "action_id": None},
        provider_message_id=message.provider_message_id,
        status=EventStatus.PENDING,
        attempts=0,
    )

    uow.events.get_message.return_value = event
    uow.events.get_automation_by_key.return_value = None

    engine = TransactionalChatbotEngine(uow, strategy)

    return uow, strategy, message, event, engine


def test_missing_message(environment):
    uow, strategy, message, event, engine = environment

    uow.events.get_message.return_value = None

    with pytest.raises(NotFoundError):
        engine.process(event.id, message)

    strategy.process.assert_not_called()
    uow.commit.assert_not_called()


def test_foreign_sender(environment):
    uow, strategy, message, event, engine = environment

    event.sender_phone = PhoneNumber("3109876543")

    with pytest.raises(AuthorizationError):
        engine.process(event.id, message)

    strategy.process.assert_not_called()
    uow.commit.assert_not_called()


def test_foreign_provider_message(environment):
    uow, strategy, message, event, engine = environment

    event.provider_message_id = "wamid.other"

    with pytest.raises(AuthorizationError):
        engine.process(event.id, message)

    strategy.process.assert_not_called()
    uow.commit.assert_not_called()


def test_duplicate_message_returns_saved_response(environment):
    uow, strategy, message, event, engine = environment

    conversation_id = uuid4()

    uow.events.get_automation_by_key.return_value = SimpleNamespace(
        payload={
            "conversation_id": str(conversation_id),
            "state": ConversationState.CART_SUMMARY.value,
            "messages": [
                {
                    "type": "text",
                    "text": {"body": "Carrito actualizado"},
                }
            ],
            "requires_human": False,
        }
    )

    response = engine.process(event.id, message)

    assert response.conversation_id == conversation_id
    assert response.state == ConversationState.CART_SUMMARY
    assert len(response.messages) == 1

    strategy.process.assert_not_called()
    uow.events.update_message.assert_not_called()
    uow.events.add_automation.assert_not_called()
    uow.commit.assert_not_called()


def test_completed_without_saved_response(environment):
    uow, strategy, message, event, engine = environment

    event.status = EventStatus.COMPLETED

    with pytest.raises(ConflictError):
        engine.process(event.id, message)

    strategy.process.assert_not_called()
    uow.commit.assert_not_called()


def test_manipulated_message_content(environment):
    uow, strategy, message, event, engine = environment

    event.payload["text"] = "confirmar pedido"

    with pytest.raises(AuthorizationError):
        engine.process(event.id, message)

    strategy.process.assert_not_called()
    uow.commit.assert_not_called()


def test_dead_letter_message_is_rejected(environment):
    uow, strategy, message, event, engine = environment

    event.status = EventStatus.DEAD_LETTER

    with pytest.raises(ConflictError):
        engine.process(event.id, message)

    strategy.process.assert_not_called()
    uow.commit.assert_not_called()


def test_message_and_outbox_are_committed_together(environment):
    from app.chatbot.responses import ChatbotResponse
    from app.domain.entities.conversation import (
        ConversationSession,
    )

    uow, strategy, message, event, engine = environment

    conversation = ConversationSession.create(
        message.restaurant_id,
        message.sender,
    )

    engine._conversations = MagicMock()

    engine._conversations.get_or_create_in_transaction.return_value = conversation

    strategy.process.return_value = ChatbotResponse(
        conversation_id=conversation.id,
        state=conversation.state,
        messages=(
            {
                "type": "text",
                "text": {"body": "Bienvenido"},
            },
            {
                "type": "text",
                "text": {"body": "Consulta nuestro menu"},
            },
        ),
    )

    uow.events.get_notification_by_key.return_value = None

    response = engine.process(event.id, message)

    assert len(response.messages) == 2
    assert event.status == EventStatus.COMPLETED
    assert uow.events.add_notification.call_count == 2

    uow.events.add_automation.assert_called_once()
    uow.events.update_message.assert_called_once()
    uow.conversations.update.assert_called_once()
    uow.commit.assert_called_once()

    notifications = [
        call.args[0] for call in uow.events.add_notification.call_args_list
    ]

    assert notifications[0].idempotency_key != (notifications[1].idempotency_key)

    assert all(
        notification.recipient_phone == message.sender for notification in notifications
    )
