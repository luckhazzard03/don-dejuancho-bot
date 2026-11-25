from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.domain.entities.event import (
    AutomationEvent,
    MessageEvent,
    NotificationDelivery,
)
from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.enums.notification_status import NotificationStatus
from app.domain.enums.notification_type import NotificationType
from app.domain.exceptions import ValidationError
from app.domain.value_objects import PhoneNumber
from app.mappers import (
    AutomationEventMapper,
    MessageEventMapper,
    NotificationDeliveryMapper,
)


@pytest.fixture
def message():
    return MessageEvent(
        id=uuid4(),
        restaurant_id=uuid4(),
        provider_message_id="wamid.test-001",
        sender_phone=PhoneNumber("+573001234567"),
        message_type=MessageType.TEXT,
        payload={"text": {"body": "Hola"}},
        provider_timestamp=datetime.now(UTC),
    )


@pytest.fixture
def automation(message):
    return AutomationEvent(
        id=uuid4(),
        restaurant_id=message.restaurant_id,
        event_type="message.received",
        idempotency_key="automation-001",
        message_event_id=message.id,
        payload={"message_id": str(message.id)},
    )


@pytest.fixture
def notification(automation):
    return NotificationDelivery(
        id=uuid4(),
        restaurant_id=automation.restaurant_id,
        notification_type=NotificationType.CHATBOT_RESPONSE,
        recipient_phone=PhoneNumber("+573001234567"),
        idempotency_key="notification-001",
        automation_event_id=automation.id,
        payload={"text": {"body": "Bienvenido"}},
    )


@pytest.fixture(
    params=[
        ("message", MessageEventMapper),
        ("automation", AutomationEventMapper),
        ("notification", NotificationDeliveryMapper),
    ]
)
def mapped_event(request):
    fixture_name, mapper_class = request.param
    return request.getfixturevalue(fixture_name), mapper_class()


def test_round_trip(mapped_event):
    entity, mapper = mapped_event
    restored = mapper.to_domain(mapper.to_model(entity))

    assert restored == entity
    assert restored is not entity


def test_payload_isolation(mapped_event):
    entity, mapper = mapped_event
    model = mapper.to_model(entity)

    model.payload["new"] = {"value": 1}

    assert "new" not in entity.payload


def test_restored_payload_isolation(mapped_event):
    entity, mapper = mapped_event
    model = mapper.to_model(entity)
    restored = mapper.to_domain(model)

    restored.payload["new"] = True

    assert "new" not in model.payload


@pytest.mark.parametrize("field", ["id", "restaurant_id"])
def test_identity_protection(mapped_event, field):
    entity, mapper = mapped_event
    model = mapper.to_model(entity)

    different = replace(entity, **{field: uuid4()})

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_original_payload_protection(mapped_event):
    entity, mapper = mapped_event
    model = mapper.to_model(entity)
    entity.payload["modified"] = True

    with pytest.raises(ValidationError):
        mapper.update_model(entity, model)


@pytest.mark.parametrize("attempts", [-1, True, 1.5])
def test_invalid_attempts(mapped_event, attempts):
    entity, mapper = mapped_event
    entity.attempts = attempts

    with pytest.raises(ValidationError):
        mapper.to_model(entity)


@pytest.mark.parametrize(
    "payload",
    [
        {"invalid": object()},
        {"invalid": float("nan")},
        {"invalid": float("inf")},
        [],
    ],
)
def test_invalid_payload(mapped_event, payload):
    entity, mapper = mapped_event
    entity.payload = payload

    with pytest.raises(ValidationError):
        mapper.to_model(entity)


def test_invalid_status(mapped_event):
    entity, mapper = mapped_event
    entity.status = "invalid"

    with pytest.raises(ValidationError):
        mapper.to_model(entity)


def test_message_phone(message):
    model = MessageEventMapper().to_model(message)

    assert model.sender_phone == "+573001234567"


def test_message_processing(message):
    mapper = MessageEventMapper()
    model = mapper.to_model(message)

    message.status = EventStatus.COMPLETED
    message.attempts = 1
    message.processed_at = datetime.now(UTC)

    mapper.update_model(message, model)

    assert mapper.to_domain(model).is_processed()


def test_message_conversation_assignment(message):
    mapper = MessageEventMapper()
    model = mapper.to_model(message)

    message.conversation_id = uuid4()
    mapper.update_model(message, model)

    assert model.conversation_id == message.conversation_id


def test_message_conversation_protection(message):
    mapper = MessageEventMapper()
    message.conversation_id = uuid4()
    model = mapper.to_model(message)

    message.conversation_id = uuid4()

    with pytest.raises(ValidationError):
        mapper.update_model(message, model)


def test_message_provider_protection(message):
    mapper = MessageEventMapper()
    model = mapper.to_model(message)

    message.provider_message_id = "wamid.different"

    with pytest.raises(ValidationError):
        mapper.update_model(message, model)


def test_message_naive_timestamp(message):
    message.provider_timestamp = datetime(2026, 11, 24)

    with pytest.raises(ValidationError):
        MessageEventMapper().to_model(message)


def test_automation_idempotency_protection(automation):
    mapper = AutomationEventMapper()
    model = mapper.to_model(automation)

    automation.idempotency_key = "different"

    with pytest.raises(ValidationError):
        mapper.update_model(automation, model)


