from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities import Payment, PaymentMethod
from app.domain.enums.payment_status import PaymentStatus
from app.domain.enums.refund_status import RefundStatus
from app.domain.exceptions import (
    ConflictError,
    InvalidStateTransitionError,
    NotFoundError,
    ValidationError,
)
from app.domain.value_objects import Money


def money(value):
    return Money(Decimal(str(value)))


@pytest.fixture
def restaurant_id():
    return uuid4()


@pytest.fixture
def cash_method(restaurant_id):
    return PaymentMethod(
        id=uuid4(),
        restaurant_id=restaurant_id,
        code="cash",
        name="Efectivo",
    )


@pytest.fixture
def transfer_method(restaurant_id):
    return PaymentMethod(
        id=uuid4(),
        restaurant_id=restaurant_id,
        code="nequi",
        name="Nequi",
        requires_reference=True,
        requires_receipt=True,
    )


@pytest.fixture
def payment(cash_method, restaurant_id):
    return Payment.create(
        restaurant_id=restaurant_id,
        order_id=uuid4(),
        method=cash_method,
        amount=money(57000),
        idempotency_key="payment-test-001",
    )


@pytest.fixture
def confirmed_payment(payment, cash_method):
    payment.confirm(
        method=cash_method,
        confirmed_by_user_id=uuid4(),
        received_amount=money(100000),
    )

    return payment


def request_refund(payment, amount, key="refund-001"):
    return payment.request_refund(
        amount=money(amount),
        reason="Devolucion de prueba",
        authorized_by_user_id=uuid4(),
        idempotency_key=key,
    )


def test_payment_method_creation(cash_method):
    assert cash_method.active
    assert cash_method.is_cash


def test_payment_method_deactivation(cash_method):
    cash_method.deactivate()

    with pytest.raises(ConflictError):
        cash_method.ensure_active()


def test_payment_method_activation(cash_method):
    cash_method.deactivate()
    cash_method.activate()

    assert cash_method.active


def test_payment_creation(payment):
    assert payment.status == PaymentStatus.PENDING
    assert payment.amount == money(57000)


def test_payment_zero_amount(cash_method, restaurant_id):
    with pytest.raises(ValidationError):
        Payment.create(
            restaurant_id,
            uuid4(),
            cash_method,
            Money.zero(),
            "payment-zero",
        )


def test_payment_inactive_method(cash_method, restaurant_id):
    cash_method.deactivate()

    with pytest.raises(ConflictError):
        Payment.create(
            restaurant_id,
            uuid4(),
            cash_method,
            money(57000),
            "payment-inactive",
        )


def test_payment_foreign_method(cash_method):
    with pytest.raises(ValidationError):
        Payment.create(
            uuid4(),
            uuid4(),
            cash_method,
            money(57000),
            "payment-foreign",
        )


def test_pending_payment_has_no_received_funds(payment):
    assert not payment.has_received_funds
    assert payment.net_paid_amount.is_zero()


def test_cash_payment_confirmation(confirmed_payment):
    assert confirmed_payment.is_confirmed
    assert confirmed_payment.confirmed_at is not None
    assert confirmed_payment.confirmed_by_user_id is not None


def test_cash_payment_change(confirmed_payment):
    assert confirmed_payment.change_amount == money(43000)


def test_cash_payment_exact_amount(payment, cash_method):
    payment.confirm(
        cash_method,
        uuid4(),
        received_amount=money(57000),
    )

    assert payment.change_amount.is_zero()


def test_cash_payment_insufficient_amount(payment, cash_method):
    with pytest.raises(ValidationError):
        payment.confirm(
            cash_method,
            uuid4(),
            received_amount=money(50000),
        )

    assert payment.status == PaymentStatus.PENDING


def test_cash_payment_requires_received_amount(payment, cash_method):
    with pytest.raises(ValidationError):
        payment.confirm(cash_method, uuid4())


def test_payment_cannot_confirm_twice(
    confirmed_payment,
    cash_method,
):
    with pytest.raises(InvalidStateTransitionError):
        confirmed_payment.confirm(
            cash_method,
            uuid4(),
            received_amount=money(100000),
        )


def test_transfer_confirmation(transfer_method, restaurant_id):
    payment = Payment.create(
        restaurant_id,
        uuid4(),
        transfer_method,
        money(57000),
        "transfer-001",
    )

    payment.confirm(
        transfer_method,
        uuid4(),
        transaction_reference="REF123",
        receipt_reference="receipt-001",
    )

    assert payment.is_confirmed
    assert payment.change_amount.is_zero()


def test_transfer_requires_reference(
    transfer_method,
    restaurant_id,
):
    payment = Payment.create(
        restaurant_id,
        uuid4(),
        transfer_method,
        money(57000),
        "transfer-002",
    )

    with pytest.raises(ValidationError):
        payment.confirm(
            transfer_method,
            uuid4(),
            receipt_reference="receipt-001",
        )


def test_transfer_requires_receipt(
    transfer_method,
    restaurant_id,
):
    payment = Payment.create(
        restaurant_id,
        uuid4(),
        transfer_method,
        money(57000),
        "transfer-003",
    )

    with pytest.raises(ValidationError):
        payment.confirm(
            transfer_method,
            uuid4(),
            transaction_reference="REF123",
        )


def test_payment_wrong_confirmation_method(
    payment,
    transfer_method,
):
    with pytest.raises(ValidationError):
        payment.confirm(
            transfer_method,
            uuid4(),
        )


