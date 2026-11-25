from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.domain.entities.order import Order
from app.domain.enums.order_status import OrderStatus
from app.domain.exceptions import ValidationError
from app.mappers.order_mapper import OrderMapper
from app.models.order import Order as OrderModel
from app.models.order import OrderItem as OrderItemModel
from app.models.order import OrderItemModifier as OrderItemModifierModel
from app.models.order import OrderStatusHistory as OrderStatusHistoryModel
from app.repositories.order_repository import SQLAlchemyOrderRepository


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def mapper():
    return MagicMock(spec=OrderMapper)


@pytest.fixture
def repository(session, mapper):
    return SQLAlchemyOrderRepository(session, mapper)


@pytest.fixture
def restaurant_id():
    return uuid4()


@pytest.fixture
def model(restaurant_id):
    return OrderModel(
        id=uuid4(),
        restaurant_id=restaurant_id,
        customer_id=uuid4(),
        cart_id=uuid4(),
        order_number="DJ-000001",
        status=OrderStatus.PENDING,
    )


def scalar_result(*, one=None, rows=None):
    result = MagicMock()
    result.one_or_none.return_value = one
    result.all.return_value = rows or []
    return result


def sql(session, index=0):
    statement = session.scalars.call_args_list[index].args[0]

    return str(statement.compile(dialect=postgresql.dialect()))


def configure_hydration(session, model):
    item = OrderItemModel(
        id=uuid4(),
        restaurant_id=model.restaurant_id,
        order_id=model.id,
    )

    modifier = OrderItemModifierModel(
        id=uuid4(),
        restaurant_id=model.restaurant_id,
        order_item_id=item.id,
    )

    history = OrderStatusHistoryModel(
        id=uuid4(),
        restaurant_id=model.restaurant_id,
        order_id=model.id,
    )

    session.scalars.side_effect = [
        scalar_result(one=model),
        scalar_result(rows=[item]),
        scalar_result(rows=[modifier]),
        scalar_result(rows=[history]),
    ]

    return item, modifier, history


def test_default_mapper(session):
    repository = SQLAlchemyOrderRepository(session)

    assert isinstance(repository._mapper, OrderMapper)


def test_get_by_id_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert repository.get_by_id(restaurant_id, uuid4()) is None

    assert session.scalars.call_count == 1
    assert "orders.restaurant_id =" in sql(session)
    assert "orders.id =" in sql(session)


def test_get_by_id_hydrates_order(
    repository,
    session,
    mapper,
    model,
):
    item, modifier, history = configure_hydration(session, model)

    entity = MagicMock(spec=Order)
    mapper.to_domain.return_value = entity

    result = repository.get_by_id(
        model.restaurant_id,
        model.id,
    )

    assert result is entity
    assert session.scalars.call_count == 4

    mapper.to_domain.assert_called_once_with(
        model,
        items=[item],
        modifiers=[modifier],
        history=[history],
    )

    assert "FROM order_items" in sql(session, 1)
    assert "FROM order_item_modifiers" in sql(session, 2)
    assert "FROM order_status_history" in sql(session, 3)


def test_get_for_update(
    repository,
    session,
    model,
):
    configure_hydration(session, model)

    repository.get_for_update(
        model.restaurant_id,
        model.id,
    )

    assert "FOR UPDATE" in sql(session)

    statement = session.scalars.call_args_list[0].args[0]

    assert statement.get_execution_options()["populate_existing"] is True


def test_get_by_number(
    repository,
    session,
    model,
):
    configure_hydration(session, model)

    repository.get_by_number(
        model.restaurant_id,
        model.order_number,
    )

    assert "orders.order_number =" in sql(session)
    assert "orders.restaurant_id =" in sql(session)


@pytest.mark.parametrize(
    "number",
    ["", " ", None, 123, "A" * 41],
)
def test_invalid_order_number(
    repository,
    session,
    restaurant_id,
    number,
):
    with pytest.raises(ValidationError):
        repository.get_by_number(
            restaurant_id,
            number,
        )

    session.scalars.assert_not_called()


