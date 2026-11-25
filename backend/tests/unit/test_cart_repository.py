from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.domain.entities.cart import Cart
from app.domain.entities.modifier import Modifier
from app.domain.entities.product import Product
from app.domain.enums.cart_status import CartStatus
from app.domain.exceptions import ValidationError
from app.domain.interfaces.cart_repository import CartRepository
from app.domain.interfaces.modifier_repository import ModifierRepository
from app.domain.interfaces.product_repository import ProductRepository
from app.domain.value_objects import Money
from app.mappers.cart_mapper import CartMapper
from app.repositories import SQLAlchemyCartRepository


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def products():
    return MagicMock(spec=ProductRepository)


@pytest.fixture
def modifiers():
    return MagicMock(spec=ModifierRepository)


@pytest.fixture
def repository(session, products, modifiers):
    return SQLAlchemyCartRepository(
        session=session,
        product_repository=products,
        modifier_repository=modifiers,
    )


@pytest.fixture
def cart():
    return Cart(
        id=uuid4(),
        restaurant_id=uuid4(),
        customer_id=uuid4(),
    )


@pytest.fixture
def product(cart):
    return Product(
        id=uuid4(),
        restaurant_id=cart.restaurant_id,
        category_id=uuid4(),
        name="Hamburguesa",
        price=Money(15000),
        price_verified=True,
        active=True,
        available=True,
    )


@pytest.fixture
def modifier(cart):
    return Modifier(
        id=uuid4(),
        restaurant_id=cart.restaurant_id,
        group_id=uuid4(),
        name="Queso adicional",
        extra_price=Money(2000),
        active=True,
        available=True,
    )


@pytest.fixture
def persistence(cart, product, modifier):
    cart.add_product(
        product,
        quantity=2,
        modifiers=((modifier, 1),),
    )

    return CartMapper().to_model(cart)


def compiled(session, index=0):
    statement = session.scalars.call_args_list[index].args[0]
    return statement.compile(dialect=postgresql.dialect())


def sql(session, index=0):
    return str(compiled(session, index))


def params(session, index=0):
    return compiled(session, index).params


def test_contract(repository):
    assert isinstance(repository, CartRepository)


def test_default_dependencies(session):
    repository = SQLAlchemyCartRepository(session)

    assert isinstance(repository._mapper, CartMapper)
    assert isinstance(repository._product_repository, ProductRepository)
    assert isinstance(repository._modifier_repository, ModifierRepository)


def test_get_by_id_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_by_id(uuid4(), uuid4()) is None
    assert session.scalars.call_count == 1


def test_get_by_id_filters(repository, session, cart):
    session.scalars.return_value.one_or_none.return_value = None

    repository.get_by_id(cart.restaurant_id, cart.id)

    assert "carts.restaurant_id =" in sql(session)
    assert "carts.id =" in sql(session)
    assert cart.restaurant_id in params(session).values()
    assert cart.id in params(session).values()


def test_empty_cart(repository, session, cart, products, modifiers):
    model = CartMapper().to_model(cart).cart

    session.scalars.return_value.one_or_none.return_value = model
    session.scalars.return_value.all.return_value = []

    result = repository.get_by_id(cart.restaurant_id, cart.id)

    assert result == cart
    assert result.is_empty

    products.get_by_ids.assert_not_called()
    modifiers.get_modifiers_by_ids.assert_not_called()

    assert session.scalars.call_count == 2


def test_hydrate_cart(
    repository,
    session,
    cart,
    persistence,
    products,
    modifiers,
    product,
    modifier,
):
    session.scalars.return_value.one_or_none.return_value = persistence.cart
    session.scalars.return_value.all.side_effect = [
        persistence.items,
        persistence.modifiers,
    ]

    products.get_by_ids.return_value = [product]
    modifiers.get_modifiers_by_ids.return_value = [modifier]

    result = repository.get_by_id(cart.restaurant_id, cart.id)

    assert result == cart
    assert result.total_quantity == 2
    assert result.subtotal == Money(34000)

    products.get_by_ids.assert_called_once_with(
        cart.restaurant_id,
        (product.id,),
    )

    modifiers.get_modifiers_by_ids.assert_called_once_with(
        cart.restaurant_id,
        (modifier.id,),
    )


