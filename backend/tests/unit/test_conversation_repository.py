from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.domain.entities.conversation import ConversationSession
from app.domain.enums.conversation_status import ConversationStatus
from app.domain.exceptions import ValidationError
from app.domain.value_objects.phone_number import PhoneNumber
from app.mappers.conversation_mapper import ConversationMapper
from app.repositories.conversation_repository import (
    SQLAlchemyConversationRepository,
)


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def restaurant_id():
    return uuid4()


@pytest.fixture
def conversation(restaurant_id):
    return ConversationSession.create(
        restaurant_id=restaurant_id,
        phone=PhoneNumber("3001234567"),
    )


@pytest.fixture
def model(conversation):
    return ConversationMapper().to_model(conversation)


@pytest.fixture
def repository(session):
    return SQLAlchemyConversationRepository(session)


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


def test_get_by_id(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    result = repository.get_by_id(
        conversation.restaurant_id,
        conversation.id,
    )

    assert result == conversation
    assert "FOR UPDATE" not in sql(session)

    params = compiled(session).params.values()

    assert conversation.restaurant_id in params
    assert conversation.id in params


def test_get_by_id_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_by_id(
            restaurant_id,
            uuid4(),
        )
        is None
    )


def test_get_for_update(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    result = repository.get_for_update(
        conversation.restaurant_id,
        conversation.id,
    )

    assert result == conversation
    assert "FOR UPDATE" in sql(session)


def test_get_for_update_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_for_update(
            restaurant_id,
            uuid4(),
        )
        is None
    )


@pytest.mark.parametrize("for_update", [False, True])
def test_get_open_by_phone(
    repository,
    session,
    conversation,
    model,
    for_update,
):
    session.scalars.return_value = scalar_result(one=model)

    result = repository.get_open_by_phone(
        conversation.restaurant_id,
        conversation.phone,
        for_update=for_update,
    )

    assert result == conversation
    assert ("FOR UPDATE" in sql(session)) == for_update
    assert "conversation_sessions.phone" in sql(session)

    params = compiled(session).params.values()

    assert conversation.restaurant_id in params
    assert conversation.phone.value in params

    statuses = next(value for value in params if isinstance(value, list))

    assert set(statuses) == {
        ConversationStatus.ACTIVE,
        ConversationStatus.HUMAN_HANDOFF,
    }


def test_get_open_by_phone_not_found(
    repository,
    session,
    conversation,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_open_by_phone(
            conversation.restaurant_id,
            conversation.phone,
        )
        is None
    )


def test_get_open_by_phone_invalid(
    repository,
    session,
    restaurant_id,
):
    with pytest.raises(ValidationError):
        repository.get_open_by_phone(
            restaurant_id,
            "invalid",
        )

    session.scalars.assert_not_called()


def test_get_open_by_phone_human_handoff(
    repository,
    session,
    conversation,
):
    conversation.request_human_support()

    model = ConversationMapper().to_model(conversation)

    session.scalars.return_value = scalar_result(one=model)

    result = repository.get_open_by_phone(
        conversation.restaurant_id,
        conversation.phone,
    )

    assert result.requires_human


