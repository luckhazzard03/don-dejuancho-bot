from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.chatbot.cart_fingerprint import CartFingerprint
from app.chatbot.factory import ChatbotFactory
from app.chatbot.strategies.order_strategy import OrderStrategy
from app.chatbot.transactional_engine import (
    TransactionalChatbotEngine,
)
from app.domain.value_objects import Money


@pytest.fixture
def cart():
    item = SimpleNamespace(
        id=uuid4(),
        product_id=uuid4(),
        product_name="Hamburguesa",
        quantity=1,
        unit_price=Money(Decimal(15000)),
        notes=None,
        modifiers=[],
    )

    return SimpleNamespace(
        id=uuid4(),
        restaurant_id=uuid4(),
        customer_id=uuid4(),
        subtotal=Money(Decimal(15000)),
        notes=None,
        items=[item],
    )


def test_fingerprint_is_deterministic(cart):
    assert CartFingerprint.calculate(cart) == (CartFingerprint.calculate(cart))


def test_fingerprint_has_sha256_length(cart):
    assert len(CartFingerprint.calculate(cart)) == 64


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("quantity", 2),
        ("product_name", "Perro caliente"),
        ("product_id", uuid4()),
        ("unit_price", Money(Decimal(18000))),
        ("notes", "Sin cebolla"),
    ],
)
def test_fingerprint_detects_item_changes(cart, field, value):
    original = CartFingerprint.calculate(cart)

    setattr(cart.items[0], field, value)

    assert CartFingerprint.calculate(cart) != original


def test_fingerprint_detects_cart_change(cart):
    original = CartFingerprint.calculate(cart)

    cart.id = uuid4()

    assert CartFingerprint.calculate(cart) != original


def test_fingerprint_detects_removed_product(cart):
    original = CartFingerprint.calculate(cart)

    cart.items.clear()

    assert CartFingerprint.calculate(cart) != original


def test_fingerprint_detects_added_modifier(cart):
    original = CartFingerprint.calculate(cart)

    cart.items[0].modifiers.append(
        SimpleNamespace(
            modifier_id=uuid4(),
            name="Queso",
            quantity=1,
            unit_price=Money(Decimal(3000)),
        )
    )

    assert CartFingerprint.calculate(cart) != original


def test_fingerprint_detects_cart_notes(cart):
    original = CartFingerprint.calculate(cart)

    cart.notes = "Empacar por separado"

    assert CartFingerprint.calculate(cart) != original


def test_factory_creates_transactional_engine():
    uow = MagicMock()

    engine = ChatbotFactory.create(uow)

    assert isinstance(engine, TransactionalChatbotEngine)
    assert isinstance(engine._strategy, OrderStrategy)

    uow.commit.assert_not_called()