def test_current_catalog_prices(
    repository,
    session,
    cart,
    persistence,
    products,
    modifiers,
    product,
    modifier,
):
    product.change_price(Money(18000))
    modifier.change_price(Money(3000))

    session.scalars.return_value.one_or_none.return_value = persistence.cart
    session.scalars.return_value.all.side_effect = [
        persistence.items,
        persistence.modifiers,
    ]

    products.get_by_ids.return_value = [product]
    modifiers.get_modifiers_by_ids.return_value = [modifier]

    result = repository.get_by_id(cart.restaurant_id, cart.id)

    assert result.subtotal == Money(42000)


def test_missing_catalog_product(
    repository,
    session,
    cart,
    persistence,
    products,
    modifiers,
    modifier,
):
    session.scalars.return_value.one_or_none.return_value = persistence.cart
    session.scalars.return_value.all.side_effect = [
        persistence.items,
        persistence.modifiers,
    ]

    products.get_by_ids.return_value = []
    modifiers.get_modifiers_by_ids.return_value = [modifier]

    with pytest.raises(ValidationError):
        repository.get_by_id(cart.restaurant_id, cart.id)


def test_missing_catalog_modifier(
    repository,
    session,
    cart,
    persistence,
    products,
    modifiers,
    product,
):
    session.scalars.return_value.one_or_none.return_value = persistence.cart
    session.scalars.return_value.all.side_effect = [
        persistence.items,
        persistence.modifiers,
    ]

    products.get_by_ids.return_value = [product]
    modifiers.get_modifiers_by_ids.return_value = []

    with pytest.raises(ValidationError):
        repository.get_by_id(cart.restaurant_id, cart.id)


def test_get_active_cart(repository, session, cart):
    session.scalars.return_value.one_or_none.return_value = (
        CartMapper().to_model(cart).cart
    )
    session.scalars.return_value.all.return_value = []

    result = repository.get_active_by_customer(
        cart.restaurant_id,
        cart.customer_id,
    )

    assert result == cart
    assert CartStatus.ACTIVE in params(session).values()
    assert cart.customer_id in params(session).values()


def test_active_cart_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert (
        repository.get_active_by_customer(
            uuid4(),
            uuid4(),
        )
        is None
    )


def test_expired_active_cart(repository, session, cart):
    cart.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    session.scalars.return_value.one_or_none.return_value = (
        CartMapper().to_model(cart).cart
    )
    session.scalars.return_value.all.return_value = []

    result = repository.get_active_by_customer(
        cart.restaurant_id,
        cart.customer_id,
    )

    assert result.status == CartStatus.ACTIVE
    assert result.is_expired()


def test_active_cart_lock(repository, session, cart):
    session.scalars.return_value.one_or_none.return_value = None

    repository.get_active_by_customer(
        cart.restaurant_id,
        cart.customer_id,
        for_update=True,
    )

    assert "FOR UPDATE" in sql(session)


def test_get_for_update(repository, session, cart):
    session.scalars.return_value.one_or_none.return_value = (
        CartMapper().to_model(cart).cart
    )
    session.scalars.return_value.all.return_value = []

    assert (
        repository.get_for_update(
            cart.restaurant_id,
            cart.id,
        )
        == cart
    )

    assert "FOR UPDATE" in sql(session)

    statement = session.scalars.call_args_list[0].args[0]

    assert statement.get_execution_options()["populate_existing"] is True


def test_lock_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_for_update(uuid4(), uuid4()) is None


def test_list_empty(repository, session):
    session.scalars.return_value.all.return_value = []

    assert repository.list_by_customer(uuid4(), uuid4()) == []
    assert session.scalars.call_count == 1


def test_list_filters(repository, session, cart):
    session.scalars.return_value.all.return_value = []

    repository.list_by_customer(
        cart.restaurant_id,
        cart.customer_id,
        limit=25,
        offset=50,
    )

    assert cart.restaurant_id in params(session).values()
    assert cart.customer_id in params(session).values()
    assert 25 in params(session).values()
    assert 50 in params(session).values()

    assert "ORDER BY carts.created_at DESC" in sql(session)


