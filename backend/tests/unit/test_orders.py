from dataclasses import FrozenInstanceError
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities import (
    Cart,
    Customer,
    Modifier,
    Order,
    Product,
)
from app.domain.enums.cart_status import CartStatus
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.enums.order_status import OrderStatus
from app.domain.exceptions import (
    ConflictError,
    InvalidStateTransitionError,
    ValidationError,
)
from app.domain.value_objects import Address, Money, PhoneNumber


@pytest.fixture
def customer():
    return Customer(
        id=uuid4(),
        restaurant_id=uuid4(),
        phone=PhoneNumber("3001234567"),
        full_name="Cliente Prueba",
    )


@pytest.fixture
def cart(customer):
    cart = Cart(
        id=uuid4(),
        restaurant_id=customer.restaurant_id,
        customer_id=customer.id,
    )

    product = Product(
        id=uuid4(),
        restaurant_id=customer.restaurant_id,
        category_id=uuid4(),
        name="Hamburguesa especial",
        price=Money(Decimal(22000)),
        price_verified=True,
    )

    modifier = Modifier(
        id=uuid4(),
        restaurant_id=customer.restaurant_id,
        group_id=uuid4(),
        name="Tocineta",
        extra_price=Money(Decimal(4000)),
    )

    cart.add_product(
        product,
        quantity=2,
        modifiers=((modifier, 1),),
    )

    return cart


@pytest.fixture
def address():
    return Address(
        address="Calle 10 # 20-30",
        neighborhood="Barrio de prueba",
    )


@pytest.fixture
def order(cart, customer):
    return Order.from_cart(
        cart=cart,
        customer=customer,
        order_number="DJ-000001",
        fulfillment_type=FulfillmentType.PICKUP,
    )


@pytest.fixture
def delivery_order(cart, customer, address):
    return Order.from_cart(
        cart=cart,
        customer=customer,
        order_number="DJ-000002",
        fulfillment_type=FulfillmentType.DELIVERY,
        delivery_address=address,
        delivery_fee=Money(Decimal(5000)),
    )


def staff_transition(order, target, reason=None):
    return order.transition_to(
        target,
        actor_type="staff",
        source="whatsapp",
        changed_by_user_id=uuid4(),
        reason=reason,
    )


def test_order_creation(order):
    assert order.status == OrderStatus.PENDING
    assert order.total_quantity == 2
    assert len(order.items) == 1


def test_order_subtotal(order):
    assert order.subtotal.amount == Decimal("52000.00")


def test_order_modifier_total(order):
    assert order.items[0].modifiers_total.amount == Decimal("4000.00")


def test_order_delivery_total(delivery_order):
    assert delivery_order.total.amount == Decimal("57000.00")


def test_order_pickup_total(order):
    assert order.total.amount == Decimal("52000.00")
    assert not order.requires_delivery


def test_order_delivery_address(delivery_order, address):
    assert delivery_order.delivery_address == address


def test_order_delivery_without_address(cart, customer):
    with pytest.raises(ValidationError):
        Order.from_cart(
            cart,
            customer,
            "DJ-000003",
            FulfillmentType.DELIVERY,
        )


def test_order_pickup_with_delivery_fee(cart, customer):
    with pytest.raises(ValidationError):
        Order.from_cart(
            cart,
            customer,
            "DJ-000003",
            FulfillmentType.PICKUP,
            delivery_fee=Money(Decimal(5000)),
        )


def test_order_discount(cart, customer):
    order = Order.from_cart(
        cart,
        customer,
        "DJ-000003",
        FulfillmentType.PICKUP,
        discount=Money(Decimal(2000)),
    )

    assert order.total.amount == Decimal("50000.00")


def test_order_invalid_discount(cart, customer):
    with pytest.raises(ValidationError):
        Order.from_cart(
            cart,
            customer,
            "DJ-000003",
            FulfillmentType.PICKUP,
            discount=Money(Decimal(60000)),
        )


def test_order_empty_cart(cart, customer):
    cart.clear()

    with pytest.raises(ConflictError):
        Order.from_cart(
            cart,
            customer,
            "DJ-000003",
            FulfillmentType.PICKUP,
        )


def test_order_inactive_customer(cart, customer):
    customer.deactivate()

    with pytest.raises(ConflictError):
        Order.from_cart(
            cart,
            customer,
            "DJ-000003",
            FulfillmentType.PICKUP,
        )


def test_order_customer_without_name(cart, customer):
    customer.full_name = None

    with pytest.raises(ValidationError):
        Order.from_cart(
            cart,
            customer,
            "DJ-000003",
            FulfillmentType.PICKUP,
        )


def test_order_cart_ownership(cart, customer):
    cart.customer_id = uuid4()

    with pytest.raises(ConflictError):
        Order.from_cart(
            cart,
            customer,
            "DJ-000003",
            FulfillmentType.PICKUP,
        )


