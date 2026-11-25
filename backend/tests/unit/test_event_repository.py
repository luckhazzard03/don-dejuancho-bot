from copy import deepcopy
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.entities.event import MessageEvent
from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.domain.value_objects.phone_number import PhoneNumber
from app.mappers.event_mapper import MessageEventMapper
from app.repositories.event_repository import SQLAlchemyEventRepository


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def restaurant_id():
    return uuid4()


@pytest.fixture
def message(restaurant_id):
    return MessageEvent(
        id=uuid4(),
        restaurant_id=restaurant_id,
        provider_message_id="wamid.test-message-001",
        sender_phone=PhoneNumber("3001234567"),
        message_type=MessageType.TEXT,
        payload={"text": {"body": "Hola"}},
        provider_timestamp=datetime.now(UTC),
    )


@pytest.fixture
def message_model(message):
    return MessageEventMapper().to_model(message)


@pytest.fixture
def repository(session):
    return SQLAlchemyEventRepository(session)


def scalar_result(*, one=None, rows=None):
    result = MagicMock()
    result.one_or_none.return_value = one
    result.all.return_value = rows or []
    return result


def compiled(session):
    statement = session.scalars.call_args.args[0]

    return statement.compile(
        dialect=postgresql.dialect(),
    )


def sql(session):
    return str(compiled(session))


def integrity_error(constraint):
    original = Exception("Database integrity error")

    original.diag = SimpleNamespace(
        constraint_name=constraint,
    )

    return IntegrityError("INSERT", {}, original)


def test_add_message(repository, session, message):
    repository.add_message(message)

    model = session.add.call_args.args[0]

    assert MessageEventMapper().to_domain(model) == message

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


@pytest.mark.parametrize(
    "status",
    [
        EventStatus.PROCESSING,
        EventStatus.COMPLETED,
        EventStatus.FAILED,
        EventStatus.DEAD_LETTER,
    ],
)
def test_add_message_invalid_status(
    repository,
    session,
    message,
    status,
):
    message.status = status

    with pytest.raises(ValidationError):
        repository.add_message(message)

    session.add.assert_not_called()
    session.flush.assert_not_called()


@pytest.mark.parametrize("attempts", [-1, 1, 5])
def test_add_message_invalid_attempts(
    repository,
    session,
    message,
    attempts,
):
    message.attempts = attempts

    with pytest.raises(ValidationError):
        repository.add_message(message)

    session.add.assert_not_called()


def test_add_message_processed_at(
    repository,
    session,
    message,
):
    message.processed_at = datetime.now(UTC)

    with pytest.raises(ValidationError):
        repository.add_message(message)

    session.add.assert_not_called()


def test_add_message_with_error(
    repository,
    session,
    message,
):
    message.last_error = "Previous failure"

    with pytest.raises(ValidationError):
        repository.add_message(message)

    session.add.assert_not_called()


def test_add_message_invalid_payload(
    repository,
    session,
    message,
):
    message.payload = {"invalid": object()}

    with pytest.raises(ValidationError):
        repository.add_message(message)

    session.add.assert_not_called()
    session.flush.assert_not_called()


def test_add_duplicate_message(
    repository,
    session,
    message,
):
    session.flush.side_effect = integrity_error(
        "uq_message_events_provider_id",
    )

    with pytest.raises(ConflictError) as error:
        repository.add_message(message)

    assert error.value.code == "MESSAGE_PROVIDER_ID_CONFLICT"

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


@pytest.mark.parametrize(
    "constraint",
    ["unknown_constraint", None],
)
def test_preserves_unknown_integrity_error(
    repository,
    session,
    message,
    constraint,
):
    original = integrity_error(constraint)

    session.flush.side_effect = original

    with pytest.raises(IntegrityError) as error:
        repository.add_message(message)

    assert error.value is original


@pytest.mark.parametrize("for_update", [False, True])
def test_get_message(
    repository,
    session,
    message,
    message_model,
    for_update,
):
    session.scalars.return_value = scalar_result(
        one=message_model,
    )

    result = repository.get_message(
        message.restaurant_id,
        message.id,
        for_update=for_update,
    )

    assert result == message

    assert ("FOR UPDATE" in sql(session)) == for_update

    params = compiled(session).params.values()

    assert message.restaurant_id in params
    assert message.id in params


def test_get_message_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_message(
            restaurant_id,
            uuid4(),
        )
        is None
    )


def test_get_message_by_provider_id(
    repository,
    session,
    message,
    message_model,
):
    session.scalars.return_value = scalar_result(
        one=message_model,
    )

    result = repository.get_message_by_provider_id(
        message.restaurant_id,
        message.provider_message_id,
    )

    assert result == message

    params = compiled(session).params.values()

    assert message.restaurant_id in params
    assert message.provider_message_id in params
    assert "FOR UPDATE" not in sql(session)


def test_get_message_by_provider_id_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_message_by_provider_id(
            restaurant_id,
            "wamid.unknown",
        )
        is None
    )


@pytest.mark.parametrize(
    "provider_id",
    ["", " ", None, 123, "a" * 256],
)
def test_invalid_provider_id(
    repository,
    session,
    restaurant_id,
    provider_id,
):
    with pytest.raises(ValidationError):
        repository.get_message_by_provider_id(
            restaurant_id,
            provider_id,
        )

    session.scalars.assert_not_called()