def test_batch_hydration(
    repository,
    session,
    cart,
    persistence,
    products,
    modifiers,
    product,
    modifier,
):
    second_cart = Cart(
        id=uuid4(),
        restaurant_id=cart.restaurant_id,
        customer_id=cart.customer_id,
        status=CartStatus.CANCELLED,
    )

    second_data = CartMapper().to_model(second_cart)

    session.scalars.return_value.all.side_effect = [
        [persistence.cart, second_data.cart],
        persistence.items,
        persistence.modifiers,
    ]

    products.get_by_ids.return_value = [product]
    modifiers.get_modifiers_by_ids.return_value = [modifier]

    result = repository.list_by_customer(
        cart.restaurant_id,
        cart.customer_id,
    )

    assert result == [cart, second_cart]
    assert session.scalars.call_count == 3

    products.get_by_ids.assert_called_once()
    modifiers.get_modifiers_by_ids.assert_called_once()


def test_item_filters(repository, session, cart):
    session.scalars.return_value.all.return_value = []

    repository._load_items(
        cart.restaurant_id,
        (cart.id,),
    )

    assert "cart_items.restaurant_id =" in sql(session)
    assert "cart_items.cart_id IN" in sql(session)


def test_modifier_filters(repository, session, cart):
    session.scalars.return_value.all.return_value = []

    repository._load_modifiers(
        cart.restaurant_id,
        (uuid4(),),
    )

    assert "cart_item_modifiers.restaurant_id =" in sql(session)
    assert "cart_item_modifiers.cart_item_id IN" in sql(session)


def test_empty_item_ids(repository, session):
    assert repository._load_items(uuid4(), ()) == []
    session.scalars.assert_not_called()


def test_empty_modifier_ids(repository, session):
    assert repository._load_modifiers(uuid4(), ()) == []
    session.scalars.assert_not_called()


@pytest.mark.parametrize("limit", [0, -1, 501, True, 1.5])
def test_invalid_limit(repository, session, limit):
    with pytest.raises(ValidationError):
        repository.list_by_customer(
            uuid4(),
            uuid4(),
            limit=limit,
        )

    session.scalars.assert_not_called()


@pytest.mark.parametrize("offset", [-1, True, 1.5])
def test_invalid_offset(repository, session, offset):
    with pytest.raises(ValidationError):
        repository.list_by_customer(
            uuid4(),
            uuid4(),
            offset=offset,
        )

    session.scalars.assert_not_called()


def test_reads_do_not_modify_transaction(repository, session):
    session.scalars.return_value.one_or_none.return_value = None
    session.scalars.return_value.all.return_value = []

    repository.get_by_id(uuid4(), uuid4())
    repository.get_active_by_customer(uuid4(), uuid4())
    repository.list_by_customer(uuid4(), uuid4())

    session.add.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_add_empty_cart(repository, session, cart):
    repository.add(cart)

    model = session.add.call_args.args[0]

    assert model.id == cart.id
    assert model.restaurant_id == cart.restaurant_id
    assert model.customer_id == cart.customer_id
    assert model.status == CartStatus.ACTIVE

    session.add_all.assert_not_called()
    session.flush.assert_called_once()


def test_add_cart_with_product(
    repository,
    session,
    cart,
    product,
):
    item = cart.add_product(product, quantity=3)

    repository.add(cart)

    models = session.add_all.call_args.args[0]

    assert len(models) == 1
    assert models[0].id == item.id
    assert models[0].cart_id == cart.id
    assert models[0].product_id == product.id
    assert models[0].quantity == 3

    session.add_all.assert_called_once()
    assert session.flush.call_count == 2


def test_add_cart_with_modifiers(
    repository,
    session,
    cart,
    persistence,
):
    repository.add(cart)

    items = session.add_all.call_args_list[0].args[0]
    modifiers = session.add_all.call_args_list[1].args[0]

    assert len(items) == 1
    assert len(modifiers) == 1

    assert items[0].cart_id == cart.id
    assert modifiers[0].cart_item_id == items[0].id

    assert session.flush.call_count == 3


