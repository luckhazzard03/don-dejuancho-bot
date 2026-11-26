from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.domain.entities.event import AutomationEvent
from app.domain.enums.notification_type import NotificationType
from app.domain.enums.payment_status import PaymentStatus
from app.domain.exceptions import ConflictError
from app.domain.value_objects import Money, PhoneNumber
from app.services.payment_notification_service import (
    PaymentNotificationService,
)
from app.workers.factory import WorkerFactory


@pytest.fixture
def environment():
    uow = MagicMock()
    restaurant_id = uuid4()

    payment = MagicMock()
    payment.id = uuid4()
    payment.restaurant_id = restaurant_id
    payment.order_id = uuid4()
    payment.amount = Money(Decimal(15000))
    payment.status = PaymentStatus.CONFIRMED

    refund = MagicMock()
    refund.id = uuid4()
    refund.amount = Money(Decimal(5000))
    refund.is_pending = True
    refund.is_confirmed = True

    payment.get_refund.return_value = refund

    order = MagicMock()
    order.id = payment.order_id
    order.restaurant_id = restaurant_id
    order.order_number = "DJ-001"
    order.customer_phone = PhoneNumber("3001234567")

    uow.payments.get_by_id.return_value = payment
    uow.orders.get_by_id.return_value = order

    service = PaymentNotificationService(uow)
    service._notifications = MagicMock()

    event = AutomationEvent(
        id=uuid4(),
        restaurant_id=restaurant_id,
        event_type="payment.confirmed",
        aggregate_type="payment",
        aggregate_id=payment.id,
        idempotency_key="payment:test",
        payload={
            "payment_id": str(payment.id),
            "order_id": str(order.id),
            "refund_id": str(refund.id),
        },
    )

    return uow, service, payment, order, event


@pytest.mark.parametrize(
    ("event_type", "status", "expected_type"),
    [
        (
            "payment.confirmed",
            PaymentStatus.CONFIRMED,
            NotificationType.PAYMENT_CONFIRMED,
        ),
        (
            "payment.failed",
            PaymentStatus.FAILED,
            NotificationType.PAYMENT_REJECTED,
        ),
        (
            "refund.requested",
            PaymentStatus.CONFIRMED,
            NotificationType.REFUND_REQUESTED,
        ),
        (
            "refund.confirmed",
            PaymentStatus.PARTIALLY_REFUNDED,
            NotificationType.REFUND_CONFIRMED,
        ),
    ],
)
def test_financial_notification(
    environment,
    event_type,
    status,
    expected_type,
):
    uow, service, payment, order, event = environment

    event.event_type = event_type
    payment.status = status

    service(event)

    notification = service._notifications.enqueue_in_transaction.call_args.args[0]

    assert notification.notification_type == expected_type
    assert notification.recipient_phone == order.customer_phone
    assert notification.order_id == order.id
    assert notification.restaurant_id == event.restaurant_id

    uow.commit.assert_called_once()


def test_notification_has_stable_idempotency_key(environment):
    _, service, _, _, event = environment

    service(event)
    service(event)

    calls = service._notifications.enqueue_in_transaction.call_args_list

    first = calls[0].args[0]
    second = calls[1].args[0]

    assert first.idempotency_key == second.idempotency_key
    assert first.payload == second.payload


def test_foreign_payment_is_rejected(environment):
    uow, service, payment, _, event = environment

    payment.restaurant_id = uuid4()

    with pytest.raises(ConflictError):
        service(event)

    uow.commit.assert_not_called()


def test_obsolete_payment_event_is_ignored(environment):
    uow, service, payment, _, event = environment

    payment.status = PaymentStatus.REFUNDED

    service(event)

    service._notifications.enqueue_in_transaction.assert_not_called()
    uow.commit.assert_not_called()


def test_worker_registers_commercial_handlers():
    worker = WorkerFactory.create_event_worker(
        MagicMock(),
        "worker-test",
    )

    assert set(worker._handlers) == {
        "message.received",
        "chatbot.response.created",
        "order.created",
        "order.status_changed",
        "payment.confirmed",
        "payment.failed",
        "refund.requested",
        "refund.confirmed",
    }
