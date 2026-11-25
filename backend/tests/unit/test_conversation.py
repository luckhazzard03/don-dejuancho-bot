from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.domain.entities import (
    Cart,
    ConversationSession,
    Customer,
)
from app.domain.enums.conversation_state import ConversationState
from app.domain.enums.conversation_status import ConversationStatus
from app.domain.exceptions import ConflictError, ValidationError
from app.domain.value_objects import PhoneNumber


@pytest.fixture
def conversation():
    return ConversationSession.create(
        restaurant_id=uuid4(),
        phone=PhoneNumber("3001234567"),
    )


@pytest.fixture
def customer(conversation):
    return Customer(
        id=uuid4(),
        restaurant_id=conversation.restaurant_id,
        phone=conversation.phone,
        full_name="Cliente Prueba",
    )


@pytest.fixture
def cart(conversation, customer):
    return Cart(
        id=uuid4(),
        restaurant_id=conversation.restaurant_id,
        customer_id=customer.id,
    )


def test_conversation_creation(conversation):
    assert conversation.is_active
    assert conversation.can_automate
    assert conversation.state == ConversationState.MAIN_MENU
    assert conversation.version == 1


def test_conversation_initial_context(conversation):
    assert conversation.context == {}


def test_conversation_invalid_timeout():
    with pytest.raises(ValidationError):
        ConversationSession.create(
            uuid4(),
            PhoneNumber("3001234567"),
            timeout_minutes=0,
        )


def test_conversation_change_state(conversation):
    conversation.change_state(ConversationState.SELECT_CATEGORY)

    assert conversation.state == ConversationState.SELECT_CATEGORY


def test_conversation_invalid_state(conversation):
    with pytest.raises(ValidationError):
        conversation.change_state("invalid")


def test_conversation_update_context(conversation):
    conversation.update_context(
        selected_quantity=2,
        product_name="Hamburguesa",
    )

    assert conversation.context["selected_quantity"] == 2


def test_conversation_merge_context(conversation):
    conversation.update_context(quantity=2)
    conversation.update_context(product="Hamburguesa")

    assert conversation.context == {
        "quantity": 2,
        "product": "Hamburguesa",
    }


def test_conversation_context_isolation(conversation):
    conversation.update_context(items=["hamburguesa"])

    context = conversation.context
    context["items"].append("perro")

    assert conversation.context["items"] == ["hamburguesa"]


def test_conversation_input_context_isolation(conversation):
    items = ["hamburguesa"]

    conversation.update_context(items=items)
    items.append("perro")

    assert conversation.context["items"] == ["hamburguesa"]


def test_conversation_get_context_value(conversation):
    conversation.update_context(quantity=2)

    assert conversation.get_context_value("quantity") == 2


def test_conversation_default_context_value(conversation):
    assert conversation.get_context_value("quantity", 1) == 1


def test_conversation_remove_context_value(conversation):
    conversation.update_context(quantity=2)
    conversation.remove_context_value("quantity")

    assert conversation.context == {}


def test_conversation_clear_context(conversation):
    conversation.update_context(quantity=2)
    conversation.clear_context()

    assert conversation.context == {}


def test_conversation_attach_customer(conversation, customer):
    conversation.attach_customer(customer)

    assert conversation.customer_id == customer.id


def test_conversation_wrong_customer_phone(
    conversation,
    customer,
):
    customer.phone = PhoneNumber("3011234567")

    with pytest.raises(ConflictError):
        conversation.attach_customer(customer)


def test_conversation_foreign_customer(conversation, customer):
    customer.restaurant_id = uuid4()

    with pytest.raises(ConflictError):
        conversation.attach_customer(customer)


def test_conversation_attach_cart(conversation, customer, cart):
    conversation.attach_customer(customer)
    conversation.attach_cart(cart)

    assert conversation.cart_id == cart.id


