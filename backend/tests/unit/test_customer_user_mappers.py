from dataclasses import replace
from uuid import uuid4

import pytest

from app.domain.entities.customer import Customer, CustomerAddress
from app.domain.entities.user import User
from app.domain.enums.user_role import UserRole
from app.domain.exceptions.validation import ValidationError
from app.domain.value_objects.address import Address
from app.domain.value_objects.phone_number import PhoneNumber
from app.mappers import (
    BaseMapper,
    CustomerAddressMapper,
    CustomerMapper,
    UserMapper,
)


@pytest.fixture
def customer():
    return Customer(
        id=uuid4(),
        restaurant_id=uuid4(),
        phone=PhoneNumber("+573001234567"),
        full_name="Cliente de prueba",
        email="cliente@example.com",
    )


@pytest.fixture
def address(customer):
    return CustomerAddress(
        id=uuid4(),
        restaurant_id=customer.restaurant_id,
        customer_id=customer.id,
        address=Address(
            address="Calle 10 # 20-30",
            neighborhood="Santa Librada",
            city="Bogotá",
            instructions="Casa de dos pisos",
        ),
        label="Casa",
        is_default=True,
    )


@pytest.fixture
def roles():
    return {
        10: UserRole.OWNER,
        20: UserRole.ADMIN,
        30: UserRole.CASHIER,
        40: UserRole.KITCHEN,
        50: UserRole.DISPATCHER,
        60: UserRole.SUPERADMIN,
    }


@pytest.fixture
def user(customer):
    return User(
        id=uuid4(),
        restaurant_id=customer.restaurant_id,
        role=UserRole.CASHIER,
        full_name="Empleado de prueba",
        email="empleado@example.com",
        password_hash="test-password-hash",
        phone=PhoneNumber("+573009876543"),
        whatsapp_authorized=True,
    )


@pytest.fixture
def customer_mapper():
    return CustomerMapper()


@pytest.fixture
def address_mapper():
    return CustomerAddressMapper()


@pytest.fixture
def user_mapper(roles):
    return UserMapper(roles)


MAPPER_CASES = [
    ("customer_mapper", "customer"),
    ("address_mapper", "address"),
    ("user_mapper", "user"),
]


@pytest.mark.parametrize(
    ("mapper_name", "entity_name"),
    MAPPER_CASES,
)
def test_mapper_contract(mapper_name, entity_name, request):
    mapper = request.getfixturevalue(mapper_name)
    entity = request.getfixturevalue(entity_name)

    assert isinstance(mapper, BaseMapper)
    assert mapper.to_model(entity).id == entity.id


@pytest.mark.parametrize(
    ("mapper_name", "entity_name"),
    MAPPER_CASES,
)
def test_round_trip(mapper_name, entity_name, request):
    mapper = request.getfixturevalue(mapper_name)
    entity = request.getfixturevalue(entity_name)

    restored = mapper.to_domain(mapper.to_model(entity))

    assert restored == entity
    assert restored is not entity


@pytest.mark.parametrize(
    ("mapper_name", "entity_name"),
    MAPPER_CASES,
)
def test_rejects_different_id(
    mapper_name,
    entity_name,
    request,
):
    mapper = request.getfixturevalue(mapper_name)
    entity = request.getfixturevalue(entity_name)
    model = mapper.to_model(entity)

    with pytest.raises(ValidationError):
        mapper.update_model(
            replace(entity, id=uuid4()),
            model,
        )


@pytest.mark.parametrize(
    ("mapper_name", "entity_name"),
    MAPPER_CASES,
)
def test_rejects_different_restaurant(
    mapper_name,
    entity_name,
    request,
):
    mapper = request.getfixturevalue(mapper_name)
    entity = request.getfixturevalue(entity_name)
    model = mapper.to_model(entity)

    with pytest.raises(ValidationError):
        mapper.update_model(
            replace(entity, restaurant_id=uuid4()),
            model,
        )


def test_customer_phone(customer_mapper, customer):
    model = customer_mapper.to_model(customer)

    assert model.phone == "+573001234567"
    assert customer_mapper.to_domain(model).phone == customer.phone


def test_customer_optional_fields(customer_mapper, customer):
    entity = replace(
        customer,
        full_name=None,
        email=None,
    )

    restored = customer_mapper.to_domain(customer_mapper.to_model(entity))

    assert restored.full_name is None
    assert restored.email is None