def test_order_does_not_convert_cart(order, cart):
    assert cart.status == CartStatus.ACTIVE
    assert order.cart_id == cart.id


def test_order_snapshot(order, cart):
    cart.change_quantity(cart.items[0].id, 5)

    assert order.total_quantity == 2
    assert order.total.amount == Decimal("52000.00")


def test_order_item_immutable(order):
    with pytest.raises(FrozenInstanceError):
        order.items[0].quantity = 10


def test_order_initial_history(order):
    assert len(order.history) == 1
    assert order.history[0].previous_status is None
    assert order.history[0].new_status == OrderStatus.PENDING


def test_order_acceptance(order):
    staff_transition(order, OrderStatus.ACCEPTED)

    assert order.status == OrderStatus.ACCEPTED
    assert order.accepted_at is not None


def test_order_preparing(order):
    staff_transition(order, OrderStatus.ACCEPTED)
    staff_transition(order, OrderStatus.PREPARING)

    assert order.preparing_at is not None


def test_order_invalid_transition(order):
    with pytest.raises(InvalidStateTransitionError):
        staff_transition(order, OrderStatus.DELIVERED)

    assert order.status == OrderStatus.PENDING


def test_order_customer_cancel_pending(order):
    order.cancel_by_customer("Cliente desistio")

    assert order.status == OrderStatus.CANCELLED
    assert order.cancelled_at is not None


def test_order_customer_cancel_accepted(order):
    staff_transition(order, OrderStatus.ACCEPTED)
    order.cancel_by_customer("Cambio de decision")

    assert order.is_terminal


def test_order_customer_cancel_preparing(order):
    staff_transition(order, OrderStatus.ACCEPTED)
    staff_transition(order, OrderStatus.PREPARING)

    with pytest.raises(InvalidStateTransitionError):
        order.cancel_by_customer("Cambio de decision")


def test_order_cancel_requires_reason(order):
    with pytest.raises(ValidationError):
        order.cancel_by_customer("")


def test_order_rejection(order):
    staff_transition(
        order,
        OrderStatus.REJECTED,
        reason="Producto agotado",
    )

    assert order.is_terminal
    assert order.history[-1].reason == "Producto agotado"


def test_order_pickup_flow(order):
    for status in (
        OrderStatus.ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY,
        OrderStatus.DELIVERED,
    ):
        staff_transition(order, status)

    assert order.is_terminal
    assert order.delivered_at is not None
    assert order.dispatched_at is None


def test_order_delivery_flow(delivery_order):
    for status in (
        OrderStatus.ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY,
        OrderStatus.DISPATCHED,
        OrderStatus.DELIVERED,
    ):
        staff_transition(delivery_order, status)

    assert delivery_order.is_terminal
    assert delivery_order.dispatched_at is not None
    assert delivery_order.delivered_at is not None


def test_order_delivery_cannot_skip_dispatch(delivery_order):
    for status in (
        OrderStatus.ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY,
    ):
        staff_transition(delivery_order, status)

    with pytest.raises(InvalidStateTransitionError):
        staff_transition(
            delivery_order,
            OrderStatus.DELIVERED,
        )


def test_order_pickup_cannot_dispatch(order):
    for status in (
        OrderStatus.ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY,
    ):
        staff_transition(order, status)

    with pytest.raises(InvalidStateTransitionError):
        staff_transition(order, OrderStatus.DISPATCHED)


def test_order_terminal_transition(order):
    order.cancel_by_customer("Cliente desistio")

    with pytest.raises(InvalidStateTransitionError):
        staff_transition(order, OrderStatus.ACCEPTED)


def test_order_staff_requires_identity(order):
    with pytest.raises(ValidationError):
        order.transition_to(
            OrderStatus.ACCEPTED,
            actor_type="staff",
            source="whatsapp",
        )

    assert order.status == OrderStatus.PENDING


def test_order_customer_cannot_accept(order):
    with pytest.raises(ConflictError):
        order.transition_to(
            OrderStatus.ACCEPTED,
            actor_type="customer",
            source="whatsapp",
        )


def test_order_status_history(order):
    user_id = uuid4()

    order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="staff",
        source="whatsapp",
        changed_by_user_id=user_id,
    )

    change = order.history[-1]

    assert change.previous_status == OrderStatus.PENDING
    assert change.new_status == OrderStatus.ACCEPTED
    assert change.changed_by_user_id == user_id


def test_order_converted_cart_rejected(cart, customer):
    cart.mark_converted()

    with pytest.raises(ConflictError):
        Order.from_cart(
            cart,
            customer,
            "DJ-000003",
            FulfillmentType.PICKUP,
        )