def test_add_multiple_items(
    repository,
    session,
    cart,
    product,
):
    first = cart.add_product(product, quantity=1)
    second = cart.add_product(product, quantity=2)

    repository.add(cart)

    models = session.add_all.call_args.args[0]

    assert len(models) == 2
    assert {model.id for model in models} == {
        first.id,
        second.id,
    }


def test_add_modifier_quantity(
    repository,
    session,
    cart,
    product,
    modifier,
):
    cart.add_product(
        product,
        quantity=2,
        modifiers=((modifier, 3),),
    )

    repository.add(cart)

    models = session.add_all.call_args_list[1].args[0]

    assert models[0].modifier_id == modifier.id
    assert models[0].quantity == 3


def test_add_preserves_notes(
    repository,
    session,
    cart,
    product,
):
    cart.notes = "Pedido para recoger"

    cart.add_product(
        product,
        notes="Sin cebolla",
    )

    repository.add(cart)

    root = session.add.call_args.args[0]
    items = session.add_all.call_args.args[0]

    assert root.notes == "Pedido para recoger"
    assert items[0].notes == "Sin cebolla"


def test_add_preserves_expiration(
    repository,
    session,
    cart,
):
    cart.expires_at = datetime.now(UTC) + timedelta(hours=1)

    repository.add(cart)

    model = session.add.call_args.args[0]

    assert model.expires_at == cart.expires_at


def test_add_preserves_restaurant(
    repository,
    session,
    cart,
    persistence,
):
    repository.add(cart)

    root = session.add.call_args.args[0]
    items = session.add_all.call_args_list[0].args[0]
    modifiers = session.add_all.call_args_list[1].args[0]

    assert root.restaurant_id == cart.restaurant_id

    assert all(item.restaurant_id == cart.restaurant_id for item in items)

    assert all(modifier.restaurant_id == cart.restaurant_id for modifier in modifiers)


def test_add_persistence_order(
    repository,
    session,
    cart,
    persistence,
):
    repository.add(cart)

    operations = [call[0] for call in session.method_calls]

    assert operations == [
        "add",
        "flush",
        "add_all",
        "flush",
        "add_all",
        "flush",
    ]


def test_add_does_not_commit(
    repository,
    session,
    cart,
    persistence,
):
    repository.add(cart)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_add_root_flush_error(
    repository,
    session,
    cart,
    persistence,
):
    session.flush.side_effect = RuntimeError("Cart persistence error")

    with pytest.raises(
        RuntimeError,
        match="Cart persistence error",
    ):
        repository.add(cart)

    session.add_all.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_add_modifier_flush_error(
    repository,
    session,
    cart,
    persistence,
):
    session.flush.side_effect = [
        None,
        None,
        RuntimeError("Modifier persistence error"),
    ]

    with pytest.raises(
        RuntimeError,
        match="Modifier persistence error",
    ):
        repository.add(cart)

    assert session.flush.call_count == 3

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def configure_update(session, persistence):
    session.scalars.return_value.one_or_none.return_value = persistence.cart

    session.scalars.return_value.all.side_effect = [
        persistence.items,
        persistence.modifiers,
    ]


def test_update_cart_not_found(repository, session, cart):
    from app.domain.exceptions import NotFoundError

    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(NotFoundError):
        repository.update(cart)

    session.flush.assert_not_called()


def test_update_empty_cart(repository, session, cart):
    data = CartMapper().to_model(cart)

    configure_update(session, data)

    cart.notes = "Recoger en el local"

    repository.update(cart)

    assert data.cart.notes == cart.notes

    session.add.assert_not_called()
    session.delete.assert_not_called()


