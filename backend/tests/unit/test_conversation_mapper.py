from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.domain.entities.conversation import ConversationSession
from app.domain.enums.conversation_state import ConversationState
from app.domain.enums.conversation_status import ConversationStatus
from app.domain.exceptions import ConflictError, ValidationError
from app.domain.value_objects import PhoneNumber
from app.mappers import ConversationMapper


@pytest.fixture
def mapper():
    return ConversationMapper()


@pytest.fixture
def conversation():
    return ConversationSession.create(
        restaurant_id=uuid4(),
        phone=PhoneNumber("+573001234567"),
    )


def test_round_trip(mapper, conversation):
    restored = mapper.to_domain(mapper.to_model(conversation))

    assert restored == conversation
    assert restored is not conversation


def test_identity(mapper, conversation):
    model = mapper.to_model(conversation)

    assert model.id == conversation.id
    assert model.restaurant_id == conversation.restaurant_id


def test_phone(mapper, conversation):
    model = mapper.to_model(conversation)

    assert model.phone == "+573001234567"


def test_initial_state(mapper, conversation):
    model = mapper.to_model(conversation)

    assert model.state == ConversationState.MAIN_MENU
    assert model.status == ConversationStatus.ACTIVE


def test_initial_version(mapper, conversation):
    assert mapper.to_model(conversation).version == 1


def test_version_round_trip(mapper, conversation):
    conversation.version = 8

    restored = mapper.to_domain(mapper.to_model(conversation))

    assert restored.version == 8


def test_context_round_trip(mapper, conversation):
    conversation.update_context(product={"name": "Hamburguesa", "quantity": 2})

    restored = mapper.to_domain(mapper.to_model(conversation))

    assert restored.context == conversation.context


def test_model_context_isolation(mapper, conversation):
    conversation.update_context(product={"quantity": 2})

    model = mapper.to_model(conversation)
    model.context["product"]["quantity"] = 5

    assert conversation.context["product"]["quantity"] == 2


def test_domain_context_isolation(mapper, conversation):
    conversation.update_context(product={"quantity": 2})

    model = mapper.to_model(conversation)
    restored = mapper.to_domain(model)

    restored.update_context(product={"quantity": 10})

    assert model.context["product"]["quantity"] == 2


def test_context_update(mapper, conversation):
    model = mapper.to_model(conversation)

    conversation.update_context(quantity=3)
    mapper.update_model(conversation, model)

    assert model.context["quantity"] == 3


def test_context_clear(mapper, conversation):
    conversation.update_context(quantity=3)
    model = mapper.to_model(conversation)

    conversation.clear_context()
    mapper.update_model(conversation, model)

    assert model.context == {}


@pytest.mark.parametrize(
    "value",
    [object(), float("nan"), float("inf")],
)
def test_invalid_json_context(mapper, conversation, value):
    conversation.update_context(invalid=value)

    with pytest.raises(ValidationError):
        mapper.to_model(conversation)


def test_invalid_model_context(mapper, conversation):
    model = mapper.to_model(conversation)
    model.context["invalid"] = object()

    with pytest.raises(ValidationError):
        mapper.to_domain(model)


def test_state_update(mapper, conversation):
    model = mapper.to_model(conversation)

    conversation.change_state(ConversationState.SELECT_CATEGORY)
    mapper.update_model(conversation, model)

    assert model.state == ConversationState.SELECT_CATEGORY


def test_customer_assignment(mapper, conversation):
    model = mapper.to_model(conversation)

    conversation.customer_id = uuid4()
    mapper.update_model(conversation, model)

    assert model.customer_id == conversation.customer_id


def test_customer_protection(mapper, conversation):
    conversation.customer_id = uuid4()
    model = mapper.to_model(conversation)

    conversation.customer_id = uuid4()

    with pytest.raises(ValidationError):
        mapper.update_model(conversation, model)


def test_customer_removal_protection(mapper, conversation):
    conversation.customer_id = uuid4()
    model = mapper.to_model(conversation)

    conversation.customer_id = None

    with pytest.raises(ValidationError):
        mapper.update_model(conversation, model)


def test_cart_assignment(mapper, conversation):
    model = mapper.to_model(conversation)

    conversation.customer_id = uuid4()
    conversation.cart_id = uuid4()

    mapper.update_model(conversation, model)

    assert model.cart_id == conversation.cart_id


def test_cart_detachment(mapper, conversation):
    conversation.customer_id = uuid4()
    conversation.cart_id = uuid4()
    model = mapper.to_model(conversation)

    conversation.detach_cart()
    mapper.update_model(conversation, model)

    assert model.cart_id is None


def test_human_handoff(mapper, conversation):
    model = mapper.to_model(conversation)

    conversation.request_human_support()
    mapper.update_model(conversation, model)

    assert model.status == ConversationStatus.HUMAN_HANDOFF
    assert model.state == ConversationState.HUMAN_SUPPORT
    assert model.expires_at is None