def test_automation_lock(automation):
    mapper = AutomationEventMapper()
    model = mapper.to_model(automation)

    automation.status = EventStatus.PROCESSING
    automation.attempts = 1
    automation.locked_at = datetime.now(UTC)
    automation.locked_by = "worker-001"
    automation.lock_token = uuid4()

    mapper.update_model(automation, model)

    restored = mapper.to_domain(model)

    assert restored.lock_token == automation.lock_token
    assert restored.locked_by == "worker-001"
    assert restored.status == EventStatus.PROCESSING


def test_automation_retry(automation):
    automation.status = EventStatus.FAILED
    automation.attempts = 2

    mapper = AutomationEventMapper()
    restored = mapper.to_domain(mapper.to_model(automation))

    assert restored.can_retry()


def test_automation_exhausted(automation):
    automation.status = EventStatus.FAILED
    automation.attempts = automation.max_attempts

    mapper = AutomationEventMapper()
    restored = mapper.to_domain(mapper.to_model(automation))

    assert not restored.can_retry()


def test_automation_invalid_max_attempts(automation):
    automation.max_attempts = 0

    with pytest.raises(ValidationError):
        AutomationEventMapper().to_model(automation)


def test_automation_excessive_attempts(automation):
    automation.attempts = automation.max_attempts + 1

    with pytest.raises(ValidationError):
        AutomationEventMapper().to_model(automation)


def test_notification_phone(notification):
    model = NotificationDeliveryMapper().to_model(notification)

    assert model.recipient_phone == "+573001234567"


def test_notification_sent(notification):
    mapper = NotificationDeliveryMapper()
    model = mapper.to_model(notification)

    notification.status = NotificationStatus.SENT
    notification.provider_message_id = "wamid.sent-001"
    notification.sent_at = datetime.now(UTC)

    mapper.update_model(notification, model)

    assert model.status == NotificationStatus.SENT
    assert model.provider_message_id == "wamid.sent-001"


@pytest.mark.parametrize(
    "status",
    [NotificationStatus.DELIVERED, NotificationStatus.READ],
)
def test_notification_delivered(notification, status):
    notification.status = status

    mapper = NotificationDeliveryMapper()
    restored = mapper.to_domain(mapper.to_model(notification))

    assert restored.is_delivered()


def test_notification_provider_protection(notification):
    mapper = NotificationDeliveryMapper()
    notification.provider_message_id = "wamid.original"
    model = mapper.to_model(notification)

    notification.provider_message_id = "wamid.different"

    with pytest.raises(ValidationError):
        mapper.update_model(notification, model)


def test_notification_key_protection(notification):
    mapper = NotificationDeliveryMapper()
    model = mapper.to_model(notification)

    notification.idempotency_key = "different"

    with pytest.raises(ValidationError):
        mapper.update_model(notification, model)


def test_notification_retry(notification):
    notification.status = NotificationStatus.FAILED
    notification.attempts = 2

    mapper = NotificationDeliveryMapper()
    restored = mapper.to_domain(mapper.to_model(notification))

    assert restored.can_retry()


def test_notification_lock(notification):
    mapper = NotificationDeliveryMapper()
    model = mapper.to_model(notification)

    notification.status = NotificationStatus.PROCESSING
    notification.lock_token = uuid4()
    notification.locked_at = datetime.now(UTC)
    notification.attempts = 1

    mapper.update_model(notification, model)

    assert model.lock_token == notification.lock_token


def test_notification_invalid_attempt_limit(notification):
    notification.max_attempts = 0

    with pytest.raises(ValidationError):
        NotificationDeliveryMapper().to_model(notification)


def test_mapper_rejects_invalid_message_type():
    from uuid import uuid4

    from app.domain.entities.event import MessageEvent
    from app.domain.value_objects import PhoneNumber
    from app.mappers import MessageEventMapper

    event = MessageEvent(
        id=uuid4(),
        restaurant_id=uuid4(),
        provider_message_id="wamid.invalid-type",
        sender_phone=PhoneNumber("3001234567"),
        message_type="invalid",
        payload={"text": "Hola"},
    )

    with pytest.raises(
        ValidationError,
        match="Tipo de mensaje invalido",
    ):
        MessageEventMapper().to_model(event)


def test_mapper_requires_automation_available_at():
    from uuid import uuid4

    from app.domain.entities.event import AutomationEvent
    from app.mappers import AutomationEventMapper

    event = AutomationEvent(
        id=uuid4(),
        restaurant_id=uuid4(),
        event_type="message.received",
        idempotency_key="missing-available-at",
        payload={"text": "Hola"},
        available_at=None,
    )

    with pytest.raises(
        ValidationError,
        match="El evento requiere fecha disponible",
    ):
        AutomationEventMapper().to_model(event)


def test_mapper_rejects_invalid_notification_type():
    from uuid import uuid4

    from app.domain.entities.event import NotificationDelivery
    from app.domain.value_objects import PhoneNumber
    from app.mappers import NotificationDeliveryMapper

    notification = NotificationDelivery(
        id=uuid4(),
        restaurant_id=uuid4(),
        notification_type="invalid",
        recipient_phone=PhoneNumber("3001234567"),
        idempotency_key="invalid-notification-type",
        payload={"text": "Pedido registrado"},
    )

    with pytest.raises(
        ValidationError,
        match="Tipo de notificacion invalido",
    ):
        NotificationDeliveryMapper().to_model(notification)
