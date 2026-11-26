from unittest.mock import create_autospec
from uuid import uuid4

import pytest

from app.chatbot.builders.button_builder import ButtonBuilder
from app.chatbot.builders.list_builder import ListBuilder
from app.chatbot.builders.text_builder import TextBuilder
from app.chatbot.context import IncomingMessage
from app.chatbot.engine import ChatbotEngine
from app.chatbot.strategies.customer_strategy import CustomerStrategy
from app.domain.entities.conversation import ConversationSession
from app.domain.enums.conversation_state import ConversationState
from app.domain.exceptions import AuthorizationError
from app.domain.value_objects import PhoneNumber
from app.services.conversation_service import ConversationService


@pytest.fixture
def message():
    return IncomingMessage(
        restaurant_id=uuid4(),
        provider_message_id="wamid.test001",
        sender=PhoneNumber("3001234567"),
        text="Hola",
    )


@pytest.fixture
def conversation(message):
    return ConversationSession.create(
        message.restaurant_id,
        message.sender,
    )


@pytest.fixture
def service(conversation):
    instance = create_autospec(
        ConversationService,
        instance=True,
    )

    instance.register_customer_message.return_value = conversation
    instance.change_state.return_value = conversation

    return instance


@pytest.fixture
def engine(service):
    return ChatbotEngine(
        service,
        CustomerStrategy(service),
    )


def test_text_builder():
    payload = TextBuilder.build("Hola")
    assert payload["type"] == "text"
    assert payload["text"]["body"] == "Hola"


@pytest.mark.parametrize("text", ["", " ", "a" * 4097])
def test_invalid_text(text):
    with pytest.raises(ValueError):
        TextBuilder.build(text)


def test_button_builder():
    payload = ButtonBuilder.build(
        "Confirmar pedido",
        [("yes", "Confirmar"), ("no", "Cancelar")],
    )

    buttons = payload["interactive"]["action"]["buttons"]
    assert len(buttons) == 2
    assert buttons[0]["reply"]["id"] == "yes"


@pytest.mark.parametrize(
    "buttons",
    [
        [],
        [("1", "A")] * 4,
        [("1", "A"), ("1", "B")],
        [("1", "a" * 21)],
        [("", "A")],
    ],
)
def test_invalid_buttons(buttons):
    with pytest.raises(ValueError):
        ButtonBuilder.build("Opciones", buttons)


def test_list_builder():
    payload = ListBuilder.build(
        "Productos",
        "Ver menu",
        "Categorias",
        [("1", "Hamburguesas", "Ver productos")],
    )

    sections = payload["interactive"]["action"]["sections"]
    assert sections[0]["rows"][0]["id"] == "1"


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [("1", "A", "")] * 11,
        [("1", "A", ""), ("1", "B", "")],
        [("1", "a" * 25, "")],
        [("1", "A", "a" * 73)],
    ],
)
def test_invalid_list(rows):
    with pytest.raises(ValueError):
        ListBuilder.build(
            "Menu",
            "Opciones",
            "Categorias",
            rows,
        )


def test_message_command(message):
    assert message.command == "hola"


def test_interactive_command(message):
    incoming = IncomingMessage(
        restaurant_id=message.restaurant_id,
        provider_message_id="wamid.test002",
        sender=message.sender,
        text="Texto ignorado",
        action_id="MENU",
    )

    assert incoming.command == "menu"


def test_main_menu(engine, message, conversation):
    response = engine.process(message)

    assert response.conversation_id == conversation.id
    assert response.state == ConversationState.MAIN_MENU
    assert response.messages[0]["type"] == "interactive"


def test_register_message(engine, message, service):
    engine.process(message)

    service.register_customer_message.assert_called_once_with(
        message.restaurant_id,
        message.sender,
    )


def test_foreign_restaurant(engine, message, conversation):
    conversation.restaurant_id = uuid4()

    with pytest.raises(AuthorizationError):
        engine.process(message)


def test_foreign_phone(engine, message, conversation):
    conversation.phone = PhoneNumber("3101234567")

    with pytest.raises(AuthorizationError):
        engine.process(message)


def test_human_support(engine, message, conversation, service):
    incoming = IncomingMessage(
        restaurant_id=message.restaurant_id,
        provider_message_id="wamid.support",
        sender=message.sender,
        action_id="support",
    )

    def handoff(*args):
        conversation.request_human_support()
        return conversation

    service.request_human_support.side_effect = handoff

    response = engine.process(incoming)

    assert response.requires_human
    assert response.state == ConversationState.HUMAN_SUPPORT
    assert len(response.messages) == 1


def test_human_conversation_is_silent(engine, message, conversation):
    conversation.request_human_support()

    response = engine.process(message)

    assert response.requires_human
    assert response.messages == ()


@pytest.mark.parametrize("action", ["menu", "cart", "orders"])
def test_pending_actions(engine, message, action):
    incoming = IncomingMessage(
        restaurant_id=message.restaurant_id,
        provider_message_id="wamid.action",
        sender=message.sender,
        action_id=action,
    )

    response = engine.process(incoming)

    assert len(response.messages) == 2
