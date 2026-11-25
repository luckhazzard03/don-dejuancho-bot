from uuid import uuid4

import pytest

from app.domain.entities import Customer, CustomerAddress
from app.domain.exceptions import ConflictError, ValidationError
from app.domain.value_objects import Address, PhoneNumber


@pytest.fixture
def customer():
    return Customer(
        id=uuid4(),
        restaurant_id=uuid4(),
        phone=PhoneNumber("3001234567"),
    )


@pytest.fixture
def customer_address(customer):
    return CustomerAddress(
        id=uuid4(),
        restaurant_id=customer.restaurant_id,
        customer_id=customer.id,
        address=Address(
            address="Calle 10 # 20-30",
            neighborhood="Barrio de prueba",
        ),
        label="Casa",
    )


def test_customer_registration(customer):
    assert customer.active
    assert customer.phone.value == "+573001234567"
    assert customer.full_name is None


def test_customer_without_name(customer):
    assert not customer.has_name
    assert not customer.can_place_order


def test_customer_change_name(customer):
    customer.change_name("  Cliente   Prueba  ")

    assert customer.full_name == "Cliente Prueba"
    assert customer.has_name
    assert customer.can_place_order


def test_customer_invalid_name(customer):
    with pytest.raises(ValidationError):
        customer.change_name("")


def test_customer_email(customer):
    customer.change_email("CLIENTE@example.com")

    assert customer.email == "cliente@example.com"


def test_customer_invalid_email(customer):
    with pytest.raises(ValidationError):
        customer.change_email("correo-invalido")


def test_customer_remove_email(customer):
    customer.change_email("cliente@example.com")
    customer.change_email(None)

    assert customer.email is None


def test_customer_deactivation(customer):
    customer.change_name("Cliente Prueba")
    customer.deactivate()

    assert not customer.can_place_order

    with pytest.raises(ConflictError):
        customer.ensure_active()


def test_customer_activation(customer):
    customer.deactivate()
    customer.activate()

    assert customer.active


def test_address_creation(customer_address):
    assert customer_address.active
    assert customer_address.label == "Casa"


def test_address_set_default(customer_address):
    customer_address.set_default()

    assert customer_address.is_default


def test_address_unset_default(customer_address):
    customer_address.set_default()
    customer_address.unset_default()

    assert not customer_address.is_default


def test_address_deactivation(customer_address):
    customer_address.set_default()
    customer_address.deactivate()

    assert not customer_address.active
    assert not customer_address.is_default


def test_inactive_address_default(customer_address):
    customer_address.deactivate()

    with pytest.raises(ConflictError):
        customer_address.set_default()


def test_address_activation(customer_address):
    customer_address.deactivate()
    customer_address.activate()

    assert customer_address.active


def test_address_change_label(customer_address):
    customer_address.change_label("Trabajo")

    assert customer_address.label == "Trabajo"


def test_address_invalid_label(customer_address):
    with pytest.raises(ValidationError):
        customer_address.change_label("")


def test_address_change(customer_address):
    new_address = Address(
        address="Carrera 20 # 30-40",
        neighborhood="Barrio de prueba",
    )

    customer_address.change_address(new_address)

    assert customer_address.address == new_address


def test_address_ownership(customer, customer_address):
    assert customer_address.belongs_to(customer)


def test_address_wrong_customer(customer_address):
    another_customer = Customer(
        id=uuid4(),
        restaurant_id=customer_address.restaurant_id,
        phone=PhoneNumber("3011234567"),
    )

    assert not customer_address.belongs_to(another_customer)
