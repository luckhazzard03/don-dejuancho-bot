from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.payment import Payment, PaymentMethod
from app.domain.enums.payment_status import PaymentStatus
from app.domain.enums.refund_status import RefundStatus
from app.domain.exceptions import ValidationError
from app.domain.value_objects import Money
from app.mappers import (
    PaymentMapper,
    PaymentMethodMapper,
    PaymentPersistenceData,
    PaymentRefundMapper,
)


@pytest.fixture
def method():
    return PaymentMethod(
        id=uuid4(),
        restaurant_id=uuid4(),
        code="cash",
        name="Efectivo",
        description="Pago en efectivo",
        instructions="Pagar al recibir",
    )


@pytest.fixture
def payment(method):
    return Payment.create(
        restaurant_id=method.restaurant_id,
        order_id=uuid4(),
        method=method,
        amount=Money(Decimal("45000.00")),
        idempotency_key="payment-test-001",
    )


@pytest.fixture
def confirmed(payment, method):
    payment.confirm(
        method=method,
        confirmed_by_user_id=uuid4(),
        received_amount=Money(Decimal("50000.00")),
    )

    return payment


@pytest.fixture
def refunded(confirmed):
    refund = confirmed.request_refund(
        amount=Money(Decimal("10000.00")),
        reason="Producto no entregado",
        authorized_by_user_id=uuid4(),
        idempotency_key="refund-test-001",
    )

    confirmed.confirm_refund(
        refund.id,
        transaction_reference="REF-001",
    )

    return confirmed


@pytest.fixture
def mapper():
    return PaymentMapper()


def restore(mapper, persistence):
    return mapper.to_domain(
        persistence.payment,
        refunds=persistence.refunds,
    )


def test_method_round_trip(method):
    mapper = PaymentMethodMapper()

    assert mapper.to_domain(mapper.to_model(method)) == method


def test_method_identity(method):
    model = PaymentMethodMapper().to_model(method)

    assert model.id == method.id
    assert model.restaurant_id == method.restaurant_id


def test_method_deactivation(method):
    mapper = PaymentMethodMapper()
    model = mapper.to_model(method)

    method.deactivate()
    mapper.update_model(method, model)

    assert model.active is False


@pytest.mark.parametrize("field", ["id", "restaurant_id"])
def test_method_identity_protection(method, field):
    mapper = PaymentMethodMapper()
    model = mapper.to_model(method)

    different = replace(method, **{field: uuid4()})

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_method_requirements(method):
    method.requires_reference = True
    method.requires_receipt = True

    mapper = PaymentMethodMapper()
    restored = mapper.to_domain(mapper.to_model(method))

    assert restored.requires_reference
    assert restored.requires_receipt


def test_payment_persistence_type(mapper, payment):
    assert isinstance(
        mapper.to_model(payment),
        PaymentPersistenceData,
    )


def test_pending_payment_round_trip(mapper, payment):
    assert restore(mapper, mapper.to_model(payment)) == payment


def test_confirmed_payment_round_trip(mapper, confirmed):
    assert restore(mapper, mapper.to_model(confirmed)) == confirmed


def test_payment_identity(mapper, payment):
    model = mapper.to_model(payment).payment

    assert model.id == payment.id
    assert model.restaurant_id == payment.restaurant_id
    assert model.order_id == payment.order_id
    assert model.payment_method_id == payment.payment_method_id


def test_payment_currency(mapper, payment):
    assert mapper.to_model(payment).payment.currency == "COP"


def test_payment_amount(mapper, payment):
    model = mapper.to_model(payment).payment

    assert model.amount == Decimal("45000.00")


def test_cash_received(mapper, confirmed):
    model = mapper.to_model(confirmed).payment

    assert model.received_amount == Decimal("50000.00")


def test_cash_change(mapper, confirmed):
    model = mapper.to_model(confirmed).payment

    assert model.change_amount == Decimal("5000.00")


def test_confirmation_fields(mapper, confirmed):
    model = mapper.to_model(confirmed).payment

    assert model.confirmed_at == confirmed.confirmed_at
    assert model.confirmed_by_user_id == confirmed.confirmed_by_user_id
    assert model.status == PaymentStatus.CONFIRMED


def test_idempotency_key(mapper, payment):
    model = mapper.to_model(payment).payment

    assert model.idempotency_key == "payment-test-001"


def test_payment_confirmation_update(mapper, payment, method):
    model = mapper.to_model(payment).payment

    payment.confirm(
        method=method,
        confirmed_by_user_id=uuid4(),
        received_amount=Money(Decimal("50000.00")),
    )

    result = mapper.update_model(payment, model)

    assert result is model
    assert result.status == PaymentStatus.CONFIRMED
    assert result.change_amount == Decimal("5000.00")