def test_update_message(
    repository,
    session,
    message,
    message_model,
):
    session.scalars.return_value = scalar_result(
        one=message_model,
    )

    message.status = EventStatus.PROCESSING
    message.attempts = 1
    message.conversation_id = uuid4()

    repository.update_message(message)

    assert message_model.status == EventStatus.PROCESSING
    assert message_model.attempts == 1
    assert message_model.conversation_id == message.conversation_id

    assert "FOR UPDATE" in sql(session)

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_message_not_found(
    repository,
    session,
    message,
):
    session.scalars.return_value = scalar_result()

    with pytest.raises(NotFoundError):
        repository.update_message(message)

    session.flush.assert_not_called()


def test_complete_message(
    repository,
    session,
    message,
    message_model,
):
    session.scalars.return_value = scalar_result(
        one=message_model,
    )

    message.status = EventStatus.COMPLETED
    message.attempts = 1
    message.processed_at = datetime.now(UTC)

    repository.update_message(message)

    assert message_model.status == EventStatus.COMPLETED
    assert message_model.processed_at == message.processed_at


def test_complete_message_requires_timestamp(
    repository,
    session,
    message,
    message_model,
):
    session.scalars.return_value = scalar_result(
        one=message_model,
    )

    message.status = EventStatus.COMPLETED

    with pytest.raises(ValidationError):
        repository.update_message(message)

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "status",
    [EventStatus.COMPLETED, EventStatus.DEAD_LETTER],
)
def test_finalized_message_cannot_reopen(
    repository,
    session,
    message,
    status,
):
    message.status = status
    message.processed_at = datetime.now(UTC)

    model = MessageEventMapper().to_model(message)

    session.scalars.return_value = scalar_result(one=model)

    stale = deepcopy(message)
    stale.status = EventStatus.PENDING

    with pytest.raises(ConflictError) as error:
        repository.update_message(stale)

    assert error.value.code == "MESSAGE_ALREADY_FINALIZED"

    session.flush.assert_not_called()


def test_finalized_message_unchanged(
    repository,
    session,
    message,
):
    message.status = EventStatus.COMPLETED
    message.processed_at = datetime.now(UTC)

    model = MessageEventMapper().to_model(message)

    session.scalars.return_value = scalar_result(one=model)

    repository.update_message(message)

    session.flush.assert_called_once()


def test_message_attempts_cannot_decrease(
    repository,
    session,
    message,
    message_model,
):
    message_model.attempts = 3
    message.attempts = 2

    session.scalars.return_value = scalar_result(
        one=message_model,
    )

    with pytest.raises(ConflictError) as error:
        repository.update_message(message)

    assert error.value.code == "MESSAGE_ATTEMPTS_CONFLICT"

    session.flush.assert_not_called()


def test_original_message_cannot_change(
    repository,
    session,
    message,
    message_model,
):
    session.scalars.return_value = scalar_result(
        one=message_model,
    )

    message.payload = {"text": {"body": "Modified"}}

    with pytest.raises(ValidationError):
        repository.update_message(message)

    assert message_model.payload == {
        "text": {"body": "Hola"},
    }

    session.flush.assert_not_called()


def test_message_conversation_cannot_change(
    repository,
    session,
    message,
    message_model,
):
    message_model.conversation_id = uuid4()
    message.conversation_id = uuid4()

    session.scalars.return_value = scalar_result(
        one=message_model,
    )

    with pytest.raises(ValidationError):
        repository.update_message(message)

    session.flush.assert_not_called()


def test_injected_message_mapper(
    session,
    message,
    message_model,
):
    mapper = MagicMock(spec=MessageEventMapper)
    mapper.to_domain.return_value = message

    session.scalars.return_value = scalar_result(
        one=message_model,
    )

    repository = SQLAlchemyEventRepository(
        session,
        message_mapper=mapper,
    )

    assert (
        repository.get_message(
            message.restaurant_id,
            message.id,
        )
        == message
    )

    mapper.to_domain.assert_called_once_with(message_model)


def test_message_queries_do_not_manage_transactions(
    repository,
    session,
    message,
):
    session.scalars.return_value = scalar_result()

    repository.get_message(
        message.restaurant_id,
        message.id,
    )

    repository.get_message_by_provider_id(
        message.restaurant_id,
        message.provider_message_id,
    )

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.flush.assert_not_called()


@pytest.fixture
def automation(restaurant_id):
    from app.domain.entities.event import AutomationEvent

    return AutomationEvent(
        id=uuid4(),
        restaurant_id=restaurant_id,
        event_type="message.received",
        idempotency_key="automation-test-001",
        payload={"message": "Hola"},
    )


@pytest.fixture
def automation_model(automation):
    from app.mappers.event_mapper import AutomationEventMapper

    return AutomationEventMapper().to_model(automation)


def test_add_automation(
    repository,
    session,
    automation,
):
    from app.mappers.event_mapper import AutomationEventMapper

    repository.add_automation(automation)

    model = session.add.call_args.args[0]

    assert AutomationEventMapper().to_domain(model) == automation

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


@pytest.mark.parametrize(
    "status",
    [
        EventStatus.PROCESSING,
        EventStatus.COMPLETED,
        EventStatus.FAILED,
        EventStatus.DEAD_LETTER,
    ],
)
def test_add_automation_invalid_status(
    repository,
    session,
    automation,
    status,
):
    automation.status = status

    with pytest.raises(ValidationError):
        repository.add_automation(automation)

    session.add.assert_not_called()


