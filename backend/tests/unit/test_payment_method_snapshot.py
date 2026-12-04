from dataclasses import FrozenInstanceError
from uuid import uuid4

import pytest

from app.domain.entities.payment import Payment, PaymentMethod
from app.domain.enums.payment_status import PaymentStatus
from app.domain.exceptions import ValidationError
from app.domain.value_objects import Money
from app.mappers.payment_mapper import PaymentMapper


@pytest.fixture
def method():
    return PaymentMethod(
        id=uuid4(),
        restaurant_id=uuid4(),
        code="nequi",
        name="Nequi",
        instructions="Transferir al numero 3000000001",
        requires_reference=False,
        requires_receipt=True,
    )


@pytest.fixture
def payment(method):
    return Payment.create(
        restaurant_id=method.restaurant_id,
        order_id=uuid4(),
        method=method,
        amount=Money("35000"),
        idempotency_key=str(uuid4()),
    )


def test_snapshot_created(payment, method):
    snapshot = payment.payment_method_snapshot

    assert snapshot is not None
    assert snapshot.code == method.code
    assert snapshot.instructions == method.instructions
    assert snapshot.requires_receipt is True


def test_snapshot_is_immutable(payment):
    with pytest.raises(FrozenInstanceError):
        payment.payment_method_snapshot.instructions = "Otro numero"


def test_old_payment_preserves_original_number(payment, method):
    method.instructions = "Transferir al numero 3000000002"

    assert payment.payment_method_snapshot.instructions == (
        "Transferir al numero 3000000001"
    )


def test_new_payment_uses_updated_number(payment, method):
    method.instructions = "Transferir al numero 3000000002"

    new_payment = Payment.create(
        restaurant_id=method.restaurant_id,
        order_id=uuid4(),
        method=method,
        amount=Money("35000"),
        idempotency_key=str(uuid4()),
    )

    assert new_payment.payment_method_snapshot.instructions == (
        "Transferir al numero 3000000002"
    )

    assert payment.payment_method_snapshot.instructions == (
        "Transferir al numero 3000000001"
    )


def test_confirmation_preserves_original_requirements(payment, method):
    method.requires_reference = True

    payment.confirm(
        method=method,
        confirmed_by_user_id=uuid4(),
        receipt_reference="comprobante-001",
    )

    assert payment.status == PaymentStatus.CONFIRMED


def test_original_receipt_remains_required(payment, method):
    method.requires_receipt = False

    with pytest.raises(ValidationError):
        payment.confirm(
            method=method,
            confirmed_by_user_id=uuid4(),
        )

    assert payment.status == PaymentStatus.PENDING


def test_snapshot_mapper_roundtrip(payment):
    mapper = PaymentMapper()

    persisted = mapper.to_model(payment)

    restored = mapper.to_domain(
        persisted.payment,
        refunds=persisted.refunds,
    )

    assert restored.payment_method_snapshot == (payment.payment_method_snapshot)


def test_mapper_rejects_snapshot_replacement(payment):
    mapper = PaymentMapper()
    persisted = mapper.to_model(payment)

    payment.payment_method_snapshot = None

    with pytest.raises(ValidationError):
        mapper.update_model(payment, persisted.payment)
