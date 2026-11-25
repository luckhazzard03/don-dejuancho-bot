from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.cart import Cart
from app.domain.entities.customer import Customer
from app.domain.entities.modifier import Modifier
from app.domain.entities.order import Order
from app.domain.entities.product import Product
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.enums.order_status import OrderStatus
from app.domain.exceptions.validation import ValidationError
from app.domain.value_objects import Address, Money, PhoneNumber
from app.mappers import OrderMapper, OrderPersistenceData


@pytest.fixture
def order():
    restaurant_id = uuid4()

    customer = Customer(
        id=uuid4(),
        restaurant_id=restaurant_id,
        phone=PhoneNumber("+573001234567"),
        full_name="Cliente de prueba",
    )

    product = Product(
        id=uuid4(),
        restaurant_id=restaurant_id,
        category_id=uuid4(),
        name="Hamburguesa especial",
        price=Money(Decimal("18000.00")),
        price_verified=True,
    )

    modifier = Modifier(
        id=uuid4(),
        restaurant_id=restaurant_id,
        group_id=uuid4(),
        name="Tocineta",
        extra_price=Money(Decimal("3500.00")),
    )

    cart = Cart(
        id=uuid4(),
        restaurant_id=restaurant_id,
        customer_id=customer.id,
    )

    cart.add_product(
        product,
        quantity=2,
        modifiers=((modifier, 1),),
        notes="Sin cebolla",
    )

    return Order.from_cart(
        cart=cart,
        customer=customer,
        order_number="DJ-000001",
        fulfillment_type=FulfillmentType.DELIVERY,
        delivery_address=Address(
            address="Calle 10 # 20-30",
            neighborhood="Santa Librada",
            city="Bogotá",
            instructions="Casa de dos pisos",
        ),
        delivery_fee=Money(Decimal("4000.00")),
        discount=Money(Decimal("2000.00")),
    )


@pytest.fixture
def mapper():
    return OrderMapper()


@pytest.fixture
def persistence(mapper, order):
    return mapper.to_model(order)


def restore(mapper, persistence):
    return mapper.to_domain(
        persistence.order,
        items=persistence.items,
        modifiers=persistence.modifiers,
        history=persistence.history,
    )


def test_persistence_type(persistence):
    assert isinstance(persistence, OrderPersistenceData)


def test_order_round_trip(mapper, persistence, order):
    restored = restore(mapper, persistence)

    assert restored == order
    assert restored is not order


def test_order_identity(persistence, order):
    assert persistence.order.id == order.id
    assert persistence.order.restaurant_id == order.restaurant_id
    assert persistence.order.customer_id == order.customer_id
    assert persistence.order.cart_id == order.cart_id


def test_order_number(persistence):
    assert persistence.order.order_number == "DJ-000001"


def test_customer_snapshot(persistence):
    assert persistence.order.customer_name == "Cliente de prueba"
    assert persistence.order.customer_phone == "+573001234567"


def test_currency(persistence):
    assert persistence.order.currency == "COP"


def test_order_subtotal(persistence):
    assert persistence.order.subtotal == Decimal("43000.00")


def test_order_total(persistence):
    assert persistence.order.total == Decimal("45000.00")


def test_delivery_fee(persistence):
    assert persistence.order.delivery_fee == Decimal("4000.00")


def test_discount(persistence):
    assert persistence.order.discount == Decimal("2000.00")


def test_delivery_address(persistence):
    assert persistence.order.delivery_address == "Calle 10 # 20-30"
    assert persistence.order.delivery_neighborhood == "Santa Librada"
    assert persistence.order.delivery_city == "Bogotá"
    assert persistence.order.delivery_instructions == "Casa de dos pisos"


def test_product_snapshot(persistence):
    item = persistence.items[0]

    assert item.product_name == "Hamburguesa especial"
    assert item.unit_price == Decimal("18000.00")
    assert item.quantity == 2
    assert item.notes == "Sin cebolla"