def test_customer_update(customer_mapper, customer):
    model = customer_mapper.to_model(customer)

    customer.change_name("Cliente actualizado")
    result = customer_mapper.update_model(customer, model)

    assert result is model
    assert result.full_name == "Cliente actualizado"


def test_customer_inactive(customer_mapper, customer):
    customer.deactivate()

    restored = customer_mapper.to_domain(customer_mapper.to_model(customer))

    assert not restored.active


def test_address_fields(address_mapper, address):
    model = address_mapper.to_model(address)

    assert model.address == "Calle 10 # 20-30"
    assert model.neighborhood == "Santa Librada"
    assert model.city == "Bogotá"
    assert model.instructions == "Casa de dos pisos"


def test_address_default(address_mapper, address):
    model = address_mapper.to_model(address)

    assert model.is_default
    assert address_mapper.to_domain(model).is_default


def test_address_rejects_different_customer(
    address_mapper,
    address,
):
    model = address_mapper.to_model(address)

    with pytest.raises(ValidationError):
        address_mapper.update_model(
            replace(address, customer_id=uuid4()),
            model,
        )


def test_address_deactivation(address_mapper, address):
    address.deactivate()

    restored = address_mapper.to_domain(address_mapper.to_model(address))

    assert not restored.active
    assert not restored.is_default


def test_address_optional_fields(address_mapper, address):
    entity = replace(
        address,
        label=None,
        address=replace(address.address, instructions=None),
    )

    restored = address_mapper.to_domain(address_mapper.to_model(entity))

    assert restored.label is None
    assert restored.address.instructions is None


def test_user_role_conversion(user_mapper, user):
    model = user_mapper.to_model(user)

    assert model.role_id == 30
    assert user_mapper.to_domain(model).role == UserRole.CASHIER


@pytest.mark.parametrize("role", list(UserRole))
def test_all_user_roles(user_mapper, user, role):
    entity = replace(user, role=role)

    restored = user_mapper.to_domain(user_mapper.to_model(entity))

    assert restored.role == role


def test_unknown_role_id(user_mapper, user):
    model = user_mapper.to_model(user)
    model.role_id = 999

    with pytest.raises(ValidationError):
        user_mapper.to_domain(model)


def test_missing_role_configuration(user):
    mapper = UserMapper({10: UserRole.OWNER})

    with pytest.raises(ValidationError):
        mapper.to_model(user)


def test_duplicate_role_configuration():
    with pytest.raises(ValidationError):
        UserMapper(
            {
                10: UserRole.ADMIN,
                20: UserRole.ADMIN,
            }
        )


def test_role_configuration_is_copied(roles, user):
    mapper = UserMapper(roles)
    roles.clear()

    assert mapper.to_model(user).role_id == 30


def test_user_without_phone(user_mapper, user):
    entity = replace(
        user,
        phone=None,
        whatsapp_authorized=False,
    )

    restored = user_mapper.to_domain(user_mapper.to_model(entity))

    assert restored.phone is None
    assert not restored.can_use_whatsapp()


def test_user_password_hash_preserved(user_mapper, user):
    model = user_mapper.to_model(user)
    restored = user_mapper.to_domain(model)

    assert restored.password_hash == user.password_hash
    assert user.password_hash not in repr(restored)


def test_user_whatsapp_authorization(user_mapper, user):
    restored = user_mapper.to_domain(user_mapper.to_model(user))

    assert restored.can_use_whatsapp()


def test_user_deactivation(user_mapper, user):
    user.deactivate()

    restored = user_mapper.to_domain(user_mapper.to_model(user))

    assert not restored.active
    assert not restored.whatsapp_authorized


def test_user_role_update(user_mapper, user):
    model = user_mapper.to_model(user)
    entity = replace(user, role=UserRole.KITCHEN)

    result = user_mapper.update_model(entity, model)

    assert result is model
    assert result.role_id == 40
    assert user_mapper.to_domain(result).role == UserRole.KITCHEN


def test_invalid_role_does_not_modify_model(user):
    mapper = UserMapper({30: UserRole.CASHIER})
    model = mapper.to_model(user)

    entity = replace(
        user,
        role=UserRole.ADMIN,
        full_name="Nombre actualizado",
    )

    with pytest.raises(ValidationError):
        mapper.update_model(entity, model)

    assert model.role_id == 30
    assert model.full_name == user.full_name
