from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.domain.entities.customer import Customer
from app.domain.entities.modifier import Modifier, ModifierGroup
from app.domain.entities.user import User
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import (
    AuthenticationError,
    NotFoundError,
    ValidationError,
)
from app.domain.value_objects import Address, Money, PhoneNumber
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.customer_service import CustomerService
from app.services.modifier_service import ModifierService


@pytest.fixture
def restaurant_id():
    return uuid4()


@pytest.fixture
def uow():
    instance = MagicMock()
    instance.__enter__.return_value = instance
    instance.__exit__.return_value = None
    instance.restaurants.get_by_id.return_value.active = True
    return instance


@pytest.fixture
def customer(restaurant_id):
    return Customer(
        id=uuid4(),
        restaurant_id=restaurant_id,
        phone=PhoneNumber("3001234567"),
        full_name="Cliente Prueba",
    )


@pytest.fixture
def user(restaurant_id):
    return User(
        id=uuid4(),
        restaurant_id=restaurant_id,
        role=UserRole.ADMIN,
        full_name="Administrador",
        email="admin@example.com",
        password_hash="test-hash",
    )


def test_list_categories(uow, restaurant_id):
    uow.categories.list_by_restaurant.return_value = []

    assert CatalogService(uow).list_categories(restaurant_id) == []

    uow.commit.assert_not_called()


def test_restaurant_not_found(uow, restaurant_id):
    uow.restaurants.get_by_id.return_value = None

    with pytest.raises(NotFoundError):
        CatalogService(uow).list_categories(restaurant_id)


def test_product_not_found(uow, restaurant_id):
    uow.products.get_by_id.return_value = None

    with pytest.raises(NotFoundError):
        CatalogService(uow).get_product(restaurant_id, uuid4())


def test_create_category(uow, restaurant_id):
    uow.categories.exists_by_name.return_value = False

    category = CatalogService(uow).create_category(restaurant_id, "Hamburguesas")

    assert category.name == "Hamburguesas"
    uow.categories.add.assert_called_once_with(category)
    uow.commit.assert_called_once()


def test_create_product(uow, restaurant_id):
    product = CatalogService(uow).create_product(
        restaurant_id,
        uuid4(),
        "Hamburguesa",
        Money(15000),
    )

    assert not product.price_verified
    uow.products.add.assert_called_once_with(product)
    uow.commit.assert_called_once()


def test_create_customer(uow, restaurant_id):
    uow.customers.get_by_phone.return_value = None

    result = CustomerService(uow).get_or_create(
        restaurant_id,
        "3001234567",
        "Cliente Nuevo",
    )

    assert result.full_name == "Cliente Nuevo"
    uow.customers.add.assert_called_once_with(result)
    uow.commit.assert_called_once()


def test_existing_customer(uow, restaurant_id, customer):
    uow.customers.get_by_phone.return_value = customer

    result = CustomerService(uow).get_or_create(restaurant_id, "3001234567")

    assert result is customer
    uow.customers.add.assert_not_called()
    uow.commit.assert_not_called()


def test_update_customer_name(uow, restaurant_id, customer):
    uow.customers.get_by_id.return_value = customer

    result = CustomerService(uow).update_name(
        restaurant_id,
        customer.id,
        "Nuevo Nombre",
    )

    assert result.full_name == "Nuevo Nombre"
    uow.commit.assert_called_once()


def test_update_customer_email(uow, restaurant_id, customer):
    uow.customers.get_by_id.return_value = customer

    result = CustomerService(uow).update_email(
        restaurant_id,
        customer.id,
        "CLIENTE@example.com",
    )

    assert result.email == "cliente@example.com"
    uow.commit.assert_called_once()


def test_add_default_address(uow, restaurant_id, customer):
    uow.customers.get_by_id.return_value = customer

    result = CustomerService(uow).add_address(
        restaurant_id,
        customer.id,
        Address(
            address="Calle 10 # 20-30",
            neighborhood="Centro",
        ),
        label="Casa",
        is_default=True,
    )

    assert result.is_default

    uow.customers.clear_default_addresses.assert_called_once_with(
        restaurant_id, customer.id
    )

    uow.customers.add_address.assert_called_once_with(result)
    uow.commit.assert_called_once()


def test_create_modifier_group(uow, restaurant_id):
    group = ModifierService(uow).create_group(
        restaurant_id,
        "Adicionales",
        max_select=3,
    )

    assert group.max_select == 3
    uow.modifiers.add_group.assert_called_once_with(group)
    uow.commit.assert_called_once()


def test_valid_modifier_selection(uow, restaurant_id):
    group = ModifierGroup(
        id=uuid4(),
        restaurant_id=restaurant_id,
        name="Adicionales",
        min_select=1,
        max_select=2,
    )

    modifier = Modifier(
        id=uuid4(),
        restaurant_id=restaurant_id,
        group_id=group.id,
        name="Queso",
        extra_price=Money(2000),
    )

    uow.modifiers.list_groups_by_product.return_value = [group]
    uow.modifiers.get_modifiers_by_ids.return_value = [modifier]

    result = ModifierService(uow).validate_selection(
        restaurant_id,
        uuid4(),
        ((modifier.id, 2),),
    )

    assert result == ((modifier, 2),)
    uow.commit.assert_not_called()


def test_invalid_modifier_quantity(uow, restaurant_id):
    uow.modifiers.list_groups_by_product.return_value = []

    with pytest.raises(ValidationError):
        ModifierService(uow).validate_selection(
            restaurant_id,
            uuid4(),
            ((uuid4(), 0),),
        )


def test_login_success(uow, restaurant_id, user):
    hasher = MagicMock()
    hasher.verify_password.return_value = True

    manager = MagicMock()
    manager.create_access_token.return_value = "test-token"
    manager.expires_in_seconds = 1800

    uow.users.get_by_email.return_value = user

    result = AuthService(uow, hasher, manager).login(
        restaurant_id,
        user.email,
        "password-test",
    )

    assert result.access_token == "test-token"
    assert result.user_id == user.id

    manager.create_access_token.assert_called_once_with(
        user.id, restaurant_id, user.role
    )


def test_login_invalid_password(uow, restaurant_id, user):
    hasher = MagicMock()
    hasher.verify_password.return_value = False

    manager = MagicMock()
    uow.users.get_by_email.return_value = user

    with pytest.raises(AuthenticationError):
        AuthService(uow, hasher, manager).login(
            restaurant_id,
            user.email,
            "incorrect-password",
        )

    manager.create_access_token.assert_not_called()


def test_login_inactive_user(uow, restaurant_id, user):
    user.deactivate()

    hasher = MagicMock()
    hasher.verify_password.return_value = True

    manager = MagicMock()
    uow.users.get_by_email.return_value = user

    with pytest.raises(AuthenticationError):
        AuthService(uow, hasher, manager).login(
            restaurant_id,
            user.email,
            "password-test",
        )

    manager.create_access_token.assert_not_called()


def test_validate_claims(uow, restaurant_id, user):
    claims = MagicMock()
    claims.restaurant_id = restaurant_id
    claims.user_id = user.id
    claims.role = user.role

    uow.users.get_by_id.return_value = user

    service = AuthService(uow, MagicMock(), MagicMock())

    assert service.validate_claims(claims) is user


def test_reject_changed_role(uow, restaurant_id, user):
    claims = MagicMock()
    claims.restaurant_id = restaurant_id
    claims.user_id = user.id
    claims.role = UserRole.OWNER

    uow.users.get_by_id.return_value = user

    with pytest.raises(AuthenticationError):
        AuthService(uow, MagicMock(), MagicMock()).validate_claims(claims)
