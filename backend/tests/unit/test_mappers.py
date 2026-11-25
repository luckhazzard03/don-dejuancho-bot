import inspect
from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.category import Category
from app.domain.entities.modifier import Modifier, ModifierGroup
from app.domain.entities.product import Product
from app.domain.entities.restaurant import Restaurant
from app.domain.exceptions.validation import ValidationError
from app.domain.value_objects.money import Money
from app.domain.value_objects.phone_number import PhoneNumber
from app.mappers import (
    BaseMapper,
    CategoryMapper,
    ModifierGroupMapper,
    ModifierMapper,
    ProductMapper,
    RestaurantMapper,
)


@pytest.fixture
def restaurant():
    return Restaurant(
        id=uuid4(),
        name="Don Dejuancho",
        slug="don-dejuancho",
        phone=PhoneNumber("+573001234567"),
    )


@pytest.fixture
def category(restaurant):
    return Category(
        id=uuid4(),
        restaurant_id=restaurant.id,
        name="Hamburguesas",
        description="Hamburguesas artesanales",
        sort_order=1,
    )


@pytest.fixture
def product(category):
    return Product(
        id=uuid4(),
        restaurant_id=category.restaurant_id,
        category_id=category.id,
        name="Hamburguesa especial",
        price=Money(Decimal("18000.50")),
        description="Hamburguesa de prueba",
        image_url="https://example.com/product.jpg",
        price_verified=True,
    )


@pytest.fixture
def modifier_group(restaurant):
    return ModifierGroup(
        id=uuid4(),
        restaurant_id=restaurant.id,
        name="Adicionales",
        min_select=0,
        max_select=3,
    )


@pytest.fixture
def modifier(modifier_group):
    return Modifier(
        id=uuid4(),
        restaurant_id=modifier_group.restaurant_id,
        group_id=modifier_group.id,
        name="Tocineta",
        extra_price=Money(Decimal("3500.25")),
    )


MAPPER_CASES = [
    (RestaurantMapper, "restaurant"),
    (CategoryMapper, "category"),
    (ProductMapper, "product"),
    (ModifierGroupMapper, "modifier_group"),
    (ModifierMapper, "modifier"),
]

SCOPED_MAPPER_CASES = MAPPER_CASES[1:]


def test_base_mapper_is_abstract():
    assert inspect.isabstract(BaseMapper)


def test_base_mapper_cannot_be_instantiated():
    with pytest.raises(TypeError):
        BaseMapper()


@pytest.mark.parametrize(
    ("mapper_class", "fixture_name"),
    MAPPER_CASES,
)
def test_mapper_implements_contract(
    mapper_class,
    fixture_name,
    request,
):
    entity = request.getfixturevalue(fixture_name)
    mapper = mapper_class()

    assert isinstance(mapper, BaseMapper)
    assert mapper.to_model(entity).id == entity.id


@pytest.mark.parametrize(
    ("mapper_class", "fixture_name"),
    MAPPER_CASES,
)
def test_round_trip(mapper_class, fixture_name, request):
    entity = request.getfixturevalue(fixture_name)
    mapper = mapper_class()

    model = mapper.to_model(entity)
    restored = mapper.to_domain(model)

    assert restored == entity
    assert restored is not entity


@pytest.mark.parametrize(
    ("mapper_class", "fixture_name"),
    MAPPER_CASES,
)
def test_update_preserves_identity(
    mapper_class,
    fixture_name,
    request,
):
    entity = request.getfixturevalue(fixture_name)
    mapper = mapper_class()
    model = mapper.to_model(entity)

    updated = replace(entity, name="Nombre actualizado")
    result = mapper.update_model(updated, model)

    assert result is model
    assert result.id == entity.id
    assert result.name == "Nombre actualizado"


@pytest.mark.parametrize(
    ("mapper_class", "fixture_name"),
    MAPPER_CASES,
)
def test_rejects_different_entity_id(
    mapper_class,
    fixture_name,
    request,
):
    entity = request.getfixturevalue(fixture_name)
    mapper = mapper_class()
    model = mapper.to_model(entity)

    different = replace(entity, id=uuid4())

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


