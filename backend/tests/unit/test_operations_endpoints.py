from unittest.mock import create_autospec
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.service_dependencies import (
    get_conversation_service,
    get_event_service,
    get_notification_service,
)
from app.api.staff_dependencies import get_current_user
from app.api.v1.router import api_router
from app.core.exceptions import register_exception_handlers
from app.domain.entities.conversation import ConversationSession
from app.domain.entities.event import (
    AutomationEvent,
    MessageEvent,
    NotificationDelivery,
)
from app.domain.entities.user import User
from app.domain.enums.message_type import MessageType
from app.domain.enums.notification_type import NotificationType
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import NotFoundError
from app.domain.value_objects import PhoneNumber
from app.services.conversation_service import ConversationService
from app.services.event_service import EventService
from app.services.notification_service import NotificationService


@pytest.fixture
def user():
    return User(
        id=uuid4(),
        restaurant_id=uuid4(),
        full_name="Administrador",
        email="admin@example.com",
        password_hash="test-hash",
        role=UserRole.OWNER,
    )


@pytest.fixture
def conversation(user):
    return ConversationSession.create(
        restaurant_id=user.restaurant_id,
        phone=PhoneNumber("3001234567"),
    )


@pytest.fixture
def message(user):
    return MessageEvent(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        provider_message_id="wamid.test001",
        sender_phone=PhoneNumber("3001234567"),
        message_type=MessageType.TEXT,
        payload={"text": "Hola"},
    )


@pytest.fixture
def automation(user, message):
    return AutomationEvent(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        event_type="message.received",
        idempotency_key="event-test-001",
        message_event_id=message.id,
        payload={"message_event_id": str(message.id)},
    )


@pytest.fixture
def notification(user):
    return NotificationDelivery(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        notification_type=NotificationType.CHATBOT_RESPONSE,
        recipient_phone=PhoneNumber("3001234567"),
        idempotency_key="notification-test-001",
        payload={"text": "Bienvenido"},
    )


@pytest.fixture
def conversation_service(conversation):
    service = create_autospec(ConversationService, instance=True)

    service.list_conversations.return_value = [conversation]

    for name in (
        "get_conversation",
        "staff_handoff",
        "assign_staff",
        "resume_automation",
        "reset",
    ):
        getattr(service, name).return_value = conversation

    return service


@pytest.fixture
def event_service(message, automation):
    service = create_autospec(EventService, instance=True)

    service.get_message.return_value = message
    service.get_automation_event.return_value = automation

    return service


@pytest.fixture
def notification_service(notification):
    service = create_autospec(NotificationService, instance=True)

    service.get_notification.return_value = notification

    return service


@pytest.fixture
def app(
    user,
    conversation_service,
    event_service,
    notification_service,
):
    application = FastAPI()
    register_exception_handlers(application)
    application.include_router(api_router, prefix="/api/v1")

    application.dependency_overrides.update(
        {
            get_current_user: lambda: user,
            get_conversation_service: lambda: conversation_service,
            get_event_service: lambda: event_service,
            get_notification_service: lambda: notification_service,
        }
    )

    return application


@pytest.fixture
def client(app):
    with TestClient(app) as instance:
        yield instance


def test_list_conversations(client, user, conversation_service):
    response = client.get("/api/v1/conversations")

    assert response.status_code == 200
    assert len(response.json()) == 1

    conversation_service.list_conversations.assert_called_once_with(
        user.restaurant_id,
        limit=50,
        offset=0,
    )


def test_get_conversation(client, conversation):
    response = client.get(f"/api/v1/conversations/{conversation.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(conversation.id)
    assert "context" not in response.json()


@pytest.mark.parametrize(
    ("action", "service_method"),
    [
        ("handoff", "staff_handoff"),
        ("resume", "resume_automation"),
        ("reset", "reset"),
    ],
)
def test_conversation_actions(
    client,
    conversation,
    user,
    conversation_service,
    action,
    service_method,
):
    response = client.post(f"/api/v1/conversations/{conversation.id}/{action}")

    assert response.status_code == 200

    getattr(conversation_service, service_method).assert_called_once_with(
        user.restaurant_id,
        conversation.id,
        user.id,
    )


def test_assign_staff(client, conversation, user, conversation_service):
    assigned_id = uuid4()

    response = client.put(
        f"/api/v1/conversations/{conversation.id}/assign",
        json={"assigned_user_id": str(assigned_id)},
    )

    assert response.status_code == 200

    conversation_service.assign_staff.assert_called_once_with(
        user.restaurant_id,
        conversation.id,
        user.id,
        assigned_id,
    )


def test_assign_invalid_uuid(client, conversation):
    response = client.put(
        f"/api/v1/conversations/{conversation.id}/assign",
        json={"assigned_user_id": "invalid"},
    )

    assert response.status_code == 422


def test_conversation_permission(client, user, conversation_service):
    user.role = UserRole.KITCHEN

    response = client.get("/api/v1/conversations")

    assert response.status_code == 403
    conversation_service.list_conversations.assert_not_called()


def test_conversation_not_found(client, conversation_service):
    conversation_id = uuid4()

    conversation_service.get_conversation.side_effect = NotFoundError(
        "Conversacion", conversation_id
    )

    response = client.get(f"/api/v1/conversations/{conversation_id}")

    assert response.status_code == 404


def test_invalid_pagination(client):
    response = client.get(
        "/api/v1/conversations",
        params={"limit": 501},
    )

    assert response.status_code == 422


def test_get_message_event(client, user, message):
    user.role = UserRole.SUPERADMIN

    response = client.get(f"/api/v1/events/messages/{message.id}")

    assert response.status_code == 200
    assert "payload" not in response.json()
    assert "sender_phone" not in response.json()


def test_get_automation_event(client, user, automation):
    user.role = UserRole.SUPERADMIN

    response = client.get(f"/api/v1/events/automation/{automation.id}")

    assert response.status_code == 200
    assert "payload" not in response.json()
    assert "lock_token" not in response.json()


def test_event_permission(client, message, event_service):
    response = client.get(f"/api/v1/events/messages/{message.id}")

    assert response.status_code == 403
    event_service.get_message.assert_not_called()


def test_get_notification(client, notification, notification_service, user):
    response = client.get(f"/api/v1/notifications/{notification.id}")

    assert response.status_code == 200
    assert "payload" not in response.json()
    assert "lock_token" not in response.json()
    assert "recipient_phone" not in response.json()

    notification_service.get_notification.assert_called_once_with(
        user.restaurant_id,
        notification.id,
    )


def test_notification_permission(client, notification, user):
    user.role = UserRole.KITCHEN

    response = client.get(f"/api/v1/notifications/{notification.id}")

    assert response.status_code == 403


def test_operations_openapi(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert "/api/v1/conversations" in paths
    assert "/api/v1/events/messages/{event_id}" in paths
    assert "/api/v1/events/automation/{event_id}" in paths
    assert "/api/v1/notifications/{notification_id}" in paths
