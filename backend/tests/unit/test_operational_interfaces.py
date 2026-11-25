import inspect
from uuid import uuid4

import pytest

from app.domain.entities.event import (
    AutomationEvent,
    MessageEvent,
    NotificationDelivery,
)
from app.domain.entities.user import User
from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.enums.notification_status import NotificationStatus
from app.domain.enums.notification_type import NotificationType
from app.domain.enums.user_role import UserRole
from app.domain.exceptions.authorization import AuthorizationError
from app.domain.interfaces import (
    BaseRepository,
    CartRepository,
    ConversationRepository,
    EventRepository,
    OrderRepository,
    PaymentRepository,
    UserRepository,
)
from app.domain.value_objects.phone_number import PhoneNumber

REPOSITORIES = [
    CartRepository,
    OrderRepository,
    PaymentRepository,
    ConversationRepository,
    UserRepository,
    EventRepository,
]


@pytest.mark.parametrize("repository", REPOSITORIES)
def test_repository_is_abstract(repository):
    assert inspect.isabstract(repository)


@pytest.mark.parametrize("repository", REPOSITORIES)
def test_repository_cannot_be_instantiated(repository):
    with pytest.raises(TypeError):
        repository()


@pytest.mark.parametrize("repository", REPOSITORIES)
def test_repository_does_not_manage_transactions(repository):
    assert not hasattr(repository, "commit")
    assert not hasattr(repository, "rollback")


@pytest.mark.parametrize(
    "repository",
    REPOSITORIES[:-1],
)
def test_repository_inherits_base(repository):
    assert issubclass(repository, BaseRepository)


@pytest.mark.parametrize(
    ("repository", "methods"),
    [
        (
            CartRepository,
            {
                "get_active_by_customer",
                "get_for_update",
                "list_by_customer",
            },
        ),
        (
            OrderRepository,
            {
                "get_for_update",
                "get_by_number",
                "get_by_cart",
                "list_by_customer",
                "list_by_restaurant",
                "count_by_status",
            },
        ),
        (
            PaymentRepository,
            {
                "get_for_update",
                "get_by_idempotency_key",
                "list_by_order",
                "get_payment_method",
                "get_method_by_code",
                "list_payment_methods",
                "add_payment_method",
                "update_payment_method",
                "get_by_refund_key",
            },
        ),
        (
            ConversationRepository,
            {
                "get_open_by_phone",
                "get_for_update",
                "list_by_restaurant",
                "list_expired",
                "list_by_assigned_user",
            },
        ),
        (
            UserRepository,
            {
                "get_by_email",
                "get_by_phone",
                "get_for_update",
                "list_by_restaurant",
                "count_active_by_role",
            },
        ),
        (
            EventRepository,
            {
                "add_message",
                "get_message",
                "get_message_by_provider_id",
                "update_message",
                "add_automation",
                "get_automation",
                "get_automation_by_key",
                "claim_automation_events",
                "update_automation",
                "recover_stale_automations",
                "add_notification",
                "get_notification",
                "get_notification_by_key",
                "get_notification_by_provider_id",
                "claim_notifications",
                "update_notification",
                "recover_stale_notifications",
            },
        ),
    ],
)
def test_required_repository_methods(repository, methods):
    assert methods <= repository.__abstractmethods__


@pytest.fixture
def user():
    return User(
        id=uuid4(),
        restaurant_id=uuid4(),
        role=UserRole.CASHIER,
        full_name="Empleado de prueba",
        email="empleado@example.com",
        password_hash="test-password-hash",
        phone=PhoneNumber("+573001234567"),
        whatsapp_authorized=True,
    )


def test_active_user(user):
    user.ensure_active()


def test_inactive_user_is_rejected(user):
    user.deactivate()

    with pytest.raises(AuthorizationError):
        user.ensure_active()


def test_user_can_use_whatsapp(user):
    assert user.can_use_whatsapp()


def test_user_without_phone_cannot_use_whatsapp(user):
    user.phone = None
    assert not user.can_use_whatsapp()


def test_deactivation_revokes_whatsapp(user):
    user.deactivate()

    assert not user.active
    assert not user.whatsapp_authorized
    assert not user.can_use_whatsapp()


def test_user_activation(user):
    user.deactivate()
    user.activate()

    assert user.active
    assert not user.whatsapp_authorized


def test_revoke_whatsapp(user):
    user.revoke_whatsapp()

    assert user.active
    assert not user.can_use_whatsapp()


def test_password_hash_not_in_repr(user):
    assert user.password_hash not in repr(user)


@pytest.fixture
def message():
    return MessageEvent(
        id=uuid4(),
        restaurant_id=uuid4(),
        provider_message_id="wamid.test",
        sender_phone=PhoneNumber("+573001234567"),
        message_type=MessageType.TEXT,
        payload={"text": "private-message"},
    )


def test_message_pending_by_default(message):
    assert message.status == EventStatus.PENDING
    assert not message.is_processed()


def test_completed_message(message):
    message.status = EventStatus.COMPLETED
    assert message.is_processed()


def test_message_payload_not_in_repr(message):
    assert "private-message" not in repr(message)


@pytest.fixture
def automation():
    return AutomationEvent(
        id=uuid4(),
        restaurant_id=uuid4(),
        event_type="order.created",
        idempotency_key="order-created-test",
        payload={},
    )


@pytest.mark.parametrize(
    "status",
    [EventStatus.PENDING, EventStatus.FAILED],
)
def test_automation_can_retry(automation, status):
    automation.status = status
    assert automation.can_retry()


@pytest.mark.parametrize(
    "status",
    [
        EventStatus.PROCESSING,
        EventStatus.COMPLETED,
        EventStatus.DEAD_LETTER,
    ],
)
def test_automation_cannot_retry(automation, status):
    automation.status = status
    assert not automation.can_retry()


def test_automation_max_attempts(automation):
    automation.attempts = automation.max_attempts
    assert not automation.can_retry()


@pytest.fixture
def notification():
    return NotificationDelivery(
        id=uuid4(),
        restaurant_id=uuid4(),
        notification_type=NotificationType.ORDER_CREATED,
        recipient_phone=PhoneNumber("+573001234567"),
        idempotency_key="notification-test",
        payload={},
    )


@pytest.mark.parametrize(
    "status",
    [
        NotificationStatus.DELIVERED,
        NotificationStatus.READ,
    ],
)
def test_notification_delivered(notification, status):
    notification.status = status
    assert notification.is_delivered()


@pytest.mark.parametrize(
    "status",
    [
        NotificationStatus.PENDING,
        NotificationStatus.FAILED,
    ],
)
def test_notification_can_retry(notification, status):
    notification.status = status
    assert notification.can_retry()


@pytest.mark.parametrize(
    "status",
    [
        NotificationStatus.PROCESSING,
        NotificationStatus.SENT,
        NotificationStatus.DELIVERED,
        NotificationStatus.READ,
        NotificationStatus.DEAD_LETTER,
    ],
)
def test_notification_cannot_retry(notification, status):
    notification.status = status
    assert not notification.can_retry()


def test_notification_max_attempts(notification):
    notification.attempts = notification.max_attempts
    assert not notification.can_retry()