def test_failed_payment(mapper, payment):
    model = mapper.to_model(payment).payment

    payment.fail("Transferencia rechazada")

    mapper.update_model(payment, model)

    assert model.status == PaymentStatus.FAILED
    assert model.failure_reason == "Transferencia rechazada"


def test_transfer_payment(mapper, method):
    method.code = "transfer"
    method.requires_reference = True
    method.requires_receipt = True

    payment = Payment.create(
        restaurant_id=method.restaurant_id,
        order_id=uuid4(),
        method=method,
        amount=Money(Decimal("45000.00")),
        idempotency_key="transfer-001",
    )

    payment.confirm(
        method=method,
        confirmed_by_user_id=uuid4(),
        transaction_reference="TX-001",
        receipt_reference="receipt-001",
    )

    restored = restore(mapper, mapper.to_model(payment))

    assert restored.transaction_reference == "TX-001"
    assert restored.receipt_reference == "receipt-001"
    assert restored.received_amount is None
    assert restored.change_amount.is_zero()


def test_partial_refund_round_trip(mapper, refunded):
    restored = restore(mapper, mapper.to_model(refunded))

    assert restored == refunded
    assert restored.status == PaymentStatus.PARTIALLY_REFUNDED


def test_refunded_amount(mapper, refunded):
    restored = restore(mapper, mapper.to_model(refunded))

    assert restored.refunded_amount.amount == Decimal("10000.00")


def test_net_paid_amount(mapper, refunded):
    restored = restore(mapper, mapper.to_model(refunded))

    assert restored.net_paid_amount.amount == Decimal("35000.00")


def test_original_amount_preserved(mapper, refunded):
    model = mapper.to_model(refunded).payment

    assert model.amount == Decimal("45000.00")


def test_refund_snapshot(mapper, refunded):
    model = mapper.to_model(refunded).refunds[0]

    assert model.payment_id == refunded.id
    assert model.restaurant_id == refunded.restaurant_id
    assert model.amount == Decimal("10000.00")
    assert model.status == RefundStatus.CONFIRMED
    assert model.transaction_reference == "REF-001"
    assert model.confirmed_at is not None


def test_full_refund(mapper, refunded):
    refund = refunded.request_refund(
        amount=Money(Decimal("35000.00")),
        reason="Devolucion restante",
        authorized_by_user_id=uuid4(),
        idempotency_key="refund-test-002",
    )

    refunded.confirm_refund(refund.id)

    restored = restore(mapper, mapper.to_model(refunded))

    assert restored.status == PaymentStatus.REFUNDED
    assert restored.net_paid_amount.is_zero()
    assert restored.refundable_amount.is_zero()


def test_pending_refund(mapper, confirmed):
    confirmed.request_refund(
        amount=Money(Decimal("10000.00")),
        reason="Solicitud pendiente",
        authorized_by_user_id=uuid4(),
        idempotency_key="pending-refund",
    )

    restored = restore(mapper, mapper.to_model(confirmed))

    assert restored.pending_refund_amount.amount == Decimal("10000.00")
    assert restored.refundable_amount.amount == Decimal("35000.00")
    assert restored.status == PaymentStatus.CONFIRMED


@pytest.mark.parametrize("action", ["fail_refund", "cancel_refund"])
def test_unsuccessful_refund(mapper, confirmed, action):
    refund = confirmed.request_refund(
        amount=Money(Decimal("10000.00")),
        reason="Solicitud",
        authorized_by_user_id=uuid4(),
        idempotency_key="unsuccessful-refund",
    )

    getattr(confirmed, action)(refund.id)

    restored = restore(mapper, mapper.to_model(confirmed))

    assert restored.refundable_amount.amount == Decimal("45000.00")
    assert restored.pending_refund_amount.is_zero()


@pytest.mark.parametrize(
    "field",
    ["id", "restaurant_id", "order_id", "payment_method_id"],
)
def test_payment_identity_protection(mapper, payment, field):
    model = mapper.to_model(payment).payment
    different = replace(payment, **{field: uuid4()})

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_payment_key_protection(mapper, payment):
    model = mapper.to_model(payment).payment
    different = replace(payment, idempotency_key="different")

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_payment_amount_protection(mapper, payment):
    model = mapper.to_model(payment).payment
    different = replace(
        payment,
        amount=Money(Decimal("90000.00")),
    )

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_invalid_currency(mapper, payment):
    persistence = mapper.to_model(payment)
    persistence.payment.currency = "USD"

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_invalid_change(mapper, confirmed):
    persistence = mapper.to_model(confirmed)
    persistence.payment.change_amount = Decimal("9999.00")

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