def test_update_locks_cart(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    repository.update(cart)

    assert "FOR UPDATE" in sql(session)


def test_update_quantity(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    item_id = cart.items[0].id

    cart.change_quantity(item_id, 5)

    repository.update(cart)

    assert persistence.items[0].quantity == 5
    assert persistence.items[0].id == item_id

    session.add.assert_not_called()
    session.delete.assert_not_called()


def test_update_add_product(
    repository,
    session,
    cart,
    persistence,
    product,
):
    configure_update(session, persistence)

    new_item = cart.add_product(product, quantity=3)

    repository.update(cart)

    inserted = session.add.call_args.args[0]

    assert inserted.id == new_item.id
    assert inserted.quantity == 3
    assert inserted.cart_id == cart.id

    session.add.assert_called_once()
    session.delete.assert_not_called()


def test_update_add_product_with_modifier(
    repository,
    session,
    cart,
    persistence,
    product,
    modifier,
):
    configure_update(session, persistence)

    item = cart.add_product(
        product,
        quantity=1,
        modifiers=((modifier, 2),),
    )

    repository.update(cart)

    inserted_item = session.add.call_args_list[0].args[0]
    inserted_modifier = session.add.call_args_list[1].args[0]

    assert inserted_item.id == item.id
    assert inserted_modifier.cart_item_id == item.id
    assert inserted_modifier.quantity == 2

    assert session.add.call_count == 2


def test_update_remove_product(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    cart.remove_item(cart.items[0].id)

    repository.update(cart)

    deleted_modifier = session.delete.call_args_list[0].args[0]
    deleted_item = session.delete.call_args_list[1].args[0]

    assert deleted_modifier.id == persistence.modifiers[0].id
    assert deleted_item.id == persistence.items[0].id

    session.add.assert_not_called()


def test_update_clear_cart(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    cart.clear()

    repository.update(cart)

    assert cart.is_empty
    assert session.delete.call_count == 2

    session.add.assert_not_called()


def test_update_without_duplicates(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    repository.update(cart)

    session.add.assert_not_called()
    session.delete.assert_not_called()
    session.add_all.assert_not_called()


def test_update_cancel_cart(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    cart.cancel()

    repository.update(cart)

    assert persistence.cart.status == CartStatus.CANCELLED


def test_update_preserves_identity(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    repository.update(cart)

    assert persistence.cart.id == cart.id
    assert persistence.cart.restaurant_id == cart.restaurant_id
    assert persistence.cart.customer_id == cart.customer_id


def test_update_rejects_product_identity_change(
    repository,
    session,
    cart,
    persistence,
):
    persistence.items[0].product_id = uuid4()

    configure_update(session, persistence)

    with pytest.raises(ValidationError):
        repository.update(cart)

    session.flush.assert_not_called()
    session.add.assert_not_called()
    session.delete.assert_not_called()


@pytest.mark.parametrize(
    "field",
    ["modifier_id", "cart_item_id"],
)
def test_update_rejects_modifier_identity_change(
    repository,
    session,
    cart,
    persistence,
    field,
):
    setattr(persistence.modifiers[0], field, uuid4())

    configure_update(session, persistence)

    with pytest.raises(ValidationError):
        repository.update(cart)

    session.flush.assert_not_called()


def test_update_does_not_commit(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    repository.update(cart)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_flush_error(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    session.flush.side_effect = RuntimeError("Cart update error")

    with pytest.raises(
        RuntimeError,
        match="Cart update error",
    ):
        repository.update(cart)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


@pytest.mark.parametrize(
    "status",
    [
        CartStatus.CONVERTED,
        CartStatus.CANCELLED,
        CartStatus.ABANDONED,
        CartStatus.EXPIRED,
    ],
)
def test_terminal_cart_cannot_reactivate(
    repository,
    session,
    cart,
    persistence,
    status,
):
    from app.domain.exceptions import ConflictError

    persistence.cart.status = status
    configure_update(session, persistence)

    with pytest.raises(ConflictError) as error:
        repository.update(cart)

    assert error.value.code == "CART_TERMINAL_STATE"

    session.flush.assert_not_called()
    session.add.assert_not_called()
    session.delete.assert_not_called()


def test_terminal_cart_cannot_change_status(
    repository,
    session,
    cart,
    persistence,
):
    from app.domain.exceptions import ConflictError

    persistence.cart.status = CartStatus.CANCELLED
    cart.status = CartStatus.CONVERTED

    configure_update(session, persistence)

    with pytest.raises(ConflictError):
        repository.update(cart)


def test_terminal_cart_unchanged(
    repository,
    session,
    cart,
    persistence,
):
    cart.status = CartStatus.CONVERTED
    persistence.cart.status = CartStatus.CONVERTED

    configure_update(session, persistence)

    repository.update(cart)

    session.add.assert_not_called()
    session.delete.assert_not_called()


def test_terminal_cart_cannot_change_quantity(
    repository,
    session,
    cart,
    persistence,
):
    from app.domain.exceptions import ConflictError

    cart.change_quantity(cart.items[0].id, 10)

    cart.status = CartStatus.CONVERTED
    persistence.cart.status = CartStatus.CONVERTED

    configure_update(session, persistence)

    with pytest.raises(ConflictError):
        repository.update(cart)

    session.flush.assert_not_called()


def test_terminal_cart_cannot_change_notes(
    repository,
    session,
    cart,
    persistence,
):
    from app.domain.exceptions import ConflictError

    cart.status = CartStatus.CANCELLED
    persistence.cart.status = CartStatus.CANCELLED
    cart.notes = "Nota modificada"

    configure_update(session, persistence)

    with pytest.raises(ConflictError):
        repository.update(cart)


def test_terminal_cart_cannot_change_expiration(
    repository,
    session,
    cart,
    persistence,
):
    from app.domain.exceptions import ConflictError

    cart.status = CartStatus.EXPIRED
    persistence.cart.status = CartStatus.EXPIRED
    cart.expires_at = datetime.now(UTC) + timedelta(hours=1)

    configure_update(session, persistence)

    with pytest.raises(ConflictError):
        repository.update(cart)


def test_terminal_cart_cannot_remove_modifier(
    repository,
    session,
    cart,
    persistence,
):
    from dataclasses import replace

    from app.domain.exceptions import ConflictError

    cart._items[0] = replace(
        cart.items[0],
        modifiers=(),
    )

    cart.status = CartStatus.CONVERTED
    persistence.cart.status = CartStatus.CONVERTED

    configure_update(session, persistence)

    with pytest.raises(ConflictError):
        repository.update(cart)


def test_invalid_cart_status(
    repository,
    session,
    cart,
    persistence,
):
    cart.status = "invalid"

    configure_update(session, persistence)

    with pytest.raises(ValidationError):
        repository.update(cart)

    session.flush.assert_not_called()


def test_duplicate_persistence_items(
    repository,
    session,
    persistence,
):
    persistence.items.append(persistence.items[0])

    with pytest.raises(ValidationError):
        repository._validate_persistence_data(persistence)

    session.add.assert_not_called()


def test_duplicate_persistence_modifiers(
    repository,
    session,
    persistence,
):
    persistence.modifiers.append(persistence.modifiers[0])

    with pytest.raises(ValidationError):
        repository._validate_persistence_data(persistence)

    session.add.assert_not_called()


def test_add_rejects_duplicate_modifier_ids(
    repository,
    session,
    cart,
    persistence,
):
    mapper = MagicMock(spec=CartMapper)

    persistence.modifiers.append(persistence.modifiers[0])
    mapper.to_model.return_value = persistence

    repository._mapper = mapper

    with pytest.raises(ValidationError):
        repository.add(cart)

    session.add.assert_not_called()
    session.flush.assert_not_called()


def test_update_rejects_duplicate_modifier_ids(
    repository,
    session,
    cart,
    persistence,
):
    mapper = MagicMock(spec=CartMapper)

    persistence.modifiers.append(persistence.modifiers[0])
    mapper.to_model.return_value = persistence

    repository._mapper = mapper

    configure_update(session, persistence)

    with pytest.raises(ValidationError):
        repository.update(cart)

    session.flush.assert_not_called()


def test_update_lock_precedes_component_queries(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    repository.update(cart)

    assert "FOR UPDATE" in sql(session, 0)
    assert "FROM cart_items" in sql(session, 1)
    assert "FROM cart_item_modifiers" in sql(session, 2)


def test_update_refreshes_locked_root(
    repository,
    session,
    cart,
    persistence,
):
    configure_update(session, persistence)

    repository.update(cart)

    statement = session.scalars.call_args_list[0].args[0]

    assert statement.get_execution_options()["populate_existing"] is True