def test_add_automation_invalid_attempts(
    repository,
    session,
    automation,
):
    automation.attempts = 1

    with pytest.raises(ValidationError):
        repository.add_automation(automation)

    session.add.assert_not_called()


@pytest.mark.parametrize(
    "field",
    [
        "locked_at",
        "locked_by",
        "lock_token",
        "processed_at",
        "last_error",
    ],
)
def test_add_automation_rejects_processing_metadata(
    repository,
    session,
    automation,
    field,
):
    setattr(automation, field, "invalid")

    with pytest.raises(ValidationError):
        repository.add_automation(automation)

    session.add.assert_not_called()


def test_add_duplicate_automation(
    repository,
    session,
    automation,
):
    session.flush.side_effect = integrity_error(
        "uq_automation_events_idempotency",
    )

    with pytest.raises(ConflictError) as error:
        repository.add_automation(automation)

    assert error.value.code == "AUTOMATION_IDEMPOTENCY_CONFLICT"

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


@pytest.mark.parametrize("for_update", [False, True])
def test_get_automation(
    repository,
    session,
    automation,
    automation_model,
    for_update,
):
    session.scalars.return_value = scalar_result(
        one=automation_model,
    )

    result = repository.get_automation(
        automation.restaurant_id,
        automation.id,
        for_update=for_update,
    )

    assert result == automation
    assert ("FOR UPDATE" in sql(session)) == for_update

    params = compiled(session).params.values()

    assert automation.restaurant_id in params
    assert automation.id in params


def test_get_automation_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_automation(
            restaurant_id,
            uuid4(),
        )
        is None
    )


def test_get_automation_by_key(
    repository,
    session,
    automation,
    automation_model,
):
    session.scalars.return_value = scalar_result(
        one=automation_model,
    )

    assert (
        repository.get_automation_by_key(
            automation.restaurant_id,
            automation.idempotency_key,
        )
        == automation
    )

    params = compiled(session).params.values()

    assert automation.restaurant_id in params
    assert automation.idempotency_key in params


def test_get_automation_by_key_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_automation_by_key(
            restaurant_id,
            "unknown-key",
        )
        is None
    )


@pytest.mark.parametrize("key", ["", " ", None, "a" * 151])
def test_get_automation_invalid_key(
    repository,
    session,
    restaurant_id,
    key,
):
    with pytest.raises(ValidationError):
        repository.get_automation_by_key(
            restaurant_id,
            key,
        )

    session.scalars.assert_not_called()


def test_claim_automation_events(
    repository,
    session,
    automation,
    automation_model,
):
    now = datetime.now(UTC)

    session.scalars.return_value = scalar_result(
        rows=[automation_model],
    )

    result = repository.claim_automation_events(
        automation.restaurant_id,
        worker_id="worker-001",
        now=now,
        limit=10,
    )

    assert len(result) == 1

    event = result[0]

    assert event.status == EventStatus.PROCESSING
    assert event.attempts == 1
    assert event.locked_at == now
    assert event.locked_by == "worker-001"
    assert event.lock_token is not None

    statement = sql(session)

    assert "FOR UPDATE SKIP LOCKED" in statement
    assert "available_at <=" in statement
    assert "attempts <" in statement
    assert "lock_token IS NULL" in statement
    assert "locked_at IS NULL" in statement
    assert "locked_by IS NULL" in statement

    params = compiled(session).params.values()

    assert automation.restaurant_id in params
    assert now in params
    assert 10 in params

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_claim_automation_empty(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.claim_automation_events(
            restaurant_id,
            worker_id="worker-001",
            now=datetime.now(UTC),
        )
        == []
    )

    session.flush.assert_not_called()


def test_claim_assigns_unique_tokens(
    repository,
    session,
    automation,
):
    from app.mappers.event_mapper import AutomationEventMapper

    second = deepcopy(automation)
    second.id = uuid4()
    second.idempotency_key = "automation-test-002"

    mapper = AutomationEventMapper()

    session.scalars.return_value = scalar_result(
        rows=[
            mapper.to_model(automation),
            mapper.to_model(second),
        ],
    )

    result = repository.claim_automation_events(
        automation.restaurant_id,
        worker_id="worker-001",
        now=datetime.now(UTC),
    )

    assert len(result) == 2
    assert result[0].lock_token != result[1].lock_token


@pytest.mark.parametrize(
    "limit",
    [0, -1, 501, True, 1.5, None],
)
def test_claim_automation_invalid_limit(
    repository,
    session,
    restaurant_id,
    limit,
):
    with pytest.raises(ValidationError):
        repository.claim_automation_events(
            restaurant_id,
            worker_id="worker-001",
            now=datetime.now(UTC),
            limit=limit,
        )

    session.scalars.assert_not_called()


@pytest.mark.parametrize(
    "now",
    [None, "invalid", datetime(2026, 1, 1)],
)
def test_claim_automation_invalid_date(
    repository,
    session,
    restaurant_id,
    now,
):
    with pytest.raises(ValidationError):
        repository.claim_automation_events(
            restaurant_id,
            worker_id="worker-001",
            now=now,
        )

    session.scalars.assert_not_called()


@pytest.mark.parametrize(
    "worker_id",
    ["", " ", None, "a" * 101],
)
def test_claim_automation_invalid_worker(
    repository,
    session,
    restaurant_id,
    worker_id,
):
    with pytest.raises(ValidationError):
        repository.claim_automation_events(
            restaurant_id,
            worker_id=worker_id,
            now=datetime.now(UTC),
        )

    session.scalars.assert_not_called()