def test_get_by_cart(
    repository,
    session,
    model,
):
    configure_hydration(session, model)

    repository.get_by_cart(
        model.restaurant_id,
        model.cart_id,
    )

    assert "orders.cart_id =" in sql(session)
    assert "orders.restaurant_id =" in sql(session)


def test_list_by_customer(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.list_by_customer(
            restaurant_id,
            uuid4(),
        )
        == []
    )

    statement = sql(session)

    assert "orders.customer_id =" in statement
    assert "orders.restaurant_id =" in statement
    assert "ORDER BY orders.created_at DESC" in statement
    assert "LIMIT" in statement
    assert "OFFSET" in statement


def test_list_by_restaurant_filters(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    start = datetime.now(UTC)
    end = start + timedelta(days=1)

    repository.list_by_restaurant(
        restaurant_id,
        status=OrderStatus.PENDING,
        created_from=start,
        created_until=end,
    )

    statement = sql(session)

    assert "orders.status =" in statement
    assert "orders.created_at >=" in statement
    assert "orders.created_at <" in statement


def test_list_by_restaurant_without_filters(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert repository.list_by_restaurant(restaurant_id) == []

    assert session.scalars.call_count == 1


@pytest.mark.parametrize(
    "limit",
    [0, -1, 501, True, 1.5],
)
def test_invalid_limit(
    repository,
    restaurant_id,
    limit,
):
    with pytest.raises(ValidationError):
        repository.list_by_restaurant(
            restaurant_id,
            limit=limit,
        )


@pytest.mark.parametrize(
    "offset",
    [-1, True, 1.5],
)
def test_invalid_offset(
    repository,
    restaurant_id,
    offset,
):
    with pytest.raises(ValidationError):
        repository.list_by_restaurant(
            restaurant_id,
            offset=offset,
        )


def test_invalid_status(
    repository,
    restaurant_id,
):
    with pytest.raises(ValidationError):
        repository.list_by_restaurant(
            restaurant_id,
            status="invalid",
        )


@pytest.mark.parametrize(
    "value",
    [datetime(2026, 1, 1), "2026-01-01"],
)
def test_invalid_date(
    repository,
    restaurant_id,
    value,
):
    with pytest.raises(ValidationError):
        repository.list_by_restaurant(
            restaurant_id,
            created_from=value,
        )


def test_invalid_date_range(
    repository,
    restaurant_id,
):
    now = datetime.now(UTC)

    with pytest.raises(ValidationError):
        repository.list_by_restaurant(
            restaurant_id,
            created_from=now,
            created_until=now,
        )


def test_count_by_status(
    repository,
    session,
    restaurant_id,
):
    session.execute.return_value.scalar_one.return_value = 8

    assert (
        repository.count_by_status(
            restaurant_id,
            OrderStatus.PENDING,
        )
        == 8
    )

    statement = session.execute.call_args.args[0]

    compiled = str(statement.compile(dialect=postgresql.dialect()))

    assert "count(orders.id)" in compiled
    assert "orders.restaurant_id =" in compiled
    assert "orders.status =" in compiled


def test_batch_hydration(
    repository,
    session,
    mapper,
    model,
):
    second = OrderModel(
        id=uuid4(),
        restaurant_id=model.restaurant_id,
    )

    first_item = OrderItemModel(
        id=uuid4(),
        restaurant_id=model.restaurant_id,
        order_id=model.id,
    )

    second_item = OrderItemModel(
        id=uuid4(),
        restaurant_id=model.restaurant_id,
        order_id=second.id,
    )

    session.scalars.side_effect = [
        scalar_result(rows=[model, second]),
        scalar_result(rows=[first_item, second_item]),
        scalar_result(),
        scalar_result(),
    ]

    result = repository.list_by_restaurant(model.restaurant_id)

    assert len(result) == 2
    assert session.scalars.call_count == 4
    assert mapper.to_domain.call_count == 2

    calls = mapper.to_domain.call_args_list

    assert calls[0].kwargs["items"] == [first_item]
    assert calls[1].kwargs["items"] == [second_item]


def test_hydration_without_items(
    repository,
    session,
    model,
):
    session.scalars.side_effect = [
        scalar_result(one=model),
        scalar_result(),
        scalar_result(),
    ]

    repository.get_by_id(
        model.restaurant_id,
        model.id,
    )

    assert session.scalars.call_count == 3


def test_reads_do_not_modify_transaction(
    repository,
    session,
    model,
):
    configure_hydration(session, model)

    repository.get_by_id(
        model.restaurant_id,
        model.id,
    )

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.flush.assert_not_called()
    session.add.assert_not_called()
    session.delete.assert_not_called()


@pytest.fixture
def new_order(restaurant_id):
    from app.domain.entities.order import (
        OrderItem,
        OrderItemModifier,
        OrderStatusChange,
    )
    from app.domain.enums.fulfillment_type import FulfillmentType
    from app.domain.enums.sales_channel import SalesChannel
    from app.domain.value_objects import Money, PhoneNumber

    modifier = OrderItemModifier(
        id=uuid4(),
        modifier_id=uuid4(),
        modifier_name="Queso adicional",
        unit_price=Money("2000"),
        quantity=1,
    )

    item = OrderItem(
        id=uuid4(),
        product_id=uuid4(),
        product_name="Hamburguesa",
        unit_price=Money("15000"),
        quantity=2,
        modifiers=(modifier,),
    )

    history = OrderStatusChange(
        previous_status=None,
        new_status=OrderStatus.PENDING,
        actor_type="system",
        source="whatsapp",
    )

    return Order(
        id=uuid4(),
        restaurant_id=restaurant_id,
        customer_id=uuid4(),
        cart_id=uuid4(),
        order_number="DJ-000002",
        customer_name="Cliente de prueba",
        customer_phone=PhoneNumber("3001234567"),
        sales_channel=SalesChannel.WHATSAPP,
        fulfillment_type=FulfillmentType.PICKUP,
        _items=(item,),
        _history=[history],
    )


def test_add_order(session, new_order):
    repository = SQLAlchemyOrderRepository(session)

    repository.add(new_order)

    model = session.add.call_args.args[0]

    assert model.id == new_order.id
    assert model.restaurant_id == new_order.restaurant_id
    assert model.customer_id == new_order.customer_id
    assert model.cart_id == new_order.cart_id
    assert model.order_number == new_order.order_number
    assert model.status == OrderStatus.PENDING
    assert model.total == new_order.total.amount


def test_add_preserves_historical_prices(session, new_order):
    repository = SQLAlchemyOrderRepository(session)

    repository.add(new_order)

    items = session.add_all.call_args_list[0].args[0]
    modifiers = session.add_all.call_args_list[1].args[0]

    assert items[0].product_name == "Hamburguesa"
    assert items[0].unit_price == 15000
    assert items[0].quantity == 2
    assert items[0].modifiers_total == 2000
    assert items[0].line_total == 34000

    assert modifiers[0].modifier_name == "Queso adicional"
    assert modifiers[0].unit_price == 2000
    assert modifiers[0].line_total == 2000


def test_add_initial_history(session, new_order):
    repository = SQLAlchemyOrderRepository(session)

    repository.add(new_order)

    history = session.add_all.call_args_list[2].args[0]

    assert len(history) == 1
    assert history[0].order_id == new_order.id
    assert history[0].restaurant_id == new_order.restaurant_id
    assert history[0].previous_status is None
    assert history[0].new_status == OrderStatus.PENDING
    assert history[0].actor_type == "system"


def test_add_without_modifiers(session, new_order):
    from dataclasses import replace

    new_order._items = (replace(new_order.items[0], modifiers=()),)

    repository = SQLAlchemyOrderRepository(session)

    repository.add(new_order)

    assert session.add_all.call_count == 2
    assert session.flush.call_count == 3

    model = session.add.call_args.args[0]

    assert model.total == 30000


def test_add_persistence_order(session, new_order):
    repository = SQLAlchemyOrderRepository(session)

    repository.add(new_order)

    operations = [call[0] for call in session.mock_calls]

    assert operations == [
        "add",
        "flush",
        "add_all",
        "flush",
        "add_all",
        "flush",
        "add_all",
        "flush",
    ]


def test_add_preserves_relationships(session, new_order):
    repository = SQLAlchemyOrderRepository(session)

    repository.add(new_order)

    items = session.add_all.call_args_list[0].args[0]
    modifiers = session.add_all.call_args_list[1].args[0]

    assert items[0].order_id == new_order.id
    assert items[0].restaurant_id == new_order.restaurant_id
    assert modifiers[0].order_item_id == items[0].id
    assert modifiers[0].restaurant_id == new_order.restaurant_id


def test_add_rejects_non_pending_order(session, new_order):
    new_order.status = OrderStatus.ACCEPTED

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ValidationError):
        repository.add(new_order)

    session.add.assert_not_called()
    session.flush.assert_not_called()


def test_add_rejects_missing_history(session, new_order):
    new_order._history.clear()

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ValidationError):
        repository.add(new_order)

    session.add.assert_not_called()


