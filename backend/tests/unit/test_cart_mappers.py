from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.cart import Cart
from app.domain.entities.modifier import Modifier
from app.domain.entities.product import Product
from app.domain.enums.cart_status import CartStatus
from app.domain.exceptions.validation import ValidationError
from app.domain.value_objects.money import Money
from app.mappers import (
    CartItemMapper,
    CartItemModifierMapper,
    CartMapper,
    CartPersistenceData,
)


@pytest.fixture
def product():
    return Product(
        id=uuid4(),
        restaurant_id=uuid4(),
        category_id=uuid4(),
        name="Hamburguesa especial",
        price=Money(Decimal("18000.00")),
        price_verified=True,
    )


@pytest.fixture
def modifier(product):
    return Modifier(
        id=uuid4(),
        restaurant_id=product.restaurant_id,
        group_id=uuid4(),
        name="Tocineta",
        extra_price=Money(Decimal("3500.00")),
    )


@pytest.fixture
def cart(product, modifier):
    entity = Cart(
        id=uuid4(),
        restaurant_id=product.restaurant_id,
        customer_id=uuid4(),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        notes="Pedido de prueba",
    )

    entity.add_product(
        product,
        quantity=2,
        modifiers=((modifier, 1),),
        notes="Sin cebolla",
    )

    return entity


@pytest.fixture
def mapper():
    return CartMapper()


@pytest.fixture
def persistence(mapper, cart):
    return mapper.to_model(cart)


def restore(
    mapper,
    persistence,
    product,
    modifier,
):
    return mapper.to_domain(
        persistence.cart,
        items=persistence.items,
        modifiers=persistence.modifiers,
        products={product.id: product},
        catalog_modifiers={modifier.id: modifier},
    )


def test_persistence_data_type(persistence):
    assert isinstance(persistence, CartPersistenceData)


def test_cart_identity(persistence, cart):
    assert persistence.cart.id == cart.id
    assert persistence.cart.restaurant_id == cart.restaurant_id
    assert persistence.cart.customer_id == cart.customer_id


def test_cart_fields(persistence, cart):
    assert persistence.cart.status == cart.status
    assert persistence.cart.expires_at == cart.expires_at
    assert persistence.cart.notes == cart.notes


def test_cart_item_fields(persistence, cart):
    model = persistence.items[0]
    entity = cart.items[0]

    assert model.id == entity.id
    assert model.cart_id == cart.id
    assert model.restaurant_id == cart.restaurant_id
    assert model.product_id == entity.product_id
    assert model.quantity == entity.quantity
    assert model.notes == entity.notes


def test_modifier_fields(persistence, cart):
    model = persistence.modifiers[0]
    entity = cart.items[0].modifiers[0]

    assert model.id == entity.id
    assert model.cart_item_id == cart.items[0].id
    assert model.restaurant_id == cart.restaurant_id
    assert model.modifier_id == entity.modifier_id
    assert model.quantity == entity.quantity


def test_cart_round_trip(
    mapper,
    persistence,
    cart,
    product,
    modifier,
):
    restored = restore(
        mapper,
        persistence,
        product,
        modifier,
    )

    assert restored == cart
    assert restored is not cart


def test_cart_total(
    mapper,
    persistence,
    product,
    modifier,
):
    restored = restore(
        mapper,
        persistence,
        product,
        modifier,
    )

    assert restored.subtotal.amount == Decimal("43000.00")


def test_cart_quantity(
    mapper,
    persistence,
    product,
    modifier,
):
    restored = restore(
        mapper,
        persistence,
        product,
        modifier,
    )

    assert restored.total_quantity == 2


def test_current_product_price(
    mapper,
    persistence,
    product,
    modifier,
):
    updated = replace(
        product,
        price=Money(Decimal("20000.00")),
    )

    restored = restore(
        mapper,
        persistence,
        updated,
        modifier,
    )

    assert restored.subtotal.amount == Decimal("47000.00")


def test_current_modifier_price(
    mapper,
    persistence,
    product,
    modifier,
):
    updated = replace(
        modifier,
        extra_price=Money(Decimal("5000.00")),
    )

    restored = restore(
        mapper,
        persistence,
        product,
        updated,
    )

    assert restored.subtotal.amount == Decimal("46000.00")


def test_current_product_name(
    mapper,
    persistence,
    product,
    modifier,
):
    updated = replace(
        product,
        name="Hamburguesa premium",
    )

    restored = restore(
        mapper,
        persistence,
        updated,
        modifier,
    )

    assert restored.items[0].product_name == updated.name


def test_unavailable_product_is_preserved(
    mapper,
    persistence,
    product,
    modifier,
):
    updated = replace(product, available=False)

    restored = restore(
        mapper,
        persistence,
        updated,
        modifier,
    )

    assert len(restored.items) == 1
    assert restored.items[0].product_id == product.id


def test_unavailable_modifier_is_preserved(
    mapper,
    persistence,
    product,
    modifier,
):
    updated = replace(modifier, available=False)

    restored = restore(
        mapper,
        persistence,
        product,
        updated,
    )

    assert len(restored.items[0].modifiers) == 1


def test_empty_cart(mapper, cart):
    cart.clear()

    persistence = mapper.to_model(cart)

    restored = mapper.to_domain(
        persistence.cart,
        items=[],
        modifiers=[],
        products={},
        catalog_modifiers={},
    )

    assert restored.is_empty
    assert restored.subtotal.is_zero()