def test_product_totals(persistence):
    item = persistence.items[0]

    assert item.modifiers_total == Decimal("3500.00")
    assert item.line_total == Decimal("43000.00")


def test_modifier_snapshot(persistence):
    modifier = persistence.modifiers[0]

    assert modifier.modifier_name == "Tocineta"
    assert modifier.unit_price == Decimal("3500.00")
    assert modifier.quantity == 1
    assert modifier.line_total == Decimal("3500.00")


def test_child_identifiers(persistence, order):
    assert persistence.items[0].order_id == order.id
    assert persistence.modifiers[0].order_item_id == persistence.items[0].id


def test_initial_history(persistence):
    history = persistence.history[0]

    assert history.previous_status is None
    assert history.new_status == OrderStatus.PENDING
    assert history.actor_type == "system"


def test_status_update(mapper, persistence, order):
    order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="staff",
        source="whatsapp",
        changed_by_user_id=uuid4(),
    )

    result = mapper.update_model(
        order,
        persistence.order,
    )

    assert result is persistence.order
    assert result.status == OrderStatus.ACCEPTED
    assert result.accepted_at == order.accepted_at
    assert result.total == Decimal("45000.00")


def test_new_history_only(mapper, persistence, order):
    user_id = uuid4()

    order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="staff",
        source="whatsapp",
        changed_by_user_id=user_id,
    )

    records = mapper.new_history_records(
        order,
        existing_history=persistence.history,
    )

    assert len(records) == 1
    assert records[0].previous_status == OrderStatus.PENDING
    assert records[0].new_status == OrderStatus.ACCEPTED
    assert records[0].changed_by_user_id == user_id


def test_no_duplicate_history(mapper, persistence, order):
    records = mapper.new_history_records(
        order,
        existing_history=persistence.history,
    )

    assert records == []


def test_history_after_multiple_transitions(
    mapper,
    persistence,
    order,
):
    user_id = uuid4()

    for status in (
        OrderStatus.ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY,
    ):
        order.transition_to(
            status,
            actor_type="staff",
            source="whatsapp",
            changed_by_user_id=user_id,
        )

    records = mapper.new_history_records(
        order,
        existing_history=persistence.history,
    )

    assert len(records) == 3
    assert records[-1].new_status == OrderStatus.READY

    mapper.update_model(order, persistence.order)
    persistence.history.extend(records)

    assert restore(mapper, persistence) == order

    assert (
        mapper.new_history_records(
            order,
            existing_history=persistence.history,
        )
        == []
    )


def test_customer_cancellation(mapper, persistence, order):
    order.cancel_by_customer("Cambio de planes")

    mapper.update_model(order, persistence.order)

    records = mapper.new_history_records(
        order,
        existing_history=persistence.history,
    )

    persistence.history.extend(records)

    restored = restore(mapper, persistence)

    assert restored.status == OrderStatus.CANCELLED
    assert restored.cancellation_reason == "Cambio de planes"
    assert restored.cancelled_at is not None
    assert restored.history[-1].actor_type == "customer"


@pytest.mark.parametrize(
    "field",
    ["id", "restaurant_id", "customer_id", "cart_id"],
)
def test_identity_protection(
    mapper,
    persistence,
    order,
    field,
):
    entity = replace(order, **{field: uuid4()})

    with pytest.raises(ValidationError):
        mapper.update_model(entity, persistence.order)


def test_order_number_protection(mapper, persistence, order):
    entity = replace(order, order_number="DJ-000002")

    with pytest.raises(ValidationError):
        mapper.update_model(entity, persistence.order)


def test_historical_amount_protection(
    mapper,
    persistence,
    order,
):
    entity = replace(
        order,
        delivery_fee=Money(Decimal("5000.00")),
    )

    with pytest.raises(ValidationError):
        mapper.update_model(entity, persistence.order)


@pytest.mark.parametrize(
    "field",
    ["subtotal", "total"],
)
def test_invalid_order_amount(mapper, persistence, field):
    setattr(
        persistence.order,
        field,
        Decimal("99999.00"),
    )

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


