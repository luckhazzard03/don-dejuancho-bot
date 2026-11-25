from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.domain.entities.conversation import ConversationSession
from app.domain.entities.event import (
    AutomationEvent,
    NotificationDelivery,
)
from app.domain.enums.conversation_state import ConversationState
from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.enums.notification_status import NotificationStatus
from app.domain.enums.notification_type import NotificationType
from app.domain.exceptions import AuthorizationError, ConflictError
from app.domain.value_objects import PhoneNumber
from app.services.conversation_service import ConversationService
from app.services.event_service import EventService
from app.services.notification_service import NotificationService
from app.workers.retry_policy import RetryPolicy


@pytest.fixture
def uow():
    instance = MagicMock()
    instance.__enter__.return_value = instance
    instance.__exit__.return_value = None

    instance.customers.get_by_phone.return_value = None
    instance.conversations.get_open_by_phone.return_value = None

    instance.events.get_message_by_provider_id.return_value = None
    instance.events.get_automation_by_key.return_value = None
    instance.events.get_notification_by_key.return_value = None

    instance.events.update_automation.return_value = True
    instance.events.update_notification.return_value = True

    return instance


@pytest.fixture
def conversation(uow):
    session = ConversationSession.create(
        uuid4(),
        PhoneNumber("3001234567"),
    )

    uow.conversations.get_for_update.return_value = session

    return session


@pytest.fixture
def automation(uow):
    event = AutomationEvent(
        id=uuid4(),
        restaurant_id=uuid4(),
        event_type="order.created",
        idempotency_key="automation-test",
        payload={},
        status=EventStatus.PROCESSING,
        attempts=1,
        locked_at=datetime.now(UTC),
        locked_by="worker-test",
        lock_token=uuid4(),
    )

    uow.events.get_automation.return_value = event

    return event


@pytest.fixture
def notification(uow):
    delivery = NotificationDelivery(
        id=uuid4(),
        restaurant_id=uuid4(),
        notification_type=NotificationType.ORDER_CREATED,
        recipient_phone=PhoneNumber("3001234567"),
        idempotency_key="notification-test",
        payload={"text": "Pedido recibido"},
        status=NotificationStatus.PROCESSING,
        attempts=1,
        locked_at=datetime.now(UTC),
        lock_token=uuid4(),
    )

    uow.events.get_notification.return_value = delivery

    return delivery


@pytest.mark.parametrize(
    ("attempts", "seconds"),
    [(1, 10), (2, 30), (3, 120), (4, 300)],
)
def test_retry_delays(attempts, seconds):
    now = datetime.now(UTC)

    assert RetryPolicy().next_retry_at(attempts, 5, now) == now + timedelta(
        seconds=seconds
    )


def test_retry_exhausted():
    assert RetryPolicy().next_retry_at(5, 5, datetime.now(UTC)) is None


def test_create_conversation(uow):
    session = ConversationService(uow).get_or_create(
        uuid4(),
        PhoneNumber("3001234567"),
    )

    assert session.is_active
    uow.conversations.add.assert_called_once_with(session)
    uow.commit.assert_called_once()


def test_reuse_conversation(uow, conversation):
    uow.conversations.get_open_by_phone.return_value = conversation

    result = ConversationService(uow).get_or_create(
        conversation.restaurant_id,
        conversation.phone,
    )

    assert result is conversation
    uow.conversations.add.assert_not_called()


def test_replace_expired_conversation(uow, conversation):
    conversation.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    uow.conversations.get_open_by_phone.return_value = conversation

    result = ConversationService(uow).get_or_create(
        conversation.restaurant_id,
        conversation.phone,
    )

    assert conversation.is_terminal
    assert result.id != conversation.id
    assert result.is_active


def test_change_conversation_state(uow, conversation):
    result = ConversationService(uow).change_state(
        conversation.restaurant_id,
        conversation.id,
        ConversationState.SELECT_CATEGORY,
        {"page": 1},
    )

    assert result.state == ConversationState.SELECT_CATEGORY
    assert result.context == {"page": 1}


def test_request_human_support(uow, conversation):
    result = ConversationService(uow).request_human_support(
        conversation.restaurant_id,
        conversation.id,
        conversation.phone,
    )

    assert result.requires_human
    assert not result.can_automate
    uow.commit.assert_called_once()


