from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.chatbot.checkout import ChatbotCheckout
from app.domain.entities.payment import Payment, PaymentMethod
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.enums.payment_status import PaymentStatus
from app.domain.exceptions import ConflictError, NotFoundError
from app.domain.value_objects import Money


@pytest.fixture
def checkout():
    uow = MagicMock()
    service = ChatbotCheckout(uow)

    service._commerce = MagicMock()
    service._orders = MagicMock()

    conversation = MagicMock()
    conversation.restaurant_id = uuid4()
    conversation.customer_id = uuid4()

    cart = service._commerce.get_cart.return_value
    cart.id = uuid4()
    cart.customer_id = conversation.customer_id

    method = PaymentMethod(
        id=uuid4(),
        restaurant_id=conversation.restaurant_id,
        code="cash",
        name="Efectivo",
    )

    order = service._orders.checkout_in_transaction.return_value
    order.id = uuid4()
    order.total = Money(Decimal(15000))

    uow.payments.get_payment_method.return_value = method
    uow.payments.get_by_idempotency_key.return_value = None

    return service, uow, conversation, cart, method, order


def test_checkout_creates_pending_payment(checkout):
    service, uow, conversation, cart, method, order = checkout

    result, payment = service.confirm_pickup(
        conversation,
        cart.id,
        method.id,
        order.total,
    )

    assert result == order
    assert isinstance(payment, Payment)
    assert payment.status == PaymentStatus.PENDING
    assert payment.amount == order.total
    assert payment.order_id == order.id
    assert payment.payment_method_id == method.id

    uow.payments.add.assert_called_once_with(payment)
    conversation.detach_cart.assert_called_once()

    service._orders.checkout_in_transaction.assert_called_once_with(
        restaurant_id=conversation.restaurant_id,
        customer_id=cart.customer_id,
        cart_id=cart.id,
        fulfillment_type=FulfillmentType.PICKUP,
        expected_total=order.total,
    )

    uow.commit.assert_not_called()


def test_checkout_rejects_different_cart(checkout):
    service, uow, conversation, _, method, order = checkout

    with pytest.raises(ConflictError):
        service.confirm_pickup(
            conversation,
            uuid4(),
            method.id,
            order.total,
        )

    service._orders.checkout_in_transaction.assert_not_called()
    uow.payments.add.assert_not_called()


def test_checkout_rejects_missing_payment_method(checkout):
    service, uow, conversation, cart, method, order = checkout

    uow.payments.get_payment_method.return_value = None

    with pytest.raises(NotFoundError):
        service.confirm_pickup(
            conversation,
            cart.id,
            method.id,
            order.total,
        )

    service._orders.checkout_in_transaction.assert_not_called()


def test_checkout_rejects_inactive_payment_method(checkout):
    service, uow, conversation, cart, method, order = checkout

    method.deactivate()

    with pytest.raises(ConflictError):
        service.confirm_pickup(
            conversation,
            cart.id,
            method.id,
            order.total,
        )

    uow.payments.add.assert_not_called()


def test_checkout_reuses_existing_payment(checkout):
    service, uow, conversation, cart, method, order = checkout

    existing = Payment.create(
        restaurant_id=conversation.restaurant_id,
        order_id=order.id,
        method=method,
        amount=order.total,
        idempotency_key=f"chatbot:payment:{order.id}",
    )

    uow.payments.get_by_idempotency_key.return_value = existing

    _, payment = service.confirm_pickup(
        conversation,
        cart.id,
        method.id,
        order.total,
    )

    assert payment is existing

    uow.payments.add.assert_not_called()
    uow.commit.assert_not_called()


def test_checkout_rejects_conflicting_payment(checkout):
    service, uow, conversation, cart, method, order = checkout

    existing = Payment.create(
        restaurant_id=conversation.restaurant_id,
        order_id=order.id,
        method=method,
        amount=Money(Decimal(20000)),
        idempotency_key=f"chatbot:payment:{order.id}",
    )

    uow.payments.get_by_idempotency_key.return_value = existing

    with pytest.raises(ConflictError):
        service.confirm_pickup(
            conversation,
            cart.id,
            method.id,
            order.total,
        )

    uow.payments.add.assert_not_called()
    conversation.detach_cart.assert_not_called()


def test_zero_total_does_not_create_payment(checkout):
    service, uow, conversation, cart, method, order = checkout

    order.total = Money.zero()

    result, payment = service.confirm_pickup(
        conversation,
        cart.id,
        method.id,
        order.total,
    )

    assert result == order
    assert payment is None

    uow.payments.add.assert_not_called()


def test_checkout_propagates_order_failure(checkout):
    service, uow, conversation, cart, method, order = checkout

    service._orders.checkout_in_transaction.side_effect = ConflictError(
        "El total cambio.",
        code="CHECKOUT_TOTAL_CHANGED",
    )

    with pytest.raises(ConflictError):
        service.confirm_pickup(
            conversation,
            cart.id,
            method.id,
            order.total,
        )

    uow.payments.add.assert_not_called()
    uow.commit.assert_not_called()
    conversation.detach_cart.assert_not_called()


def test_order_tracking_is_customer_scoped(checkout):
    service, _, conversation, _, _, order = checkout

    service.get_order(conversation, order.id)

    service._orders.get_customer_order_in_transaction.assert_called_once_with(
        conversation.restaurant_id,
        conversation.customer_id,
        order.id,
    )


def test_order_history_is_customer_scoped(checkout):
    service, _, conversation, _, _, _ = checkout

    service.list_orders(conversation, offset=8)

    service._orders.list_customer_orders_in_transaction.assert_called_once_with(
        conversation.restaurant_id,
        conversation.customer_id,
        limit=9,
        offset=8,
    )