def test_add_rejects_multiple_history_records(
    session,
    new_order,
):
    new_order._history.append(new_order.history[0])

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ValidationError):
        repository.add(new_order)

    session.add.assert_not_called()


def test_add_rejects_invalid_initial_previous_status(
    session,
    new_order,
):
    from dataclasses import replace

    new_order._history[0] = replace(
        new_order.history[0],
        previous_status=OrderStatus.ACCEPTED,
    )

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ValidationError):
        repository.add(new_order)

    session.add.assert_not_called()


def test_add_rejects_invalid_initial_new_status(
    session,
    new_order,
):
    from dataclasses import replace

    new_order._history[0] = replace(
        new_order.history[0],
        new_status=OrderStatus.ACCEPTED,
    )

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ValidationError):
        repository.add(new_order)

    session.add.assert_not_called()


def test_add_rejects_empty_items(
    repository,
    session,
    mapper,
    new_order,
):
    data = OrderMapper().to_model(new_order)
    data.items.clear()

    mapper.to_model.return_value = data

    with pytest.raises(ValidationError):
        repository.add(new_order)

    session.add.assert_not_called()


def test_add_rejects_duplicate_items(
    repository,
    session,
    mapper,
    new_order,
):
    data = OrderMapper().to_model(new_order)
    data.items.append(data.items[0])

    mapper.to_model.return_value = data

    with pytest.raises(ValidationError):
        repository.add(new_order)

    session.add.assert_not_called()