def test_cart_without_modifiers(
    mapper,
    cart,
    product,
    modifier,
):
    cart.clear()
    cart.add_product(product, quantity=1)

    persistence = mapper.to_model(cart)

    restored = restore(
        mapper,
        persistence,
        product,
        modifier,
    )

    assert restored.items[0].modifiers == ()
    assert restored.subtotal.amount == Decimal("18000.00")


def test_multiple_cart_items(
    mapper,
    cart,
    product,
    modifier,
):
    cart.add_product(product, quantity=1)

    persistence = mapper.to_model(cart)

    restored = restore(
        mapper,
        persistence,
        product,
        modifier,
    )

    assert len(restored.items) == 2
    assert restored.total_quantity == 3
    assert restored.subtotal.amount == Decimal("61000.00")


@pytest.mark.parametrize("status", list(CartStatus))
def test_cart_status(
    mapper,
    cart,
    product,
    modifier,
    status,
):
    cart.status = status

    persistence = mapper.to_model(cart)

    restored = restore(
        mapper,
        persistence,
        product,
        modifier,
    )

    assert restored.status == status


@pytest.mark.parametrize(
    "field",
    ["id", "restaurant_id", "customer_id"],
)
def test_update_rejects_identity_change(
    mapper,
    persistence,
    cart,
    field,
):
    different = replace(
        cart,
        **{field: uuid4()},
    )

    with pytest.raises(ValidationError):
        mapper.update_model(
            different,
            persistence.cart,
        )


def test_update_cart_notes(
    mapper,
    persistence,
    cart,
):
    cart.notes = "Observaciones actualizadas"

    result = mapper.update_model(
        cart,
        persistence.cart,
    )

    assert result is persistence.cart
    assert result.notes == cart.notes


def test_update_cart_quantity(
    mapper,
    persistence,
    cart,
):
    cart.change_quantity(
        cart.items[0].id,
        4,
    )

    result = mapper.to_persistence(
        cart,
        persistence.cart,
    )

    assert result.cart is persistence.cart
    assert result.items[0].quantity == 4
    assert result.items[0].id == cart.items[0].id


def test_removed_item_not_in_persistence(
    mapper,
    persistence,
    cart,
):
    cart.remove_item(cart.items[0].id)

    result = mapper.to_persistence(
        cart,
        persistence.cart,
    )

    assert result.items == []
    assert result.modifiers == []


def test_missing_product(
    mapper,
    persistence,
    modifier,
):
    with pytest.raises(ValidationError):
        mapper.to_domain(
            persistence.cart,
            items=persistence.items,
            modifiers=persistence.modifiers,
            products={},
            catalog_modifiers={modifier.id: modifier},
        )


def test_missing_modifier(
    mapper,
    persistence,
    product,
):
    with pytest.raises(ValidationError):
        mapper.to_domain(
            persistence.cart,
            items=persistence.items,
            modifiers=persistence.modifiers,
            products={product.id: product},
            catalog_modifiers={},
        )


@pytest.mark.parametrize(
    "field",
    ["restaurant_id", "cart_id"],
)
def test_foreign_cart_item(
    mapper,
    persistence,
    product,
    modifier,
    field,
):
    setattr(persistence.items[0], field, uuid4())

    with pytest.raises(ValidationError):
        restore(
            mapper,
            persistence,
            product,
            modifier,
        )


@pytest.mark.parametrize(
    "field",
    ["restaurant_id", "cart_item_id"],
)
def test_foreign_cart_modifier(
    mapper,
    persistence,
    product,
    modifier,
    field,
):
    setattr(persistence.modifiers[0], field, uuid4())

    with pytest.raises(ValidationError):
        restore(
            mapper,
            persistence,
            product,
            modifier,
        )


def test_duplicate_cart_items(
    mapper,
    persistence,
    product,
    modifier,
):
    persistence.items.append(persistence.items[0])

    with pytest.raises(ValidationError):
        restore(
            mapper,
            persistence,
            product,
            modifier,
        )


def test_duplicate_cart_modifiers(
    mapper,
    persistence,
    product,
    modifier,
):
    persistence.modifiers.append(persistence.modifiers[0])

    with pytest.raises(ValidationError):
        restore(
            mapper,
            persistence,
            product,
            modifier,
        )


@pytest.mark.parametrize(
    "field",
    ["id", "restaurant_id"],
)
def test_product_catalog_mismatch(
    persistence,
    product,
    field,
):
    mapper = CartItemMapper()
    different = replace(
        product,
        **{field: uuid4()},
    )

    with pytest.raises(ValidationError):
        mapper.to_domain(
            persistence.items[0],
            different,
        )


@pytest.mark.parametrize(
    "field",
    ["id", "restaurant_id"],
)
def test_modifier_catalog_mismatch(
    persistence,
    modifier,
    field,
):
    mapper = CartItemModifierMapper()
    different = replace(
        modifier,
        **{field: uuid4()},
    )

    with pytest.raises(ValidationError):
        mapper.to_domain(
            persistence.modifiers[0],
            different,
        )


@pytest.mark.parametrize("quantity", [0, -1, True])
def test_invalid_item_quantity(
    mapper,
    persistence,
    product,
    modifier,
    quantity,
):
    persistence.items[0].quantity = quantity

    with pytest.raises(ValidationError):
        restore(
            mapper,
            persistence,
            product,
            modifier,
        )


@pytest.mark.parametrize("quantity", [0, -1, True])
def test_invalid_modifier_quantity(
    mapper,
    persistence,
    product,
    modifier,
    quantity,
):
    persistence.modifiers[0].quantity = quantity

    with pytest.raises(ValidationError):
        restore(
            mapper,
            persistence,
            product,
            modifier,
        )