@pytest.mark.parametrize(
    ("mapper_class", "fixture_name"),
    SCOPED_MAPPER_CASES,
)
def test_rejects_different_restaurant(
    mapper_class,
    fixture_name,
    request,
):
    entity = request.getfixturevalue(fixture_name)
    mapper = mapper_class()
    model = mapper.to_model(entity)

    different = replace(entity, restaurant_id=uuid4())

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


@pytest.mark.parametrize(
    ("mapper_class", "fixture_name"),
    MAPPER_CASES,
)
def test_inactive_state_is_preserved(
    mapper_class,
    fixture_name,
    request,
):
    entity = request.getfixturevalue(fixture_name)
    mapper = mapper_class()

    inactive = replace(entity, active=False)
    restored = mapper.to_domain(mapper.to_model(inactive))

    assert not restored.active


def test_restaurant_phone_conversion(restaurant):
    mapper = RestaurantMapper()
    model = mapper.to_model(restaurant)

    assert model.phone == "+573001234567"
    assert mapper.to_domain(model).phone == restaurant.phone


def test_restaurant_without_phone(restaurant):
    mapper = RestaurantMapper()
    entity = replace(restaurant, phone=None)

    model = mapper.to_model(entity)

    assert model.phone is None
    assert mapper.to_domain(model).phone is None


def test_restaurant_preserves_unmapped_fields(restaurant):
    mapper = RestaurantMapper()
    model = mapper.to_model(restaurant)

    model.nit = "900123456"
    model.email = "restaurant@example.com"
    model.address = "Direccion de prueba"

    mapper.update_model(restaurant, model)

    assert model.nit == "900123456"
    assert model.email == "restaurant@example.com"
    assert model.address == "Direccion de prueba"


def test_category_sort_order(category):
    mapper = CategoryMapper()
    model = mapper.to_model(category)

    assert model.sort_order == category.sort_order


def test_product_decimal_precision(product):
    mapper = ProductMapper()
    model = mapper.to_model(product)

    assert isinstance(model.price, Decimal)
    assert model.price == Decimal("18000.50")
    assert mapper.to_domain(model).price == product.price


def test_product_total_after_conversion(product):
    mapper = ProductMapper()
    restored = mapper.to_domain(mapper.to_model(product))

    assert restored.calculate_total(2).amount == Decimal("36001.00")


def test_product_unavailable(product):
    mapper = ProductMapper()
    entity = replace(product, available=False)

    restored = mapper.to_domain(mapper.to_model(entity))

    assert not restored.available
    assert not restored.is_sellable


def test_product_unverified_price(product):
    mapper = ProductMapper()
    entity = replace(product, price_verified=False)

    restored = mapper.to_domain(mapper.to_model(entity))

    assert not restored.price_verified
    assert not restored.is_sellable


def test_product_optional_fields(product):
    mapper = ProductMapper()

    entity = replace(
        product,
        description=None,
        image_url=None,
    )

    restored = mapper.to_domain(mapper.to_model(entity))

    assert restored.description is None
    assert restored.image_url is None


def test_modifier_decimal_precision(modifier):
    mapper = ModifierMapper()
    model = mapper.to_model(modifier)

    assert isinstance(model.extra_price, Decimal)
    assert model.extra_price == Decimal("3500.25")
    assert mapper.to_domain(model).extra_price == modifier.extra_price


def test_modifier_unavailable(modifier):
    mapper = ModifierMapper()
    entity = replace(modifier, available=False)

    restored = mapper.to_domain(mapper.to_model(entity))

    assert not restored.available
    assert not restored.is_selectable


def test_modifier_group_selection_limits(modifier_group):
    mapper = ModifierGroupMapper()

    entity = replace(
        modifier_group,
        min_select=1,
        max_select=4,
    )

    restored = mapper.to_domain(mapper.to_model(entity))

    assert restored.min_select == 1
    assert restored.max_select == 4
    assert restored.is_required
