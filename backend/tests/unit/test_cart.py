from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities import Cart, Modifier, Product
from app.domain.enums.cart_status import CartStatus
from app.domain.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.domain.value_objects import Money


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
        name="Hamburguesa especial",
        price=Money(Decimal(22000)),
        price_verified=True,
    )


@pytest.fixture
def modifier(cart):
    return Modifier(
        id=uuid4(),
        restaurant_id=cart.restaurant_id,
        group_id=uuid4(),
        name="Tocineta",
        extra_price=Money(Decimal(4000)),
    )


def test_cart_creation(cart):
    assert cart.status == CartStatus.ACTIVE
    assert cart.is_empty
    assert cart.subtotal.is_zero()


def test_cart_add_product(cart, product):
    item = cart.add_product(product)

    assert len(cart.items) == 1
    assert item.product_id == product.id


def test_cart_product_quantity(cart, product):
    cart.add_product(product, quantity=3)

    assert cart.total_quantity == 3
    assert cart.subtotal.amount == Decimal("66000.00")


def test_cart_add_modifier(cart, product, modifier):
    item = cart.add_product(
        product,
        modifiers=((modifier, 1),),
    )

    assert item.modifiers_total.amount == Decimal("4000.00")
    assert item.subtotal.amount == Decimal("26000.00")


def test_cart_multiple_modifier_units(cart, product, modifier):
    item = cart.add_product(
        product,
        quantity=2,
        modifiers=((modifier, 2),),
    )

    assert item.subtotal.amount == Decimal("60000.00")


def test_cart_duplicate_modifier(cart, product, modifier):
    with pytest.raises(ValidationError):
        cart.add_product(
            product,
            modifiers=((modifier, 1), (modifier, 2)),
        )

    assert cart.is_empty


def test_cart_unavailable_product(cart, product):
    product.mark_unavailable()

    with pytest.raises(ConflictError):
        cart.add_product(product)


def test_cart_unverified_product(cart, product):
    product.change_price(Money(Decimal(25000)))

    with pytest.raises(ConflictError):
        cart.add_product(product)


def test_cart_unavailable_modifier(cart, product, modifier):
    modifier.mark_unavailable()

    with pytest.raises(ConflictError):
        cart.add_product(
            product,
            modifiers=((modifier, 1),),
        )


def test_cart_invalid_quantity(cart, product):
    with pytest.raises(ValidationError):
        cart.add_product(product, quantity=0)


def test_cart_invalid_modifier_quantity(cart, product, modifier):
    with pytest.raises(ValidationError):
        cart.add_product(
            product,
            modifiers=((modifier, -1),),
        )


def test_cart_foreign_product(cart, product):
    product.restaurant_id = uuid4()

    with pytest.raises(ValidationError):
        cart.add_product(product)


def test_cart_foreign_modifier(cart, product, modifier):
    modifier.restaurant_id = uuid4()

    with pytest.raises(ValidationError):
        cart.add_product(
            product,
            modifiers=((modifier, 1),),
        )


def test_cart_change_quantity(cart, product):
    item = cart.add_product(product)

    updated = cart.change_quantity(item.id, 3)

    assert updated.quantity == 3
    assert cart.subtotal.amount == Decimal("66000.00")


def test_cart_invalid_quantity_update(cart, product):
    item = cart.add_product(product)

    with pytest.raises(ValidationError):
        cart.change_quantity(item.id, -1)

    assert cart.total_quantity == 1


def test_cart_remove_item(cart, product):
    item = cart.add_product(product)

    cart.remove_item(item.id)

    assert cart.is_empty


def test_cart_item_not_found(cart):
    with pytest.raises(NotFoundError):
        cart.get_item(uuid4())


def test_cart_clear(cart, product):
    cart.add_product(product)
    cart.clear()

    assert cart.is_empty


def test_cart_multiple_products(cart, product):
    cart.add_product(product, quantity=2)
    cart.add_product(product, quantity=1)

    assert len(cart.items) == 2
    assert cart.total_quantity == 3


def test_cart_delivery_total(cart, product):
    cart.add_product(product)

    total = cart.calculate_total(
        delivery_fee=Money(Decimal(5000)),
    )

    assert total.amount == Decimal("27000.00")


def test_cart_discount(cart, product):
    cart.add_product(product)

    total = cart.calculate_total(
        discount=Money(Decimal(2000)),
    )

    assert total.amount == Decimal("20000.00")


def test_cart_invalid_discount(cart, product):
    cart.add_product(product)

    with pytest.raises(ValidationError):
        cart.calculate_total(
            discount=Money(Decimal(30000)),
        )


def test_cart_checkout_empty(cart):
    with pytest.raises(ConflictError):
        cart.ensure_checkout_allowed()


def test_cart_conversion(cart, product):
    cart.add_product(product)
    cart.mark_converted()

    assert cart.status == CartStatus.CONVERTED


def test_cart_converted_cannot_modify(cart, product):
    cart.add_product(product)
    cart.mark_converted()

    with pytest.raises(ConflictError):
        cart.add_product(product)


def test_cart_cancel(cart):
    cart.cancel()

    assert cart.status == CartStatus.CANCELLED


def test_cart_abandon(cart):
    cart.abandon()

    assert cart.status == CartStatus.ABANDONED


def test_cart_expiration(cart):
    cart.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    assert cart.is_expired()

    cart.expire()

    assert cart.status == CartStatus.EXPIRED


def test_cart_expired_cannot_modify(cart, product):
    cart.expires_at = datetime.now(UTC) - timedelta(minutes=1)

    with pytest.raises(ConflictError):
        cart.add_product(product)


def test_cart_item_immutable(cart, product):
    item = cart.add_product(product)

    with pytest.raises(FrozenInstanceError):
        item.quantity = 5


def test_cart_price_snapshot(cart, product):
    item = cart.add_product(product)

    product.change_price(Money(Decimal(25000)))

    assert item.unit_price.amount == Decimal("22000.00")