def test_add_rejects_duplicate_modifiers(
    repository,
    session,
    mapper,
    new_order,
):
    data = OrderMapper().to_model(new_order)
    data.modifiers.append(data.modifiers[0])

    mapper.to_model.return_value = data

    with pytest.raises(ValidationError):
        repository.add(new_order)

    session.add.assert_not_called()


def test_add_does_not_commit(session, new_order):
    repository = SQLAlchemyOrderRepository(session)

    repository.add(new_order)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.delete.assert_not_called()


@pytest.mark.parametrize("failed_flush", [1, 2, 3, 4])
def test_add_propagates_flush_error(
    session,
    new_order,
    failed_flush,
):
    repository = SQLAlchemyOrderRepository(session)

    session.flush.side_effect = [None] * (failed_flush - 1) + [
        RuntimeError("Database error")
    ]

    with pytest.raises(RuntimeError, match="Database error"):
        repository.add(new_order)

    assert session.flush.call_count == failed_flush

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def configure_order_update(session, order):
    data = OrderMapper().to_model(order)

    results = [
        scalar_result(one=data.order),
        scalar_result(rows=data.items),
    ]

    if data.items:
        results.append(scalar_result(rows=data.modifiers))

    results.append(scalar_result(rows=data.history))

    session.scalars.side_effect = results

    return data


