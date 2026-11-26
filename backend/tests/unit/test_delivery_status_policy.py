from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.domain.entities.event import NotificationDelivery
from app.domain.enums.notification_status import NotificationStatus
from app.domain.enums.notification_type import NotificationType
from app.domain.value_objects import PhoneNumber
from app.integrations.whatsapp_receipt import WhatsAppReceipt
from app.services.delivery_status_policy import DeliveryStatusPolicy


@pytest.fixture
def notification():
    return NotificationDelivery(
        id=uuid4(),
        restaurant_id=uuid4(),
        notification_type=NotificationType.CHATBOT_RESPONSE,
        recipient_phone=PhoneNumber("3001234567"),
        idempotency_key="delivery-test",
        payload={},
        provider_message_id="wamid.test",
        status=NotificationStatus.SENT,
        sent_at=datetime.now(UTC),
    )


def receipt(notification, status):
    return WhatsAppReceipt(
        provider_message_id="wamid.test",
        status=status,
        timestamp=notification.sent_at + timedelta(seconds=10),
    )


def test_delivered(notification):
    assert DeliveryStatusPolicy.apply(
        notification,
        receipt(notification, "delivered"),
    )

    assert notification.status == NotificationStatus.DELIVERED
    assert notification.delivered_at is not None


def test_read(notification):
    assert DeliveryStatusPolicy.apply(
        notification,
        receipt(notification, "read"),
    )

    assert notification.status == NotificationStatus.READ
    assert notification.delivered_at is not None
    assert notification.read_at is not None


def test_duplicate_delivery(notification):
    event = receipt(notification, "delivered")

    assert DeliveryStatusPolicy.apply(notification, event)
    assert not DeliveryStatusPolicy.apply(notification, event)


@pytest.mark.parametrize("status", ["sent", "delivered", "failed"])
def test_read_cannot_regress(notification, status):
    DeliveryStatusPolicy.apply(
        notification,
        receipt(notification, "read"),
    )

    assert not DeliveryStatusPolicy.apply(
        notification,
        receipt(notification, status),
    )

    assert notification.status == NotificationStatus.READ


def test_failed_delivery(notification):
    assert DeliveryStatusPolicy.apply(
        notification,
        receipt(notification, "failed"),
    )

    assert notification.status == NotificationStatus.DEAD_LETTER
    assert notification.last_error == "WHATSAPP_DELIVERY_FAILED"
    assert not notification.can_retry()


def test_recovery_after_failure(notification):
    DeliveryStatusPolicy.apply(
        notification,
        receipt(notification, "failed"),
    )

    assert DeliveryStatusPolicy.apply(
        notification,
        receipt(notification, "delivered"),
    )

    assert notification.status == NotificationStatus.DELIVERED
    assert notification.last_error is None


def test_foreign_provider_message(notification):
    event = WhatsAppReceipt(
        provider_message_id="wamid.foreign",
        status="read",
        timestamp=datetime.now(UTC),
    )

    assert not DeliveryStatusPolicy.apply(notification, event)


def test_unknown_status():
    assert WhatsAppReceipt.from_payload({"status": "unknown"}) is None


def test_parse_receipt():
    result = WhatsAppReceipt.from_payload(
        {
            "id": "wamid.test",
            "status": "delivered",
            "timestamp": "1700000000",
        }
    )

    assert result is not None
    assert result.status == "delivered"
    assert result.timestamp.tzinfo == UTC
