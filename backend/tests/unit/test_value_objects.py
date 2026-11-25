from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from app.domain.exceptions import ValidationError
from app.domain.value_objects import Address, Money, PhoneNumber


def test_money_addition():
    first = Money(Decimal(22000))
    second = Money(Decimal(4000))

    assert (first + second).amount == Decimal("26000.00")


def test_money_subtraction():
    first = Money(Decimal(50000))
    second = Money(Decimal(36000))

    assert (first - second).amount == Decimal("14000.00")


def test_money_multiplication():
    money = Money(Decimal(26000))

    assert (money * 2).amount == Decimal("52000.00")


def test_money_order_total():
    product = Money(Decimal(22000))
    modifier = Money(Decimal(4000))
    delivery = Money(Decimal(5000))

    total = (product + modifier) * 2 + delivery

    assert total.amount == Decimal("57000.00")


def test_money_zero():
    assert Money.zero().is_zero()


def test_money_rounding():
    money = Money(Decimal("100.125"))

    assert money.amount == Decimal("100.13")


@pytest.mark.parametrize(
    "value",
    ["-100", "NaN", "Infinity", "abc", "1000000000000"],
)
def test_money_invalid_amount(value):
    with pytest.raises(ValidationError):
        Money(value)


def test_money_invalid_currency():
    with pytest.raises(ValidationError):
        Money(Decimal(100), "USD")


def test_money_negative_result():
    with pytest.raises(ValidationError):
        Money(Decimal(100)) - Money(Decimal(200))


def test_money_invalid_quantity():
    with pytest.raises(ValidationError):
        Money(Decimal(100)) * -1


def test_money_immutable():
    money = Money(Decimal(100))

    with pytest.raises(FrozenInstanceError):
        money.amount = Decimal(200)


@pytest.mark.parametrize(
    "value",
    [
        "3001234567",
        "573001234567",
        "+57 300 123 4567",
        "00573001234567",
    ],
)
def test_phone_normalization(value):
    phone = PhoneNumber(value)

    assert phone.value == "+573001234567"


def test_phone_whatsapp():
    phone = PhoneNumber.from_whatsapp("573001234567")

    assert phone.whatsapp_id == "573001234567"


def test_phone_masked():
    phone = PhoneNumber("3001234567")

    assert phone.masked() == "***4567"


@pytest.mark.parametrize(
    "value",
    ["123", "abc", "", "+0000000000"],
)
def test_phone_invalid(value):
    with pytest.raises(ValidationError):
        PhoneNumber(value)


def test_address_valid():
    address = Address(
        address="Calle 10 # 20-30",
        neighborhood="Barrio de prueba",
        city="Bogotá",
    )

    assert address.full_address == ("Calle 10 # 20-30, Barrio de prueba, Bogotá")


def test_address_normalization():
    address = Address(
        address="  Calle   10 # 20-30  ",
        neighborhood="  Barrio de prueba  ",
    )

    assert address.address == "Calle 10 # 20-30"
    assert address.neighborhood == "Barrio de prueba"


def test_address_invalid():
    with pytest.raises(ValidationError):
        Address(
            address="",
            neighborhood="Barrio de prueba",
        )


def test_address_immutable():
    address = Address(
        address="Calle 10 # 20-30",
        neighborhood="Barrio de prueba",
    )

    with pytest.raises(FrozenInstanceError):
        address.city = "Medellín"