def test_update_order_not_found(session, new_order):
    from app.domain.exceptions import NotFoundError

    session.scalars.return_value = scalar_result()

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(NotFoundError):
        repository.update(new_order)

    session.flush.assert_not_called()


def test_update_unchanged_order(session, new_order):
    configure_order_update(session, new_order)

    repository = SQLAlchemyOrderRepository(session)

    repository.update(new_order)

    session.flush.assert_called_once()
    session.add.assert_not_called()
    session.add_all.assert_not_called()
    session.delete.assert_not_called()


def test_update_locks_order(session, new_order):
    configure_order_update(session, new_order)

    repository = SQLAlchemyOrderRepository(session)

    repository.update(new_order)

    assert "FOR UPDATE" in sql(session)

    statement = session.scalars.call_args_list[0].args[0]

    assert statement.get_execution_options()["populate_existing"] is True


@pytest.mark.parametrize(
    "field,value",
    [
        ("order_number", "DJ-MODIFICADO"),
        ("customer_name", "Otro cliente"),
        ("notes", "Notas modificadas"),
    ],
)
def test_update_rejects_historical_fields(
    session,
    new_order,
    field,
    value,
):
    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    setattr(new_order, field, value)

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_SNAPSHOT_IMMUTABLE"

    session.flush.assert_not_called()


def test_update_rejects_customer_change(session, new_order):
    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order.customer_id = uuid4()

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError):
        repository.update(new_order)

    session.flush.assert_not_called()


def test_update_rejects_phone_change(session, new_order):
    from app.domain.exceptions import ConflictError
    from app.domain.value_objects import PhoneNumber

    configure_order_update(session, new_order)

    new_order.customer_phone = PhoneNumber("3101234567")

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError):
        repository.update(new_order)

    session.flush.assert_not_called()


def test_update_rejects_discount_change(session, new_order):
    from app.domain.exceptions import ConflictError
    from app.domain.value_objects import Money

    configure_order_update(session, new_order)

    new_order.discount = Money("1000")

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError):
        repository.update(new_order)

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("product_name", "Otro producto"),
        ("notes", "Otras instrucciones"),
    ],
)
def test_update_rejects_item_changes(
    session,
    new_order,
    field,
    value,
):
    from dataclasses import replace

    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order._items = (
        replace(
            new_order.items[0],
            **{field: value},
        ),
    )

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError):
        repository.update(new_order)

    session.flush.assert_not_called()


def test_update_rejects_quantity_change(session, new_order):
    from dataclasses import replace

    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order._items = (replace(new_order.items[0], quantity=5),)

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError):
        repository.update(new_order)

    session.flush.assert_not_called()


def test_update_rejects_price_change(session, new_order):
    from dataclasses import replace

    from app.domain.exceptions import ConflictError
    from app.domain.value_objects import Money

    configure_order_update(session, new_order)

    new_order._items = (
        replace(
            new_order.items[0],
            unit_price=Money("25000"),
        ),
    )

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError):
        repository.update(new_order)

    session.flush.assert_not_called()


def test_update_rejects_product_identity_change(
    session,
    new_order,
):
    from dataclasses import replace

    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order._items = (replace(new_order.items[0], id=uuid4()),)

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError):
        repository.update(new_order)

    session.flush.assert_not_called()