def test_conversation_cart_without_customer(conversation, cart):
    with pytest.raises(ConflictError):
        conversation.attach_cart(cart)


def test_conversation_wrong_cart_owner(
    conversation,
    customer,
    cart,
):
    conversation.attach_customer(customer)
    cart.customer_id = uuid4()

    with pytest.raises(ConflictError):
        conversation.attach_cart(cart)


def test_conversation_detach_cart(conversation, customer, cart):
    conversation.attach_customer(customer)
    conversation.attach_cart(cart)
    conversation.detach_cart()

    assert conversation.cart_id is None


def test_conversation_register_customer_message(conversation):
    conversation.register_customer_message()

    assert conversation.last_customer_message_at is not None
    assert conversation.last_message_at is not None


def test_conversation_refresh_expiration(conversation):
    previous_expiration = conversation.expires_at

    conversation.register_customer_message(timeout_minutes=120)

    assert conversation.expires_at > previous_expiration


def test_conversation_outgoing_message(conversation):
    conversation.register_outgoing_message()

    assert conversation.last_message_at is not None
    assert conversation.last_customer_message_at is None


def test_conversation_reset(conversation):
    conversation.change_state(ConversationState.SELECT_PRODUCT)
    conversation.update_context(quantity=2)
    conversation.reset()

    assert conversation.state == ConversationState.MAIN_MENU
    assert conversation.context == {}


def test_conversation_human_support(conversation):
    conversation.request_human_support()

    assert conversation.requires_human
    assert not conversation.can_automate
    assert conversation.state == ConversationState.HUMAN_SUPPORT


def test_conversation_handoff_blocks_automation(conversation):
    conversation.request_human_support()

    with pytest.raises(ConflictError):
        conversation.change_state(ConversationState.SELECT_PRODUCT)


def test_conversation_direct_handoff_blocked(conversation):
    with pytest.raises(ConflictError):
        conversation.change_state(ConversationState.HUMAN_SUPPORT)


def test_conversation_assign_staff(conversation):
    conversation.request_human_support()
    user_id = uuid4()

    conversation.assign_staff(user_id)

    assert conversation.assigned_user_id == user_id


def test_conversation_assign_staff_without_handoff(conversation):
    with pytest.raises(ConflictError):
        conversation.assign_staff(uuid4())


def test_conversation_resume_automation(conversation):
    conversation.request_human_support()
    conversation.assign_staff(uuid4())
    conversation.resume_automation()

    assert conversation.is_active
    assert conversation.assigned_user_id is None
    assert conversation.state == ConversationState.MAIN_MENU


def test_conversation_handoff_customer_message(conversation):
    conversation.request_human_support()
    conversation.register_customer_message()

    assert conversation.last_customer_message_at is not None
    assert conversation.requires_human
    assert conversation.expires_at is None


def test_conversation_close(conversation):
    conversation.close()

    assert conversation.status == ConversationStatus.CLOSED
    assert conversation.is_terminal
    assert conversation.closed_at is not None


def test_conversation_closed_cannot_modify(conversation):
    conversation.close()

    with pytest.raises(ConflictError):
        conversation.update_context(quantity=2)


def test_conversation_expiration(conversation):
    conversation.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    assert conversation.is_expired
    assert not conversation.can_automate

    conversation.expire()

    assert conversation.status == ConversationStatus.EXPIRED
    assert conversation.closed_at is not None


def test_conversation_cannot_expire_early(conversation):
    with pytest.raises(ConflictError):
        conversation.expire()


def test_conversation_expired_cannot_modify(conversation):
    conversation.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    with pytest.raises(ConflictError):
        conversation.change_state(ConversationState.SELECT_PRODUCT)


def test_conversation_reset_preserves_cart(
    conversation,
    customer,
    cart,
):
    conversation.attach_customer(customer)
    conversation.attach_cart(cart)
    conversation.reset()

    assert conversation.customer_id == customer.id
    assert conversation.cart_id == cart.id