def test_list_by_restaurant(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(rows=[model])

    result = repository.list_by_restaurant(
        conversation.restaurant_id,
        limit=20,
        offset=5,
    )

    assert result == [conversation]

    statement = sql(session)

    assert "ORDER BY" in statement
    assert "NULLS LAST" in statement
    assert "LIMIT" in statement
    assert "OFFSET" in statement

    params = compiled(session).params.values()

    assert conversation.restaurant_id in params
    assert 20 in params
    assert 5 in params


@pytest.mark.parametrize("status", list(ConversationStatus))
def test_list_by_restaurant_status(
    repository,
    session,
    restaurant_id,
    status,
):
    session.scalars.return_value = scalar_result()

    result = repository.list_by_restaurant(
        restaurant_id,
        status=status,
    )

    assert result == []
    assert status in compiled(session).params.values()


def test_list_by_restaurant_invalid_status(
    repository,
    session,
    restaurant_id,
):
    with pytest.raises(ValidationError):
        repository.list_by_restaurant(
            restaurant_id,
            status="invalid",
        )

    session.scalars.assert_not_called()


@pytest.mark.parametrize(
    "limit",
    [0, -1, 501, True, 1.5, "10", None],
)
def test_invalid_limit(
    repository,
    session,
    restaurant_id,
    limit,
):
    with pytest.raises(ValidationError):
        repository.list_by_restaurant(
            restaurant_id,
            limit=limit,
        )

    session.scalars.assert_not_called()


@pytest.mark.parametrize(
    "offset",
    [-1, True, 1.5, "10", None],
)
def test_invalid_offset(
    repository,
    session,
    restaurant_id,
    offset,
):
    with pytest.raises(ValidationError):
        repository.list_by_restaurant(
            restaurant_id,
            offset=offset,
        )

    session.scalars.assert_not_called()


def test_list_expired(
    repository,
    session,
    restaurant_id,
):
    before = datetime.now(UTC)

    session.scalars.return_value = scalar_result()

    assert (
        repository.list_expired(
            restaurant_id,
            before=before,
            limit=30,
        )
        == []
    )

    statement = sql(session)

    assert "expires_at IS NOT NULL" in statement
    assert "expires_at <=" in statement
    assert "expires_at ASC" in statement

    params = compiled(session).params.values()

    assert restaurant_id in params
    assert ConversationStatus.ACTIVE in params
    assert before in params
    assert 30 in params


@pytest.mark.parametrize(
    "before",
    [datetime(2026, 1, 1), "invalid", None],
)
def test_list_expired_invalid_date(
    repository,
    session,
    restaurant_id,
    before,
):
    with pytest.raises(ValidationError):
        repository.list_expired(
            restaurant_id,
            before=before,
        )

    session.scalars.assert_not_called()


def test_list_by_assigned_user(
    repository,
    session,
    conversation,
):
    user_id = uuid4()

    conversation.request_human_support()
    conversation.assign_staff(user_id)

    model = ConversationMapper().to_model(conversation)

    session.scalars.return_value = scalar_result(rows=[model])

    result = repository.list_by_assigned_user(
        conversation.restaurant_id,
        user_id,
        limit=10,
        offset=2,
    )

    assert result == [conversation]
    assert "assigned_user_id" in sql(session)

    params = compiled(session).params.values()

    assert conversation.restaurant_id in params
    assert user_id in params
    assert ConversationStatus.HUMAN_HANDOFF in params
    assert 10 in params
    assert 2 in params


def test_queries_do_not_manage_transactions(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    repository.get_by_id(restaurant_id, uuid4())
    repository.get_for_update(restaurant_id, uuid4())
    repository.list_by_restaurant(restaurant_id)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.flush.assert_not_called()


def test_injected_mapper(session, model, conversation):
    mapper = MagicMock(spec=ConversationMapper)
    mapper.to_domain.return_value = conversation

    session.scalars.return_value = scalar_result(one=model)

    repository = SQLAlchemyConversationRepository(
        session,
        mapper=mapper,
    )

    assert (
        repository.get_by_id(
            conversation.restaurant_id,
            conversation.id,
        )
        == conversation
    )

    mapper.to_domain.assert_called_once_with(model)


def test_add_conversation(
    repository,
    session,
    conversation,
):
    repository.add(conversation)

    model = session.add.call_args.args[0]

    assert ConversationMapper().to_domain(model) == conversation

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


@pytest.mark.parametrize(
    "status",
    [
        ConversationStatus.CLOSED,
        ConversationStatus.EXPIRED,
        ConversationStatus.HUMAN_HANDOFF,
    ],
)
def test_add_rejects_non_active_conversation(
    repository,
    session,
    conversation,
    status,
):
    conversation.status = status

    with pytest.raises(ValidationError):
        repository.add(conversation)

    session.add.assert_not_called()
    session.flush.assert_not_called()


@pytest.mark.parametrize("version", [0, 2, 5])
def test_add_rejects_invalid_initial_version(
    repository,
    session,
    conversation,
    version,
):
    conversation.version = version

    with pytest.raises(ValidationError):
        repository.add(conversation)

    session.add.assert_not_called()
    session.flush.assert_not_called()


def test_add_rejects_invalid_context(
    repository,
    session,
    conversation,
):
    conversation.update_context(invalid=object())

    with pytest.raises(ValidationError):
        repository.add(conversation)

    session.add.assert_not_called()
    session.flush.assert_not_called()


def test_add_duplicate_open_conversation(
    repository,
    session,
    conversation,
):
    from types import SimpleNamespace

    from sqlalchemy.exc import IntegrityError

    from app.domain.exceptions import ConflictError

    original = Exception("Duplicate conversation")

    original.diag = SimpleNamespace(
        constraint_name="uq_open_conversation_per_phone",
    )

    session.flush.side_effect = IntegrityError(
        "INSERT",
        {},
        original,
    )

    with pytest.raises(ConflictError) as error:
        repository.add(conversation)

    assert error.value.code == "OPEN_CONVERSATION_CONFLICT"

    session.rollback.assert_not_called()
    session.commit.assert_not_called()


def test_add_preserves_unknown_integrity_error(
    repository,
    session,
    conversation,
):
    from sqlalchemy.exc import IntegrityError

    original = IntegrityError(
        "INSERT",
        {},
        Exception("Integrity error"),
    )

    session.flush.side_effect = original

    with pytest.raises(IntegrityError) as error:
        repository.add(conversation)

    assert error.value is original


def test_update_conversation_context(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    conversation.update_context(
        selected_product="Hamburguesa",
        quantity=2,
    )

    repository.update(conversation)

    assert model.context == conversation.context
    assert "FOR UPDATE" in sql(session)

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_conversation_state(
    repository,
    session,
    conversation,
    model,
):
    from app.domain.enums.conversation_state import ConversationState

    session.scalars.return_value = scalar_result(one=model)

    conversation.change_state(
        ConversationState.SELECT_CATEGORY,
    )

    repository.update(conversation)

    assert model.state == ConversationState.SELECT_CATEGORY


def test_update_human_handoff(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    conversation.request_human_support()

    user_id = uuid4()

    conversation.assign_staff(user_id)

    repository.update(conversation)

    assert model.status == ConversationStatus.HUMAN_HANDOFF
    assert model.assigned_user_id == user_id
    assert model.expires_at is None


def test_update_closes_conversation(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    conversation.close()

    repository.update(conversation)

    assert model.status == ConversationStatus.CLOSED
    assert model.closed_at is not None
    assert model.context == {}


def test_update_expires_conversation(
    repository,
    session,
    conversation,
    model,
):
    from datetime import timedelta

    conversation.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    model.expires_at = conversation.expires_at

    session.scalars.return_value = scalar_result(one=model)

    conversation.expire()

    repository.update(conversation)

    assert model.status == ConversationStatus.EXPIRED
    assert model.closed_at is not None


def test_update_conversation_not_found(
    repository,
    session,
    conversation,
):
    from app.domain.exceptions import NotFoundError

    session.scalars.return_value = scalar_result()

    with pytest.raises(NotFoundError):
        repository.update(conversation)

    session.flush.assert_not_called()


def test_update_synchronizes_version(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    conversation.update_context(quantity=3)

    def simulate_flush():
        model.version = 2

    session.flush.side_effect = simulate_flush

    repository.update(conversation)

    assert conversation.version == 2
    assert model.version == 2


def test_update_flush_failure(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    session.flush.side_effect = RuntimeError(
        "Database unavailable",
    )

    conversation.update_context(quantity=2)

    with pytest.raises(RuntimeError):
        repository.update(conversation)

    assert conversation.version == 1

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_rejects_stale_version(
    repository,
    session,
    conversation,
    model,
):
    from app.domain.exceptions import ConflictError

    model.version = 2

    session.scalars.return_value = scalar_result(one=model)

    conversation.update_context(quantity=5)

    with pytest.raises(ConflictError) as error:
        repository.update(conversation)

    assert error.value.code == "CONVERSATION_VERSION_CONFLICT"
    assert conversation.version == 1
    assert model.version == 2
    assert model.context == {}

    session.flush.assert_not_called()


def test_update_translates_stale_data_error(
    repository,
    session,
    conversation,
    model,
):
    from sqlalchemy.orm.exc import StaleDataError

    from app.domain.exceptions import ConflictError

    session.scalars.return_value = scalar_result(one=model)

    session.flush.side_effect = StaleDataError(
        "Concurrent update detected",
    )

    conversation.update_context(quantity=2)

    with pytest.raises(ConflictError) as error:
        repository.update(conversation)

    assert error.value.code == "CONVERSATION_VERSION_CONFLICT"
    assert isinstance(error.value.__cause__, StaleDataError)
    assert conversation.version == 1

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_rejects_closed_conversation_reopening(
    repository,
    session,
    conversation,
):
    from copy import deepcopy

    from app.domain.exceptions import ConflictError

    stale = deepcopy(conversation)

    conversation.close()

    model = ConversationMapper().to_model(conversation)

    session.scalars.return_value = scalar_result(one=model)

    with pytest.raises(ConflictError) as error:
        repository.update(stale)

    assert error.value.code == "CONVERSATION_CLOSED"
    assert model.status == ConversationStatus.CLOSED

    session.flush.assert_not_called()


def test_update_rejects_expired_conversation_reopening(
    repository,
    session,
    conversation,
):
    from copy import deepcopy
    from datetime import timedelta

    from app.domain.exceptions import ConflictError

    stale = deepcopy(conversation)

    conversation.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    conversation.expire()

    model = ConversationMapper().to_model(conversation)

    session.scalars.return_value = scalar_result(one=model)

    with pytest.raises(ConflictError) as error:
        repository.update(stale)

    assert error.value.code == "CONVERSATION_CLOSED"
    assert model.status == ConversationStatus.EXPIRED

    session.flush.assert_not_called()


def test_update_rejects_phone_change(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    original_phone = model.phone

    conversation.phone = PhoneNumber("3101234567")

    with pytest.raises(ValidationError):
        repository.update(conversation)

    assert model.phone == original_phone

    session.flush.assert_not_called()


@pytest.mark.parametrize("remove_customer", [False, True])
def test_update_rejects_customer_replacement(
    repository,
    session,
    conversation,
    model,
    remove_customer,
):
    original_customer_id = uuid4()

    model.customer_id = original_customer_id

    conversation.customer_id = None if remove_customer else uuid4()

    session.scalars.return_value = scalar_result(one=model)

    with pytest.raises(ValidationError):
        repository.update(conversation)

    assert model.customer_id == original_customer_id

    session.flush.assert_not_called()


def test_update_rejects_invalid_context(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    conversation.update_context(invalid=object())

    with pytest.raises(ValidationError):
        repository.update(conversation)

    assert model.context == {}

    session.flush.assert_not_called()


def test_update_preserves_version_without_changes(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    repository.update(conversation)

    assert conversation.version == 1
    assert model.version == 1

    session.flush.assert_called_once()


def test_update_uses_latest_version(
    repository,
    session,
    conversation,
    model,
):
    session.scalars.return_value = scalar_result(one=model)

    def simulate_flush():
        model.version += 1

    session.flush.side_effect = simulate_flush

    conversation.update_context(quantity=2)

    repository.update(conversation)

    assert conversation.version == 2

    conversation.update_context(quantity=3)

    repository.update(conversation)

    assert conversation.version == 3
    assert model.context == {"quantity": 3}
    assert session.flush.call_count == 2

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