def test_payment_failure(payment):
    payment.fail("Transferencia no recibida")

    assert payment.status == PaymentStatus.FAILED
    assert payment.failure_reason == "Transferencia no recibida"


def test_payment_failure_requires_reason(payment):
    with pytest.raises(ValidationError):
        payment.fail("")


def test_failed_payment_cannot_confirm(payment, cash_method):
    payment.fail("Pago rechazado")

    with pytest.raises(InvalidStateTransitionError):
        payment.confirm(
            cash_method,
            uuid4(),
            received_amount=money(57000),
        )


def test_pending_payment_cannot_refund(payment):
    with pytest.raises(ConflictError):
        request_refund(payment, 10000)


def test_refund_creation(confirmed_payment):
    refund = request_refund(confirmed_payment, 10000)

    assert refund.status == RefundStatus.PENDING
    assert confirmed_payment.pending_refund_amount == money(10000)


def test_pending_refund_reserves_balance(confirmed_payment):
    request_refund(confirmed_payment, 10000)

    assert confirmed_payment.refundable_amount == money(47000)
    assert confirmed_payment.net_paid_amount == money(57000)


def test_partial_refund(confirmed_payment):
    refund = request_refund(confirmed_payment, 15000)

    confirmed_payment.confirm_refund(refund.id)

    assert refund.is_confirmed
    assert confirmed_payment.status == PaymentStatus.PARTIALLY_REFUNDED
    assert confirmed_payment.net_paid_amount == money(42000)


def test_total_refund(confirmed_payment):
    refund = request_refund(confirmed_payment, 57000)

    confirmed_payment.confirm_refund(refund.id)

    assert confirmed_payment.status == PaymentStatus.REFUNDED
    assert confirmed_payment.net_paid_amount.is_zero()
    assert not confirmed_payment.can_refund


def test_multiple_partial_refunds(confirmed_payment):
    first = request_refund(
        confirmed_payment,
        20000,
        "refund-first",
    )

    confirmed_payment.confirm_refund(first.id)

    second = request_refund(
        confirmed_payment,
        37000,
        "refund-second",
    )

    confirmed_payment.confirm_refund(second.id)

    assert confirmed_payment.status == PaymentStatus.REFUNDED
    assert confirmed_payment.refunded_amount == money(57000)


def test_refund_exceeds_payment(confirmed_payment):
    with pytest.raises(ValidationError):
        request_refund(confirmed_payment, 60000)


def test_refund_exceeds_available_balance(confirmed_payment):
    request_refund(confirmed_payment, 40000, "refund-first")

    with pytest.raises(ValidationError):
        request_refund(
            confirmed_payment,
            20000,
            "refund-second",
        )


def test_zero_refund(confirmed_payment):
    with pytest.raises(ValidationError):
        request_refund(confirmed_payment, 0)


def test_refund_cancellation(confirmed_payment):
    refund = request_refund(confirmed_payment, 10000)

    confirmed_payment.cancel_refund(refund.id)

    assert refund.status == RefundStatus.CANCELLED
    assert confirmed_payment.refundable_amount == money(57000)


def test_refund_failure(confirmed_payment):
    refund = request_refund(confirmed_payment, 10000)

    confirmed_payment.fail_refund(refund.id)

    assert refund.status == RefundStatus.FAILED
    assert confirmed_payment.refundable_amount == money(57000)


def test_refund_not_found(confirmed_payment):
    with pytest.raises(NotFoundError):
        confirmed_payment.get_refund(uuid4())


def test_refund_idempotency(confirmed_payment):
    user_id = uuid4()

    arguments = {
        "amount": money(10000),
        "reason": "Devolucion de prueba",
        "authorized_by_user_id": user_id,
        "idempotency_key": "refund-unique",
    }

    first = confirmed_payment.request_refund(**arguments)
    second = confirmed_payment.request_refund(**arguments)

    assert first.id == second.id
    assert len(confirmed_payment.refunds) == 1


def test_refund_idempotency_conflict(confirmed_payment):
    request_refund(
        confirmed_payment,
        10000,
        "refund-unique",
    )

    with pytest.raises(ConflictError):
        request_refund(
            confirmed_payment,
            20000,
            "refund-unique",
        )


def test_refund_confirmation_idempotency(confirmed_payment):
    refund = request_refund(confirmed_payment, 10000)

    confirmed_payment.confirm_refund(refund.id)
    confirmed_payment.confirm_refund(refund.id)

    assert confirmed_payment.refunded_amount == money(10000)


def test_confirmed_refund_cannot_cancel(confirmed_payment):
    refund = request_refund(confirmed_payment, 10000)

    confirmed_payment.confirm_refund(refund.id)

    with pytest.raises(InvalidStateTransitionError):
        confirmed_payment.cancel_refund(refund.id)


def test_cancelled_refund_cannot_confirm(confirmed_payment):
    refund = request_refund(confirmed_payment, 10000)

    confirmed_payment.cancel_refund(refund.id)

    with pytest.raises(InvalidStateTransitionError):
        confirmed_payment.confirm_refund(refund.id)


def test_fully_refunded_payment_cannot_refund_again(
    confirmed_payment,
):
    refund = request_refund(confirmed_payment, 57000)

    confirmed_payment.confirm_refund(refund.id)

    with pytest.raises(ConflictError):
        request_refund(
            confirmed_payment,
            1000,
            "refund-new",
        )