def test_update_rejects_modifier_change(session, new_order):
    from dataclasses import replace

    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    item = new_order.items[0]

    modifier = replace(
        item.modifiers[0],
        modifier_name="Otro adicional",
    )

    new_order._items = (replace(item, modifiers=(modifier,)),)

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError):
        repository.update(new_order)

    session.flush.assert_not_called()


def test_update_rejects_removed_modifier(session, new_order):
    from dataclasses import replace

    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order._items = (replace(new_order.items[0], modifiers=()),)

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError):
        repository.update(new_order)

    session.flush.assert_not_called()


def test_update_rejects_direct_status_change(
    session,
    new_order,
):
    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order.status = OrderStatus.ACCEPTED

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_HISTORY_REQUIRED"

    session.flush.assert_not_called()


def test_update_rejects_direct_timestamp_change(
    session,
    new_order,
):
    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order.accepted_at = datetime.now(UTC)

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_HISTORY_REQUIRED"

    session.flush.assert_not_called()


def test_update_does_not_commit(session, new_order):
    configure_order_update(session, new_order)

    repository = SQLAlchemyOrderRepository(session)

    repository.update(new_order)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_propagates_flush_error(session, new_order):
    configure_order_update(session, new_order)

    session.flush.side_effect = RuntimeError("Database error")

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(RuntimeError, match="Database error"):
        repository.update(new_order)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_accepts_order(session, new_order):
    data = configure_order_update(session, new_order)

    change = new_order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="system",
        source="api",
    )

    repository = SQLAlchemyOrderRepository(session)
    repository.update(new_order)

    assert data.order.status == OrderStatus.ACCEPTED
    assert data.order.accepted_at == change.created_at

    records = session.add_all.call_args.args[0]

    assert len(records) == 1
    assert records[0].previous_status == OrderStatus.PENDING
    assert records[0].new_status == OrderStatus.ACCEPTED
    assert records[0].order_id == new_order.id
    assert session.flush.call_count == 2


def test_update_multiple_transitions(session, new_order):
    data = configure_order_update(session, new_order)

    for status in (
        OrderStatus.ACCEPTED,
        OrderStatus.PREPARING,
        OrderStatus.READY,
        OrderStatus.DELIVERED,
    ):
        new_order.transition_to(
            status,
            actor_type="system",
            source="api",
        )

    repository = SQLAlchemyOrderRepository(session)
    repository.update(new_order)

    assert data.order.status == OrderStatus.DELIVERED

    records = session.add_all.call_args.args[0]

    assert len(records) == 4
    assert records[-1].new_status == OrderStatus.DELIVERED


def test_update_customer_cancellation(session, new_order):
    data = configure_order_update(session, new_order)

    new_order.cancel_by_customer("No necesito el pedido")

    repository = SQLAlchemyOrderRepository(session)
    repository.update(new_order)

    assert data.order.status == OrderStatus.CANCELLED
    assert data.order.cancellation_reason == "No necesito el pedido"

    records = session.add_all.call_args.args[0]

    assert records[0].actor_type == "customer"


def test_update_rejected_order(session, new_order):
    data = configure_order_update(session, new_order)

    new_order.transition_to(
        OrderStatus.REJECTED,
        actor_type="staff",
        changed_by_user_id=uuid4(),
        source="api",
        reason="Producto agotado",
    )

    repository = SQLAlchemyOrderRepository(session)
    repository.update(new_order)

    assert data.order.status == OrderStatus.REJECTED


def test_update_only_appends_new_history(session, new_order):
    new_order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="system",
        source="api",
    )

    data = configure_order_update(session, new_order)

    original_ids = [record.id for record in data.history]

    new_order.transition_to(
        OrderStatus.PREPARING,
        actor_type="system",
        source="api",
    )

    repository = SQLAlchemyOrderRepository(session)
    repository.update(new_order)

    records = session.add_all.call_args.args[0]

    assert len(records) == 1
    assert records[0].new_status == OrderStatus.PREPARING
    assert [record.id for record in data.history] == original_ids

    session.delete.assert_not_called()