def test_reject_foreign_conversation(uow, conversation):
    with pytest.raises(AuthorizationError):
        ConversationService(uow).request_human_support(
            conversation.restaurant_id,
            conversation.id,
            PhoneNumber("3101234567"),
        )

    uow.commit.assert_not_called()


def test_register_message(uow):
    message = EventService(uow).register_message(
        uuid4(),
        "wamid.test",
        PhoneNumber("3001234567"),
        MessageType.TEXT,
        {"text": "Hola"},
    )

    assert message.status == EventStatus.PENDING

    uow.events.add_message.assert_called_once_with(message)
    uow.events.add_automation.assert_called_once()
    uow.commit.assert_called_once()


def test_message_idempotency(uow):
    service = EventService(uow)
    restaurant_id = uuid4()
    phone = PhoneNumber("3001234567")

    message = service.register_message(
        restaurant_id,
        "wamid.test",
        phone,
        MessageType.TEXT,
        {"text": "Hola"},
    )

    uow.events.get_message_by_provider_id.return_value = message

    result = service.register_message(
        restaurant_id,
        "wamid.test",
        phone,
        MessageType.TEXT,
        {"text": "Hola"},
    )

    assert result is message
    uow.events.add_message.assert_called_once()
    uow.events.add_automation.assert_called_once()


def test_complete_automation(uow, automation):
    token = automation.lock_token

    result = EventService(uow).complete(
        automation.restaurant_id,
        automation.id,
        token,
    )

    assert result.status == EventStatus.COMPLETED
    assert result.processed_at is not None
    assert result.lock_token is None

    uow.events.update_automation.assert_called_once_with(
        result,
        expected_lock_token=token,
    )


def test_retry_automation(uow, automation):
    result = EventService(uow).fail(
        automation.restaurant_id,
        automation.id,
        automation.lock_token,
    )

    assert result.status == EventStatus.FAILED
    assert result.available_at > datetime.now(UTC)
    assert result.processed_at is None


def test_dead_letter_automation(uow, automation):
    automation.attempts = automation.max_attempts

    result = EventService(uow).fail(
        automation.restaurant_id,
        automation.id,
        automation.lock_token,
    )

    assert result.status == EventStatus.DEAD_LETTER
    assert result.processed_at is not None


def test_automation_lock_lost(uow, automation):
    with pytest.raises(ConflictError):
        EventService(uow).complete(
            automation.restaurant_id,
            automation.id,
            uuid4(),
        )

    uow.commit.assert_not_called()


def test_enqueue_notification(uow):
    notification = NotificationDelivery(
        id=uuid4(),
        restaurant_id=uuid4(),
        notification_type=NotificationType.ORDER_CREATED,
        recipient_phone=PhoneNumber("3001234567"),
        idempotency_key="new-notification",
        payload={"text": "Pedido recibido"},
    )

    result = NotificationService(uow).enqueue(notification)

    assert result.status == NotificationStatus.PENDING
    uow.events.add_notification.assert_called_once_with(result)
    uow.commit.assert_called_once()


def test_notification_sent(uow, notification):
    token = notification.lock_token

    result = NotificationService(uow).mark_sent(
        notification.restaurant_id,
        notification.id,
        token,
        "wamid.outgoing",
    )

    assert result.status == NotificationStatus.SENT
    assert result.provider_message_id == "wamid.outgoing"
    assert result.sent_at is not None
    assert result.lock_token is None


def test_notification_retry(uow, notification):
    result = NotificationService(uow).mark_failed(
        notification.restaurant_id,
        notification.id,
        notification.lock_token,
        retryable=True,
        delivery_uncertain=False,
    )

    assert result.status == NotificationStatus.FAILED
    assert result.next_retry_at > datetime.now(UTC)


def test_uncertain_notification(uow, notification):
    result = NotificationService(uow).mark_failed(
        notification.restaurant_id,
        notification.id,
        notification.lock_token,
    )

    assert result.status == NotificationStatus.DEAD_LETTER
    assert result.next_retry_at is None
    assert result.last_error == ("NOTIFICATION_DELIVERY_UNCERTAIN")


def test_notification_lock_lost(uow, notification):
    with pytest.raises(ConflictError):
        NotificationService(uow).mark_sent(
            notification.restaurant_id,
            notification.id,
            uuid4(),
            "wamid.outgoing",
        )

    uow.commit.assert_not_called()