@pytest.fixture
def claimed_automation(automation):
    automation.status = EventStatus.PROCESSING
    automation.attempts = 1
    automation.locked_at = datetime.now(UTC)
    automation.locked_by = "worker-001"
    automation.lock_token = uuid4()

    return automation


def configure_automation_update(session, event):
    from app.mappers.event_mapper import AutomationEventMapper

    model = AutomationEventMapper().to_model(event)

    session.scalars.return_value = scalar_result(one=model)

    return model


def finish_automation(event, status=EventStatus.COMPLETED):
    token = event.lock_token

    event.status = status
    event.lock_token = None
    event.locked_at = None
    event.locked_by = None

    if status is EventStatus.FAILED:
        event.processed_at = None
    else:
        event.processed_at = datetime.now(UTC)

    return token


@pytest.mark.parametrize(
    "status",
    [
        EventStatus.COMPLETED,
        EventStatus.FAILED,
        EventStatus.DEAD_LETTER,
    ],
)
def test_update_automation(
    repository,
    session,
    claimed_automation,
    status,
):
    event = claimed_automation

    model = configure_automation_update(session, event)

    token = finish_automation(event, status)

    assert (
        repository.update_automation(
            event,
            expected_lock_token=token,
        )
        is True
    )

    assert model.status == status
    assert model.lock_token is None
    assert model.locked_at is None
    assert model.locked_by is None
    assert model.attempts == 1
    assert "FOR UPDATE" in sql(session)

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_automation_not_found(
    repository,
    session,
    claimed_automation,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.update_automation(
            claimed_automation,
            expected_lock_token=claimed_automation.lock_token,
        )
        is False
    )

    session.flush.assert_not_called()


def test_update_automation_rejects_stale_token(
    repository,
    session,
    claimed_automation,
):
    model = configure_automation_update(
        session,
        claimed_automation,
    )

    assert (
        repository.update_automation(
            claimed_automation,
            expected_lock_token=uuid4(),
        )
        is False
    )

    assert model.status == EventStatus.PROCESSING

    session.flush.assert_not_called()


def test_update_automation_not_processing(
    repository,
    session,
    claimed_automation,
):
    model = configure_automation_update(
        session,
        claimed_automation,
    )

    model.status = EventStatus.COMPLETED

    assert (
        repository.update_automation(
            claimed_automation,
            expected_lock_token=claimed_automation.lock_token,
        )
        is False
    )

    session.flush.assert_not_called()


@pytest.mark.parametrize("token", [None, "", "invalid"])
def test_update_automation_invalid_token(
    repository,
    session,
    claimed_automation,
    token,
):
    with pytest.raises(ValidationError):
        repository.update_automation(
            claimed_automation,
            expected_lock_token=token,
        )

    session.scalars.assert_not_called()


