from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.chatbot.context import IncomingMessage
from app.chatbot.strategies.order_strategy import OrderStrategy
from app.domain.entities.conversation import ConversationSession
from app.domain.enums.conversation_state import ConversationState
from app.domain.value_objects import Money, PhoneNumber


@pytest.fixture
def flow():
    uow = MagicMock()

    conversation = ConversationSession.create(
        uuid4(),
        PhoneNumber("3001234567"),
    )

    conversation.customer_id = uuid4()

    strategy = OrderStrategy(uow)
    strategy._commerce = MagicMock()
    strategy._checkout = MagicMock()

    cart = strategy._commerce.get_cart.return_value
    cart.id = uuid4()
    cart.is_empty = False
    cart.subtotal = Money(Decimal(15000))

    conversation.change_state(ConversationState.CART_SUMMARY)

    return strategy, conversation, uow, cart


def send(strategy, conversation, text="", action=None):
    message = IncomingMessage(
        restaurant_id=conversation.restaurant_id,
        provider_message_id=f"wamid.{uuid4().hex}",
        sender=conversation.phone,
        text=text,
        action_id=action,
    )

    return strategy.process(message, conversation)


def test_checkout_selects_fulfillment(flow):
    strategy, conversation, _, cart = flow

    response = send(strategy, conversation, action="checkout")

    assert response.state == (ConversationState.SELECT_FULFILLMENT)

    assert conversation.get_context_value("checkout_cart_id") == str(cart.id)

    assert len(response.messages) == 1


def test_delivery_does_not_create_unpriced_order(flow):
    strategy, conversation, _, _ = flow

    send(strategy, conversation, action="checkout")

    response = send(strategy, conversation, action="delivery")

    assert response.state == (ConversationState.SELECT_FULFILLMENT)

    strategy._checkout.confirm_pickup.assert_not_called()


def test_pickup_requests_customer_name(flow):
    strategy, conversation, uow, _ = flow

    customer = uow.customers.get_by_id.return_value
    customer.can_place_order = False

    send(strategy, conversation, action="checkout")

    response = send(strategy, conversation, action="pickup")

    assert response.state == ConversationState.ENTER_NAME


def test_invalid_name_is_rejected(flow):
    strategy, conversation, uow, _ = flow

    conversation.change_state(ConversationState.ENTER_NAME)

    response = send(strategy, conversation, text="12345")

    assert response.state == ConversationState.ENTER_NAME

    uow.customers.update.assert_not_called()


def test_valid_name_is_registered(flow):
    strategy, conversation, uow, _ = flow

    conversation.change_state(ConversationState.ENTER_NAME)

    method = MagicMock()
    method.id = uuid4()
    method.name = "Efectivo"
    method.description = "Pago en el restaurante"

    strategy._checkout.payment_methods.return_value = [method]

    response = send(
        strategy,
        conversation,
        text="Cliente de prueba",
    )

    customer = uow.customers.get_by_id.return_value

    customer.change_name.assert_called_once_with("Cliente de prueba")

    uow.customers.update.assert_called_once_with(customer)

    assert response.state == (ConversationState.SELECT_PAYMENT)


def test_pickup_lists_payment_methods(flow):
    strategy, conversation, uow, _ = flow

    customer = uow.customers.get_by_id.return_value
    customer.can_place_order = True

    method = MagicMock()
    method.id = uuid4()
    method.name = "Efectivo"
    method.description = ""

    strategy._checkout.payment_methods.return_value = [method]

    send(strategy, conversation, action="checkout")

    response = send(strategy, conversation, action="pickup")

    assert response.state == (ConversationState.SELECT_PAYMENT)


def test_old_confirmation_token_is_rejected(flow):
    strategy, conversation, _, _ = flow

    conversation.change_state(ConversationState.CONFIRM_ORDER)

    conversation.update_context(confirmation_token="current-token")

    response = send(
        strategy,
        conversation,
        action="confirm_order:old-token",
    )

    assert response.state == (ConversationState.CONFIRM_ORDER)

    strategy._checkout.confirm_pickup.assert_not_called()


def test_customer_without_orders(flow):
    strategy, conversation, _, _ = flow

    strategy._checkout.list_orders.return_value = []

    response = send(strategy, conversation, action="orders")

    assert len(response.messages) == 1

    strategy._checkout.list_orders.assert_called_once()