def test_staff_assignment(mapper, conversation):
    conversation.request_human_support()
    model = mapper.to_model(conversation)

    user_id = uuid4()
    conversation.assign_staff(user_id)

    mapper.update_model(conversation, model)

    assert model.assigned_user_id == user_id


def test_resume_automation(mapper, conversation):
    conversation.request_human_support()
    conversation.assign_staff(uuid4())

    model = mapper.to_model(conversation)

    conversation.resume_automation()
    mapper.update_model(conversation, model)

    assert model.status == ConversationStatus.ACTIVE
    assert model.state == ConversationState.MAIN_MENU
    assert model.assigned_user_id is None


def test_customer_message_timestamp(mapper, conversation):
    model = mapper.to_model(conversation)

    conversation.register_customer_message()
    mapper.update_model(conversation, model)

    assert model.last_customer_message_at is not None
    assert model.last_message_at == conversation.last_message_at


def test_outgoing_message_timestamp(mapper, conversation):
    model = mapper.to_model(conversation)

    conversation.register_outgoing_message()
    mapper.update_model(conversation, model)

    assert model.last_message_at is not None


def test_expiration_round_trip(mapper, conversation):
    restored = mapper.to_domain(mapper.to_model(conversation))

    assert restored.expires_at == conversation.expires_at


def test_close_conversation(mapper, conversation):
    model = mapper.to_model(conversation)

    conversation.close()
    mapper.update_model(conversation, model)

    assert model.status == ConversationStatus.CLOSED
    assert model.closed_at is not None


def test_expire_conversation(mapper, conversation):
    conversation.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    model = mapper.to_model(conversation)

    conversation.expire()
    mapper.update_model(conversation, model)

    assert model.status == ConversationStatus.EXPIRED
    assert model.closed_at is not None


def test_closed_conversation_protection(mapper, conversation):
    conversation.close()
    model = mapper.to_model(conversation)

    conversation.status = ConversationStatus.ACTIVE
    conversation.closed_at = None

    with pytest.raises(ConflictError):
        mapper.update_model(conversation, model)


def test_closed_conversation_round_trip(mapper, conversation):
    conversation.close()

    restored = mapper.to_domain(mapper.to_model(conversation))

    assert restored.is_terminal


@pytest.mark.parametrize("field", ["id", "restaurant_id"])
def test_identity_protection(mapper, conversation, field):
    model = mapper.to_model(conversation)

    changed = replace(conversation, **{field: uuid4()})

    with pytest.raises(ValidationError):
        mapper.update_model(changed, model)


def test_phone_protection(mapper, conversation):
    model = mapper.to_model(conversation)

    changed = replace(
        conversation,
        phone=PhoneNumber("+573109876543"),
    )

    with pytest.raises(ValidationError):
        mapper.update_model(changed, model)


def test_stale_version(mapper, conversation):
    model = mapper.to_model(conversation)
    model.version = 2

    with pytest.raises(ConflictError):
        mapper.update_model(conversation, model)


def test_future_version(mapper, conversation):
    model = mapper.to_model(conversation)
    conversation.version = 10

    with pytest.raises(ConflictError):
        mapper.update_model(conversation, model)


def test_version_not_incremented_by_mapper(mapper, conversation):
    model = mapper.to_model(conversation)

    conversation.update_context(quantity=2)
    mapper.update_model(conversation, model)

    assert model.version == 1


@pytest.mark.parametrize("version", [0, -1, True])
def test_invalid_version(mapper, conversation, version):
    model = mapper.to_model(conversation)
    model.version = version

    with pytest.raises(ValidationError):
        mapper.to_domain(model)


def test_invalid_state(mapper, conversation):
    model = mapper.to_model(conversation)
    model.state = "invalid"

    with pytest.raises(ValidationError):
        mapper.to_domain(model)


def test_invalid_status(mapper, conversation):
    model = mapper.to_model(conversation)
    model.status = "invalid"

    with pytest.raises(ValidationError):
        mapper.to_domain(model)


def test_naive_timestamp(mapper, conversation):
    model = mapper.to_model(conversation)
    model.last_message_at = datetime(2026, 11, 24)

    with pytest.raises(ValidationError):
        mapper.to_domain(model)


def test_inconsistent_handoff(mapper, conversation):
    model = mapper.to_model(conversation)
    model.status = ConversationStatus.HUMAN_HANDOFF

    with pytest.raises(ValidationError):
        mapper.to_domain(model)


def test_missing_closed_timestamp(mapper, conversation):
    model = mapper.to_model(conversation)
    model.status = ConversationStatus.CLOSED
    model.closed_at = None

    with pytest.raises(ValidationError):
        mapper.to_domain(model)


@pytest.mark.parametrize("context", [None, [], "invalid", 123])
def test_mapper_rejects_non_dictionary_context(context):
    from app.mappers import ConversationMapper

    with pytest.raises(
        ValidationError,
        match="El contexto debe ser un diccionario",
    ):
        ConversationMapper._validate_context(context)