@pytest.mark.parametrize("field", ["attempts", "max_attempts"])
def test_update_automation_attempts_immutable(
    repository,
    session,
    claimed_automation,
    field,
):
    event = claimed_automation

    configure_automation_update(session, event)

    token = finish_automation(event)

    setattr(event, field, getattr(event, field) + 1)

    with pytest.raises(ConflictError) as error:
        repository.update_automation(
            event,
            expected_lock_token=token,
        )

    assert error.value.code == "AUTOMATION_ATTEMPTS_CONFLICT"

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "status",
    [EventStatus.PENDING, EventStatus.PROCESSING],
)
def test_update_automation_invalid_status(
    repository,
    session,
    claimed_automation,
    status,
):
    event = claimed_automation

    configure_automation_update(session, event)

    token = finish_automation(event, status)

    with pytest.raises(ValidationError):
        repository.update_automation(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


def test_update_automation_exhausted_attempts(
    repository,
    session,
    claimed_automation,
):
    event = claimed_automation
    event.attempts = event.max_attempts

    configure_automation_update(session, event)

    token = finish_automation(event, EventStatus.FAILED)

    with pytest.raises(ValidationError):
        repository.update_automation(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


def test_update_failed_automation_processed_at(
    repository,
    session,
    claimed_automation,
):
    event = claimed_automation

    configure_automation_update(session, event)

    token = finish_automation(event, EventStatus.FAILED)
    event.processed_at = datetime.now(UTC)

    with pytest.raises(ValidationError):
        repository.update_automation(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


def test_update_completed_automation_requires_date(
    repository,
    session,
    claimed_automation,
):
    event = claimed_automation

    configure_automation_update(session, event)

    token = finish_automation(event)
    event.processed_at = None

    with pytest.raises(ValidationError):
        repository.update_automation(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "field",
    ["lock_token", "locked_at", "locked_by"],
)
def test_update_automation_requires_lock_release(
    repository,
    session,
    claimed_automation,
    field,
):
    event = claimed_automation

    configure_automation_update(session, event)

    token = finish_automation(event)

    setattr(event, field, "not-released")

    with pytest.raises(ValidationError):
        repository.update_automation(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


def test_update_automation_payload_immutable(
    repository,
    session,
    claimed_automation,
):
    event = claimed_automation

    configure_automation_update(session, event)

    token = finish_automation(event)

    event.payload = {"modified": True}

    with pytest.raises(ValidationError):
        repository.update_automation(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


@pytest.fixture
def notification(restaurant_id):
    from app.domain.entities.event import NotificationDelivery
    from app.domain.enums.notification_type import NotificationType

    return NotificationDelivery(
        id=uuid4(),
        restaurant_id=restaurant_id,
        notification_type=NotificationType.ORDER_CREATED,
        recipient_phone=PhoneNumber("3001234567"),
        idempotency_key="notification-test-001",
        payload={"text": "Pedido registrado"},
    )


@pytest.fixture
def notification_model(notification):
    from app.mappers.event_mapper import NotificationDeliveryMapper

    return NotificationDeliveryMapper().to_model(notification)


def test_add_notification(repository, session, notification):
    from app.mappers.event_mapper import NotificationDeliveryMapper

    repository.add_notification(notification)

    model = session.add.call_args.args[0]

    assert NotificationDeliveryMapper().to_domain(model) == notification

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


@pytest.mark.parametrize(
    "status",
    ["processing", "sent", "delivered", "read", "failed", "dead_letter"],
)
def test_add_notification_invalid_status(
    repository,
    session,
    notification,
    status,
):
    from app.domain.enums.notification_status import NotificationStatus

    notification.status = NotificationStatus(status)

    with pytest.raises(ValidationError):
        repository.add_notification(notification)

    session.add.assert_not_called()


def test_add_notification_invalid_attempts(
    repository,
    session,
    notification,
):
    notification.attempts = 1

    with pytest.raises(ValidationError):
        repository.add_notification(notification)

    session.add.assert_not_called()


@pytest.mark.parametrize(
    "field",
    [
        "provider_message_id",
        "locked_at",
        "lock_token",
        "sent_at",
        "delivered_at",
        "read_at",
        "last_error",
    ],
)
def test_add_notification_invalid_metadata(
    repository,
    session,
    notification,
    field,
):
    setattr(notification, field, "invalid")

    with pytest.raises(ValidationError):
        repository.add_notification(notification)

    session.add.assert_not_called()


@pytest.mark.parametrize(
    "constraint,code",
    [
        (
            "uq_notification_deliveries_idempotency",
            "NOTIFICATION_IDEMPOTENCY_CONFLICT",
        ),
        (
            "uq_notification_deliveries_provider_id",
            "NOTIFICATION_PROVIDER_ID_CONFLICT",
        ),
    ],
)
def test_notification_integrity_conflicts(
    repository,
    session,
    notification,
    constraint,
    code,
):
    session.flush.side_effect = integrity_error(constraint)

    with pytest.raises(ConflictError) as error:
        repository.add_notification(notification)

    assert error.value.code == code

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


@pytest.mark.parametrize("for_update", [False, True])
def test_get_notification(
    repository,
    session,
    notification,
    notification_model,
    for_update,
):
    session.scalars.return_value = scalar_result(
        one=notification_model,
    )

    assert (
        repository.get_notification(
            notification.restaurant_id,
            notification.id,
            for_update=for_update,
        )
        == notification
    )

    assert ("FOR UPDATE" in sql(session)) == for_update

    params = compiled(session).params.values()

    assert notification.restaurant_id in params
    assert notification.id in params


def test_get_notification_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_notification(
            restaurant_id,
            uuid4(),
        )
        is None
    )


def test_get_notification_by_key(
    repository,
    session,
    notification,
    notification_model,
):
    session.scalars.return_value = scalar_result(
        one=notification_model,
    )

    assert (
        repository.get_notification_by_key(
            notification.restaurant_id,
            notification.idempotency_key,
        )
        == notification
    )

    params = compiled(session).params.values()

    assert notification.restaurant_id in params
    assert notification.idempotency_key in params


def test_get_notification_by_key_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_notification_by_key(
            restaurant_id,
            "unknown",
        )
        is None
    )


def test_get_notification_by_provider_id(
    repository,
    session,
    notification,
    notification_model,
):
    notification.provider_message_id = "wamid.outgoing-001"
    notification_model.provider_message_id = notification.provider_message_id

    session.scalars.return_value = scalar_result(
        one=notification_model,
    )

    assert (
        repository.get_notification_by_provider_id(
            notification.restaurant_id,
            notification.provider_message_id,
        )
        == notification
    )

    params = compiled(session).params.values()

    assert notification.restaurant_id in params
    assert notification.provider_message_id in params


def test_get_notification_by_provider_id_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_notification_by_provider_id(
            restaurant_id,
            "wamid.unknown",
        )
        is None
    )


@pytest.mark.parametrize(
    "method,max_length",
    [
        ("get_notification_by_key", 150),
        ("get_notification_by_provider_id", 255),
    ],
)
@pytest.mark.parametrize("key", ["", " ", None, 123, "oversized"])
def test_notification_invalid_keys(
    repository,
    session,
    restaurant_id,
    method,
    max_length,
    key,
):
    if key == "oversized":
        key = "a" * (max_length + 1)

    with pytest.raises(ValidationError):
        getattr(repository, method)(restaurant_id, key)

    session.scalars.assert_not_called()


def test_claim_notifications(
    repository,
    session,
    notification,
    notification_model,
):
    from app.domain.enums.notification_status import NotificationStatus

    now = datetime.now(UTC)

    session.scalars.return_value = scalar_result(
        rows=[notification_model],
    )

    result = repository.claim_notifications(
        notification.restaurant_id,
        now=now,
        limit=10,
    )

    assert len(result) == 1

    event = result[0]

    assert event.status == NotificationStatus.PROCESSING
    assert event.attempts == 1
    assert event.locked_at == now
    assert event.lock_token is not None
    assert event.next_retry_at is None

    statement = sql(session)

    assert "FOR UPDATE SKIP LOCKED" in statement
    assert "next_retry_at IS NULL" in statement
    assert "next_retry_at <=" in statement
    assert "attempts <" in statement
    assert "lock_token IS NULL" in statement
    assert "provider_message_id IS NULL" in statement
    assert "sent_at IS NULL" in statement

    params = compiled(session).params.values()

    assert notification.restaurant_id in params
    assert now in params
    assert 10 in params

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_claim_notifications_empty(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.claim_notifications(
            restaurant_id,
            now=datetime.now(UTC),
        )
        == []
    )

    session.flush.assert_not_called()


def test_claim_notifications_unique_tokens(
    repository,
    session,
    notification,
):
    from app.mappers.event_mapper import NotificationDeliveryMapper

    second = deepcopy(notification)
    second.id = uuid4()
    second.idempotency_key = "notification-test-002"

    mapper = NotificationDeliveryMapper()

    session.scalars.return_value = scalar_result(
        rows=[
            mapper.to_model(notification),
            mapper.to_model(second),
        ],
    )

    result = repository.claim_notifications(
        notification.restaurant_id,
        now=datetime.now(UTC),
    )

    assert len(result) == 2
    assert result[0].lock_token != result[1].lock_token


@pytest.mark.parametrize("limit", [0, -1, 501, True, 1.5, None])
def test_claim_notifications_invalid_limit(
    repository,
    session,
    restaurant_id,
    limit,
):
    with pytest.raises(ValidationError):
        repository.claim_notifications(
            restaurant_id,
            now=datetime.now(UTC),
            limit=limit,
        )

    session.scalars.assert_not_called()


@pytest.mark.parametrize(
    "now",
    [None, "invalid", datetime(2026, 1, 1)],
)
def test_claim_notifications_invalid_date(
    repository,
    session,
    restaurant_id,
    now,
):
    with pytest.raises(ValidationError):
        repository.claim_notifications(
            restaurant_id,
            now=now,
        )

    session.scalars.assert_not_called()


@pytest.fixture
def claimed_notification(notification):
    from app.domain.enums.notification_status import NotificationStatus

    notification.status = NotificationStatus.PROCESSING
    notification.attempts = 1
    notification.locked_at = datetime.now(UTC)
    notification.lock_token = uuid4()

    return notification


def configure_notification_update(session, notification):
    from app.mappers.event_mapper import NotificationDeliveryMapper

    model = NotificationDeliveryMapper().to_model(notification)

    session.scalars.return_value = scalar_result(one=model)

    return model


def finish_notification(notification, status="sent"):
    from datetime import timedelta

    from app.domain.enums.notification_status import NotificationStatus

    token = notification.lock_token

    notification.status = NotificationStatus(status)
    notification.lock_token = None
    notification.locked_at = None

    if status == "sent":
        notification.provider_message_id = "wamid.sent-001"
        notification.sent_at = datetime.now(UTC)

    elif status == "failed":
        notification.next_retry_at = datetime.now(UTC) + timedelta(seconds=30)
        notification.last_error = "Temporary failure"

    elif status == "dead_letter":
        notification.last_error = "Permanent failure"

    return token


@pytest.mark.parametrize(
    "status",
    ["sent", "failed", "dead_letter"],
)
def test_update_notification(
    repository,
    session,
    claimed_notification,
    status,
):
    event = claimed_notification

    model = configure_notification_update(session, event)

    token = finish_notification(event, status)

    assert (
        repository.update_notification(
            event,
            expected_lock_token=token,
        )
        is True
    )

    assert model.status.value == status
    assert model.lock_token is None
    assert model.locked_at is None
    assert model.attempts == 1
    assert model.provider_message_id == event.provider_message_id
    assert model.sent_at == event.sent_at
    assert model.next_retry_at == event.next_retry_at
    assert "FOR UPDATE" in sql(session)

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_notification_not_found(
    repository,
    session,
    claimed_notification,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.update_notification(
            claimed_notification,
            expected_lock_token=claimed_notification.lock_token,
        )
        is False
    )

    session.flush.assert_not_called()


def test_update_notification_stale_token(
    repository,
    session,
    claimed_notification,
):
    configure_notification_update(session, claimed_notification)

    assert (
        repository.update_notification(
            claimed_notification,
            expected_lock_token=uuid4(),
        )
        is False
    )

    session.flush.assert_not_called()


def test_update_notification_not_processing(
    repository,
    session,
    claimed_notification,
):
    from app.domain.enums.notification_status import NotificationStatus

    model = configure_notification_update(
        session,
        claimed_notification,
    )

    model.status = NotificationStatus.SENT

    assert (
        repository.update_notification(
            claimed_notification,
            expected_lock_token=claimed_notification.lock_token,
        )
        is False
    )

    session.flush.assert_not_called()


@pytest.mark.parametrize("token", [None, "", "invalid"])
def test_update_notification_invalid_token(
    repository,
    session,
    claimed_notification,
    token,
):
    with pytest.raises(ValidationError):
        repository.update_notification(
            claimed_notification,
            expected_lock_token=token,
        )

    session.scalars.assert_not_called()


@pytest.mark.parametrize("field", ["attempts", "max_attempts"])
def test_update_notification_attempts_immutable(
    repository,
    session,
    claimed_notification,
    field,
):
    event = claimed_notification

    configure_notification_update(session, event)

    token = finish_notification(event)

    setattr(event, field, getattr(event, field) + 1)

    with pytest.raises(ConflictError) as error:
        repository.update_notification(
            event,
            expected_lock_token=token,
        )

    assert error.value.code == "NOTIFICATION_ATTEMPTS_CONFLICT"

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "status",
    ["pending", "processing", "delivered", "read"],
)
def test_update_notification_invalid_status(
    repository,
    session,
    claimed_notification,
    status,
):
    event = claimed_notification

    configure_notification_update(session, event)

    token = finish_notification(event, status)

    with pytest.raises(ValidationError):
        repository.update_notification(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


def test_update_notification_invalid_status_type(
    repository,
    session,
    claimed_notification,
):
    event = claimed_notification

    configure_notification_update(session, event)

    token = finish_notification(event)
    event.status = "sent"

    with pytest.raises(ValidationError):
        repository.update_notification(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "field",
    ["lock_token", "locked_at", "delivered_at", "read_at"],
)
def test_update_notification_invalid_metadata(
    repository,
    session,
    claimed_notification,
    field,
):
    event = claimed_notification

    configure_notification_update(session, event)

    token = finish_notification(event)

    setattr(event, field, "invalid")

    with pytest.raises(ValidationError):
        repository.update_notification(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("provider_message_id", None),
        ("sent_at", None),
        ("next_retry_at", datetime.now(UTC)),
    ],
)
def test_sent_notification_requires_valid_metadata(
    repository,
    session,
    claimed_notification,
    field,
    value,
):
    event = claimed_notification

    configure_notification_update(session, event)

    token = finish_notification(event)

    setattr(event, field, value)

    with pytest.raises(ValidationError):
        repository.update_notification(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


def test_failed_notification_exhausted_attempts(
    repository,
    session,
    claimed_notification,
):
    event = claimed_notification

    event.attempts = event.max_attempts

    configure_notification_update(session, event)

    token = finish_notification(event, "failed")

    with pytest.raises(ValidationError):
        repository.update_notification(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("provider_message_id", "wamid.invalid"),
        ("sent_at", datetime.now(UTC)),
        ("next_retry_at", None),
        ("next_retry_at", datetime(2020, 1, 1, tzinfo=UTC)),
    ],
)
def test_failed_notification_invalid_metadata(
    repository,
    session,
    claimed_notification,
    field,
    value,
):
    event = claimed_notification

    configure_notification_update(session, event)

    token = finish_notification(event, "failed")

    setattr(event, field, value)

    with pytest.raises(ValidationError):
        repository.update_notification(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


def test_dead_letter_notification_cannot_retry(
    repository,
    session,
    claimed_notification,
):
    event = claimed_notification

    configure_notification_update(session, event)

    token = finish_notification(event, "dead_letter")

    event.next_retry_at = datetime.now(UTC)

    with pytest.raises(ValidationError):
        repository.update_notification(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


def test_notification_payload_immutable(
    repository,
    session,
    claimed_notification,
):
    event = claimed_notification

    configure_notification_update(session, event)

    token = finish_notification(event)

    event.payload = {"modified": True}

    with pytest.raises(ValidationError):
        repository.update_notification(
            event,
            expected_lock_token=token,
        )

    session.flush.assert_not_called()


@pytest.fixture
def recovery_dates():
    from datetime import timedelta

    now = datetime.now(UTC)

    return now - timedelta(minutes=5), now


@pytest.mark.parametrize("exhausted", [False, True])
def test_recover_stale_automation(
    repository,
    session,
    claimed_automation,
    recovery_dates,
    exhausted,
):
    cutoff, now = recovery_dates

    event = claimed_automation
    event.locked_at = cutoff

    if exhausted:
        event.attempts = event.max_attempts

    model = configure_automation_update(session, event)

    session.scalars.return_value = scalar_result(rows=[model])

    result = repository.recover_stale_automations(
        event.restaurant_id,
        locked_before=cutoff,
        now=now,
    )

    assert result == 1
    assert model.locked_at is None
    assert model.locked_by is None
    assert model.lock_token is None
    assert model.attempts == event.attempts
    assert model.last_error == "AUTOMATION_LOCK_EXPIRED"

    if exhausted:
        assert model.status == EventStatus.DEAD_LETTER
        assert model.processed_at == now
    else:
        assert model.status == EventStatus.FAILED
        assert model.available_at == now
        assert model.processed_at is None

    assert "FOR UPDATE SKIP LOCKED" in sql(session)
    assert "locked_at <=" in sql(session)

    params = compiled(session).params.values()

    assert event.restaurant_id in params
    assert cutoff in params
    assert 100 in params

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_recovered_automation_rejects_old_worker(
    repository,
    session,
    claimed_automation,
    recovery_dates,
):
    cutoff, now = recovery_dates

    event = claimed_automation
    event.locked_at = cutoff

    model = configure_automation_update(session, event)

    session.scalars.return_value = scalar_result(rows=[model])

    old_token = event.lock_token

    repository.recover_stale_automations(
        event.restaurant_id,
        locked_before=cutoff,
        now=now,
    )

    session.scalars.return_value = scalar_result(one=model)
    session.flush.reset_mock()

    finish_automation(event)

    assert (
        repository.update_automation(
            event,
            expected_lock_token=old_token,
        )
        is False
    )

    session.flush.assert_not_called()


def test_recovered_automation_receives_new_token(
    repository,
    session,
    claimed_automation,
    recovery_dates,
):
    cutoff, now = recovery_dates

    event = claimed_automation
    event.locked_at = cutoff

    model = configure_automation_update(session, event)

    session.scalars.return_value = scalar_result(rows=[model])

    old_token = event.lock_token

    repository.recover_stale_automations(
        event.restaurant_id,
        locked_before=cutoff,
        now=now,
    )

    result = repository.claim_automation_events(
        event.restaurant_id,
        worker_id="worker-002",
        now=now,
    )

    assert len(result) == 1
    assert result[0].lock_token != old_token
    assert result[0].locked_by == "worker-002"
    assert result[0].attempts == 2

    session.scalars.return_value = scalar_result(one=model)
    session.flush.reset_mock()

    finish_automation(event)

    assert (
        repository.update_automation(
            event,
            expected_lock_token=old_token,
        )
        is False
    )

    session.flush.assert_not_called()


@pytest.mark.parametrize("confirmed", [False, True])
def test_recover_stale_notification(
    repository,
    session,
    claimed_notification,
    recovery_dates,
    confirmed,
):
    from app.domain.enums.notification_status import NotificationStatus

    cutoff, now = recovery_dates

    event = claimed_notification
    event.locked_at = cutoff

    if confirmed:
        event.provider_message_id = "wamid.confirmed"
        event.sent_at = cutoff

    model = configure_notification_update(session, event)

    session.scalars.return_value = scalar_result(rows=[model])

    result = repository.recover_stale_notifications(
        event.restaurant_id,
        locked_before=cutoff,
        now=now,
    )

    assert result == 1
    assert model.locked_at is None
    assert model.lock_token is None
    assert model.next_retry_at is None
    assert model.attempts == event.attempts

    if confirmed:
        assert model.status == NotificationStatus.SENT
        assert model.provider_message_id == "wamid.confirmed"
        assert model.sent_at == cutoff
        assert model.last_error is None
    else:
        assert model.status == NotificationStatus.DEAD_LETTER
        assert model.last_error == "NOTIFICATION_DELIVERY_UNCERTAIN"

    assert "FOR UPDATE SKIP LOCKED" in sql(session)
    assert "locked_at <=" in sql(session)

    params = compiled(session).params.values()

    assert event.restaurant_id in params
    assert cutoff in params
    assert 100 in params

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_recovered_notification_rejects_old_worker(
    repository,
    session,
    claimed_notification,
    recovery_dates,
):
    cutoff, now = recovery_dates

    event = claimed_notification
    event.locked_at = cutoff

    model = configure_notification_update(session, event)

    session.scalars.return_value = scalar_result(rows=[model])

    old_token = event.lock_token

    repository.recover_stale_notifications(
        event.restaurant_id,
        locked_before=cutoff,
        now=now,
    )

    session.scalars.return_value = scalar_result(one=model)
    session.flush.reset_mock()

    finish_notification(event)

    assert (
        repository.update_notification(
            event,
            expected_lock_token=old_token,
        )
        is False
    )

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "method",
    [
        "recover_stale_automations",
        "recover_stale_notifications",
    ],
)
def test_recovery_empty(
    repository,
    session,
    restaurant_id,
    recovery_dates,
    method,
):
    cutoff, now = recovery_dates

    session.scalars.return_value = scalar_result()

    assert (
        getattr(repository, method)(
            restaurant_id,
            locked_before=cutoff,
            now=now,
        )
        == 0
    )

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "method",
    [
        "recover_stale_automations",
        "recover_stale_notifications",
    ],
)
@pytest.mark.parametrize(
    "limit",
    [0, -1, 501, True, 1.5, None],
)
def test_recovery_invalid_limit(
    repository,
    session,
    restaurant_id,
    recovery_dates,
    method,
    limit,
):
    cutoff, now = recovery_dates

    with pytest.raises(ValidationError):
        getattr(repository, method)(
            restaurant_id,
            locked_before=cutoff,
            now=now,
            limit=limit,
        )

    session.scalars.assert_not_called()


@pytest.mark.parametrize(
    "method",
    [
        "recover_stale_automations",
        "recover_stale_notifications",
    ],
)
@pytest.mark.parametrize("field", ["locked_before", "now"])
@pytest.mark.parametrize(
    "value",
    [None, "invalid", datetime(2026, 1, 1)],
)
def test_recovery_invalid_date(
    repository,
    session,
    restaurant_id,
    recovery_dates,
    method,
    field,
    value,
):
    cutoff, now = recovery_dates

    parameters = {
        "locked_before": cutoff,
        "now": now,
    }

    parameters[field] = value

    with pytest.raises(ValidationError):
        getattr(repository, method)(
            restaurant_id,
            **parameters,
        )

    session.scalars.assert_not_called()


@pytest.mark.parametrize(
    "method",
    [
        "recover_stale_automations",
        "recover_stale_notifications",
    ],
)
@pytest.mark.parametrize("future", [False, True])
def test_recovery_invalid_cutoff(
    repository,
    session,
    restaurant_id,
    recovery_dates,
    method,
    future,
):
    from datetime import timedelta

    _, now = recovery_dates

    cutoff = now

    if future:
        cutoff += timedelta(minutes=1)

    with pytest.raises(ValidationError):
        getattr(repository, method)(
            restaurant_id,
            locked_before=cutoff,
            now=now,
        )

    session.scalars.assert_not_called()
