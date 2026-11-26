from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.chatbot.context import IncomingMessage
from app.chatbot.strategies.staff_strategy import StaffStrategy
from app.domain.entities.conversation import ConversationSession
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import AuthorizationError
from app.domain.value_objects import PhoneNumber


@pytest.fixture
def environment():
    uow = MagicMock()
    restaurant_id = uuid4()
    phone = PhoneNumber("3001234567")

    conversation = ConversationSession.create(
        restaurant_id,
        phone,
    )

    strategy = StaffStrategy(uow)
    strategy._staff_orders = MagicMock()

    user = MagicMock()
    user.id = uuid4()
    user.restaurant_id = restaurant_id
    user.phone = phone
    user.role = UserRole.CASHIER
    user.can_use_whatsapp.return_value = True

    uow.users.get_by_phone.return_value = user

    return uow, strategy, conversation, user


def send(environment, action, interactive=True):
    _, strategy, conversation, _ = environment

    message = IncomingMessage(
        restaurant_id=conversation.restaurant_id,
        provider_message_id=f"wamid.{uuid4().hex}",
        sender=conversation.phone,
        text="" if interactive else action,
        action_id=action if interactive else None,
    )

    return strategy.process(message, conversation)


def test_customer_cannot_execute_staff_action(environment):
    uow, strategy, _, _ = environment

    uow.users.get_by_phone.return_value = None

    send(environment, f"staff:accepted:{uuid4()}")

    strategy._staff_orders.change_status_in_transaction.assert_not_called()


def test_unauthorized_employee_is_rejected(environment):
    _, strategy, _, user = environment

    user.can_use_whatsapp.return_value = False

    send(environment, f"staff:accepted:{uuid4()}")

    strategy._staff_orders.change_status_in_transaction.assert_not_called()


def test_foreign_restaurant_employee_is_rejected(environment):
    _, strategy, _, user = environment

    user.restaurant_id = uuid4()

    send(environment, f"staff:accepted:{uuid4()}")

    strategy._staff_orders.change_status_in_transaction.assert_not_called()


def test_plain_text_staff_command_is_rejected(environment):
    uow, strategy, _, _ = environment

    send(
        environment,
        f"staff:accepted:{uuid4()}",
        interactive=False,
    )

    uow.users.get_by_phone.assert_not_called()
    strategy._staff_orders.change_status_in_transaction.assert_not_called()


def test_invalid_order_identifier_is_rejected(environment):
    _, strategy, _, _ = environment

    send(environment, "staff:accepted:invalid")

    strategy._staff_orders.change_status_in_transaction.assert_not_called()


def test_unsupported_staff_action(environment):
    _, strategy, _, _ = environment

    send(environment, f"staff:delete:{uuid4()}")

    strategy._staff_orders.change_status_in_transaction.assert_not_called()


def test_staff_permission_denied(environment):
    _, strategy, _, _ = environment

    strategy._staff_orders.change_status_in_transaction.side_effect = (
        AuthorizationError("Permiso denegado.")
    )

    response = send(
        environment,
        f"staff:accepted:{uuid4()}",
    )

    assert "permisos" in response.messages[0]["text"]["body"]