def test_update_rejects_removed_history(session, new_order):
    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order._history.clear()

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_HISTORY_CONFLICT"
    session.flush.assert_not_called()


def test_update_rejects_modified_history(session, new_order):
    from dataclasses import replace

    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order._history[0] = replace(
        new_order.history[0],
        source="modified",
    )

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_HISTORY_CONFLICT"


def test_update_rejects_stale_order(session, new_order):
    from copy import deepcopy

    from app.domain.exceptions import ConflictError

    persisted = deepcopy(new_order)

    persisted.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="system",
        source="api",
    )

    configure_order_update(session, persisted)

    new_order.cancel_by_customer("Cancelar pedido")

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_HISTORY_CONFLICT"
    session.flush.assert_not_called()


def test_update_rejects_invalid_transition(session, new_order):
    from app.domain.entities.order import OrderStatusChange
    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order._history.append(
        OrderStatusChange(
            previous_status=OrderStatus.PENDING,
            new_status=OrderStatus.DELIVERED,
            actor_type="system",
            source="api",
        )
    )

    new_order.status = OrderStatus.DELIVERED

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_INVALID_TRANSITION"


@pytest.mark.parametrize("naive", [True, False])
def test_update_rejects_invalid_history_date(
    session,
    new_order,
    naive,
):
    from dataclasses import replace

    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    initial_date = new_order.history[0].created_at

    change = new_order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="system",
        source="api",
    )

    invalid_date = initial_date.replace(tzinfo=None) if naive else initial_date

    new_order._history[-1] = replace(
        change,
        created_at=invalid_date,
    )

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_HISTORY_DATE_CONFLICT"


def test_update_rejects_customer_acceptance(session, new_order):
    from dataclasses import replace

    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    change = new_order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="system",
        source="api",
    )

    new_order._history[-1] = replace(
        change,
        actor_type="customer",
    )

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "CUSTOMER_TRANSITION_NOT_ALLOWED"


def test_update_rejects_missing_cancellation_reason(
    session,
    new_order,
):
    from dataclasses import replace

    configure_order_update(session, new_order)

    change = new_order.cancel_by_customer("Cancelar")

    new_order._history[-1] = replace(
        change,
        reason=None,
    )

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ValidationError):
        repository.update(new_order)

    session.flush.assert_not_called()


def test_update_rejects_inconsistent_timestamp(
    session,
    new_order,
):
    from app.domain.exceptions import ConflictError

    configure_order_update(session, new_order)

    new_order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="system",
        source="api",
    )

    new_order.accepted_at = None

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_HISTORY_REQUIRED"


def test_update_rejects_missing_persisted_history(
    session,
    new_order,
):
    from app.domain.exceptions import ConflictError

    new_order._history.clear()

    configure_order_update(session, new_order)

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_HISTORY_CONFLICT"


def test_update_rejects_inconsistent_persisted_status(
    session,
    new_order,
):
    from app.domain.exceptions import ConflictError

    new_order.status = OrderStatus.ACCEPTED

    configure_order_update(session, new_order)

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_order)

    assert error.value.code == "ORDER_HISTORY_CONFLICT"


def test_update_history_does_not_commit(session, new_order):
    configure_order_update(session, new_order)

    new_order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="system",
        source="api",
    )

    repository = SQLAlchemyOrderRepository(session)
    repository.update(new_order)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.delete.assert_not_called()


def test_update_history_flush_failure(session, new_order):
    configure_order_update(session, new_order)

    new_order.transition_to(
        OrderStatus.ACCEPTED,
        actor_type="system",
        source="api",
    )

    session.flush.side_effect = [
        None,
        RuntimeError("History persistence error"),
    ]

    repository = SQLAlchemyOrderRepository(session)

    with pytest.raises(
        RuntimeError,
        match="History persistence error",
    ):
        repository.update(new_order)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