@pytest.mark.parametrize(
    "field",
    ["confirmed_at", "confirmed_by_user_id"],
)
def test_missing_confirmation(mapper, confirmed, field):
    persistence = mapper.to_model(confirmed)
    setattr(persistence.payment, field, None)

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


@pytest.mark.parametrize("field", ["restaurant_id", "payment_id"])
def test_foreign_refund(mapper, refunded, field):
    persistence = mapper.to_model(refunded)
    setattr(persistence.refunds[0], field, uuid4())

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_duplicate_refunds(mapper, refunded):
    persistence = mapper.to_model(refunded)
    persistence.refunds.append(persistence.refunds[0])

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_excessive_refund(mapper, refunded):
    persistence = mapper.to_model(refunded)
    persistence.refunds[0].amount = Decimal("50000.00")

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_missing_refund(mapper, refunded):
    persistence = mapper.to_model(refunded)
    persistence.refunds.clear()

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_inconsistent_refund_status(mapper, refunded):
    persistence = mapper.to_model(refunded)
    persistence.payment.status = PaymentStatus.REFUNDED

    with pytest.raises(ValidationError):
        restore(mapper, persistence)


def test_refund_round_trip(refunded):
    mapper = PaymentRefundMapper()
    refund = refunded.refunds[0]

    assert mapper.to_domain(mapper.to_model(refund)) == refund


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "restaurant_id",
        "payment_id",
        "authorized_by_user_id",
    ],
)
def test_refund_identity_protection(refunded, field):
    mapper = PaymentRefundMapper()
    refund = refunded.refunds[0]
    model = mapper.to_model(refund)

    different = replace(refund, **{field: uuid4()})

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_refund_amount_protection(refunded):
    mapper = PaymentRefundMapper()
    refund = refunded.refunds[0]
    model = mapper.to_model(refund)

    different = replace(
        refund,
        amount=Money(Decimal("20000.00")),
    )

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_refund_reason_protection(refunded):
    mapper = PaymentRefundMapper()
    refund = refunded.refunds[0]
    model = mapper.to_model(refund)

    different = replace(refund, reason="Otro motivo")

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_refund_key_protection(refunded):
    mapper = PaymentRefundMapper()
    refund = refunded.refunds[0]
    model = mapper.to_model(refund)

    different = replace(refund, idempotency_key="different")

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_confirmed_refund_protection(refunded):
    mapper = PaymentRefundMapper()
    refund = refunded.refunds[0]
    model = mapper.to_model(refund)

    different = replace(
        refund,
        transaction_reference="OTHER-REF",
    )

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_refund_confirmation_update(confirmed):
    mapper = PaymentRefundMapper()

    refund = confirmed.request_refund(
        amount=Money(Decimal("10000.00")),
        reason="Devolucion",
        authorized_by_user_id=uuid4(),
        idempotency_key="refund-confirmation",
    )

    model = mapper.to_model(refund)

    confirmed.confirm_refund(refund.id, "REF-002")
    mapper.update_model(refund, model)

    assert model.status == RefundStatus.CONFIRMED
    assert model.confirmed_at is not None
    assert model.transaction_reference == "REF-002"


def test_confirmed_payment_reference_protection(mapper, confirmed):
    model = mapper.to_model(confirmed).payment

    different = replace(
        confirmed,
        transaction_reference="OTHER-TX",
    )

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_payment_status_cannot_regress(mapper, confirmed):
    model = mapper.to_model(confirmed).payment
    different = replace(confirmed, status=PaymentStatus.PENDING)

    with pytest.raises(ValidationError):
        mapper.update_model(different, model)


def test_payment_refund_status_update(mapper, confirmed):
    model = mapper.to_model(confirmed).payment

    refund = confirmed.request_refund(
        amount=Money(Decimal("10000.00")),
        reason="Devolucion parcial",
        authorized_by_user_id=uuid4(),
        idempotency_key="status-update-refund",
    )

    confirmed.confirm_refund(refund.id)
    mapper.update_model(confirmed, model)

    assert model.status == PaymentStatus.PARTIALLY_REFUNDED
    assert model.amount == Decimal("45000.00")


def test_mapper_rejects_invalid_payment_status(mapper, payment):
    persistence = mapper.to_model(payment)

    persistence.payment.status = "invalid"

    with pytest.raises(
        ValidationError,
        match="Estado de pago invalido",
    ):
        restore(mapper, persistence)