@pytest.mark.parametrize(
    "field",
    ["modifiers_total", "line_total"],
)
def test_invalid_item_amount(mapper, persistence, field):
    setattr(
        persistence.items[0],
        field,
        Decimal("99999.00"),
    )

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_invalid_modifier_amount(mapper, persistence):
    persistence.modifiers[0].line_total = Decimal("99999.00")

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


@pytest.mark.parametrize(
    "field",
    ["restaurant_id", "order_id"],
)
def test_foreign_item(mapper, persistence, field):
    setattr(persistence.items[0], field, uuid4())

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


@pytest.mark.parametrize(
    "field",
    ["restaurant_id", "order_item_id"],
)
def test_foreign_modifier(mapper, persistence, field):
    setattr(persistence.modifiers[0], field, uuid4())

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


@pytest.mark.parametrize(
    "field",
    ["restaurant_id", "order_id"],
)
def test_foreign_history(mapper, persistence, field):
    setattr(persistence.history[0], field, uuid4())

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_duplicate_items(mapper, persistence):
    persistence.items.append(persistence.items[0])

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_duplicate_modifiers(mapper, persistence):
    persistence.modifiers.append(persistence.modifiers[0])

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_duplicate_history(mapper, persistence):
    persistence.history.append(persistence.history[0])

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_missing_items(mapper, persistence):
    persistence.items.clear()
    persistence.modifiers.clear()

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_missing_modifiers(mapper, persistence):
    persistence.modifiers.clear()

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_invalid_currency(mapper, persistence):
    persistence.order.currency = "USD"

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_incomplete_address(mapper, persistence):
    persistence.order.delivery_neighborhood = None

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_history_cannot_be_modified(
    mapper,
    persistence,
    order,
):
    persistence.history[0].source = "modified"

    with pytest.raises(ValidationError):
        mapper.new_history_records(
            order,
            existing_history=persistence.history,
        )


@pytest.mark.parametrize(
    "fulfillment",
    [FulfillmentType.PICKUP, FulfillmentType.DINE_IN],
)
def test_order_without_delivery(mapper, order, fulfillment):
    entity = replace(
        order,
        fulfillment_type=fulfillment,
        delivery_address=None,
        delivery_fee=Money.zero(),
    )

    persistence = mapper.to_model(entity)
    restored = restore(mapper, persistence)

    assert restored.delivery_address is None
    assert restored.delivery_fee.is_zero()
    assert restored.total.amount == Decimal("41000.00")


def test_history_preserves_existing_ids(
    mapper,
    persistence,
    order,
):
    initial_id = persistence.history[0].id

    order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="staff",
        source="api",
        changed_by_user_id=uuid4(),
    )

    records = mapper.new_history_records(
        order,
        existing_history=persistence.history,
    )

    assert persistence.history[0].id == initial_id
    assert records[0].id != initial_id


def test_history_mapper_rejects_naive_model_date(persistence):
    from app.mappers.order_mapper import OrderStatusHistoryMapper

    model = persistence.history[0]

    model.created_at = model.created_at.replace(tzinfo=None)

    with pytest.raises(
        ValidationError,
        match="La fecha del historial requiere zona horaria",
    ):
        OrderStatusHistoryMapper().to_domain(model)


def test_history_mapper_rejects_naive_entity_date(order):
    from copy import deepcopy

    from app.mappers.order_mapper import OrderStatusHistoryMapper

    entity = deepcopy(order.history[0])

    object.__setattr__(
        entity,
        "created_at",
        entity.created_at.replace(tzinfo=None),
    )

    with pytest.raises(
        ValidationError,
        match="La fecha del historial requiere zona horaria",
    ):
        OrderStatusHistoryMapper().to_model(
            entity,
            restaurant_id=order.restaurant_id,
            order_id=order.id,
        )


def test_mapper_rejects_partial_delivery_address(
    mapper,
    persistence,
):
    persistence.order.delivery_address = None

    with pytest.raises(
        ValidationError,
        match="La informacion de domicilio esta incompleta",
    ):
        restore(mapper, persistence)
