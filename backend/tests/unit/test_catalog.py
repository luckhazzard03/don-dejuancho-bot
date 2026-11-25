from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities import (
    Category,
    Modifier,
    ModifierGroup,
    Product,
    Restaurant,
)
from app.domain.exceptions import ConflictError, ValidationError
from app.domain.value_objects import Money


@pytest.fixture
def restaurant():
    return Restaurant(
        id=uuid4(),
        name="Don Dejuancho",
        slug="don-dejuancho",
    )


@pytest.fixture
def category(restaurant):
    return Category(
        id=uuid4(),
        restaurant_id=restaurant.id,
        name="Hamburguesas",
    )


@pytest.fixture
def product(restaurant, category):
    return Product(
        id=uuid4(),
        restaurant_id=restaurant.id,
        category_id=category.id,
        name="Hamburguesa especial",
        price=Money(Decimal(22000)),
    )


@pytest.fixture
def modifier_group(restaurant):
    return ModifierGroup(
        id=uuid4(),
        restaurant_id=restaurant.id,
        name="Adicionales",
        min_select=0,
        max_select=2,
    )


@pytest.fixture
def modifier(restaurant, modifier_group):
    return Modifier(
        id=uuid4(),
        restaurant_id=restaurant.id,
        group_id=modifier_group.id,
        name="Tocineta",
        extra_price=Money(Decimal(4000)),
    )


def test_restaurant_active(restaurant):
    assert restaurant.can_operate()


def test_restaurant_deactivation(restaurant):
    restaurant.deactivate()

    assert not restaurant.can_operate()

    with pytest.raises(ConflictError):
        restaurant.ensure_active()


def test_restaurant_activation(restaurant):
    restaurant.deactivate()
    restaurant.activate()

    assert restaurant.can_operate()


def test_category_visible(category):
    assert category.is_visible()


def test_category_deactivation(category):
    category.deactivate()

    assert not category.is_visible()


def test_category_rename(category):
    category.rename("Perros calientes")

    assert category.name == "Perros calientes"


def test_category_invalid_name(category):
    with pytest.raises(ValidationError):
        category.rename("")


def test_category_invalid_sort_order(category):
    with pytest.raises(ValidationError):
        category.change_sort_order(-1)


def test_product_unverified_price(product):
    assert not product.is_sellable


def test_product_verified_price(product):
    product.verify_price()

    assert product.is_sellable


def test_product_unavailable(product):
    product.verify_price()
    product.mark_unavailable()

    assert not product.is_sellable


def test_product_deactivated(product):
    product.verify_price()
    product.deactivate()

    assert not product.is_sellable


def test_product_price_change(product):
    product.verify_price()
    product.change_price(Money(Decimal(25000)))

    assert not product.price_verified
    assert not product.is_sellable


def test_product_same_price(product):
    product.verify_price()
    product.change_price(Money(Decimal(22000)))

    assert product.price_verified


def test_product_zero_price(product):
    product.change_price(Money.zero())

    with pytest.raises(ValidationError):
        product.verify_price()


def test_product_total(product):
    product.verify_price()

    total = product.calculate_total(3)

    assert total.amount == Decimal("66000.00")


def test_product_invalid_quantity(product):
    product.verify_price()

    with pytest.raises(ValidationError):
        product.calculate_total(0)


def test_product_sale_blocked(product):
    with pytest.raises(ConflictError):
        product.calculate_total(1)


def test_modifier_selectable(modifier):
    assert modifier.is_selectable


def test_modifier_unavailable(modifier):
    modifier.mark_unavailable()

    with pytest.raises(ConflictError):
        modifier.ensure_selectable()


def test_modifier_total(modifier):
    total = modifier.calculate_total(2)

    assert total.amount == Decimal("8000.00")


def test_modifier_group_valid_selection(modifier_group):
    modifier_group.validate_selection(2)


def test_modifier_group_invalid_selection(modifier_group):
    with pytest.raises(ValidationError):
        modifier_group.validate_selection(3)


def test_modifier_group_required(modifier_group):
    modifier_group.change_limits(1, 2)

    assert modifier_group.is_required

    with pytest.raises(ValidationError):
        modifier_group.validate_selection(0)


def test_modifier_group_invalid_limits(modifier_group):
    with pytest.raises(ValidationError):
        modifier_group.change_limits(3, 1)


def test_modifier_group_inactive(modifier_group):
    modifier_group.deactivate()

    with pytest.raises(ConflictError):
        modifier_group.validate_selection(1)
