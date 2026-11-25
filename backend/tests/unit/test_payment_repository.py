from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.domain.enums.payment_status import PaymentStatus
from app.domain.exceptions import ValidationError
from app.mappers.payment_mapper import (
    PaymentMapper,
    PaymentRefundMapper,
)
from app.models.payment import Payment as PaymentModel
from app.models.payment import PaymentRefund as PaymentRefundModel
from app.repositories.payment_repository import (
    SQLAlchemyPaymentRepository,
)


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def mapper():
    return MagicMock(spec=PaymentMapper)


@pytest.fixture
def refund_mapper():
    return MagicMock(spec=PaymentRefundMapper)


@pytest.fixture
def repository(session, mapper, refund_mapper):
    return SQLAlchemyPaymentRepository(
        session,
        mapper=mapper,
        refund_mapper=refund_mapper,
    )


@pytest.fixture
def restaurant_id():
    return uuid4()


@pytest.fixture
def model(restaurant_id):
    return PaymentModel(
        id=uuid4(),
        restaurant_id=restaurant_id,
        order_id=uuid4(),
        payment_method_id=uuid4(),
        amount=Decimal(35000),
        change_amount=Decimal(0),
        currency="COP",
        status=PaymentStatus.PENDING,
        idempotency_key="payment-001",
    )


def scalar_result(*, one=None, rows=None):
    result = MagicMock()
    result.one_or_none.return_value = one
    result.all.return_value = rows or []
    return result


def sql(session, index=0):
    statement = session.scalars.call_args_list[index].args[0]

    return str(
        statement.compile(
            dialect=postgresql.dialect(),
        )
    )


def configure_payment(session, model, refunds=None):
    session.scalars.side_effect = [
        scalar_result(one=model),
        scalar_result(rows=refunds),
    ]


def test_default_mappers(session):
    repository = SQLAlchemyPaymentRepository(session)

    assert isinstance(repository._mapper, PaymentMapper)
    assert isinstance(
        repository._refund_mapper,
        PaymentRefundMapper,
    )


def test_get_by_id_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    result = repository.get_by_id(
        restaurant_id,
        uuid4(),
    )

    assert result is None
    session.scalars.assert_called_once()


def test_get_by_id(
    repository,
    session,
    mapper,
    model,
):
    configure_payment(session, model)

    result = repository.get_by_id(
        model.restaurant_id,
        model.id,
    )

    assert result is mapper.to_domain.return_value

    mapper.to_domain.assert_called_once_with(
        model,
        refunds=[],
    )

    assert "payments.restaurant_id" in sql(session)
    assert "payments.id" in sql(session)
    assert session.scalars.call_count == 2


def test_get_by_id_real_mapper(session, model):
    configure_payment(session, model)

    repository = SQLAlchemyPaymentRepository(session)

    result = repository.get_by_id(
        model.restaurant_id,
        model.id,
    )

    assert result.id == model.id
    assert result.amount.amount == Decimal(35000)
    assert result.status == PaymentStatus.PENDING
    assert result.refunds == ()


def test_get_for_update(
    repository,
    session,
    model,
):
    configure_payment(session, model)

    repository.get_for_update(
        model.restaurant_id,
        model.id,
    )

    assert "FOR UPDATE" in sql(session)

    statement = session.scalars.call_args_list[0].args[0]

    assert statement.get_execution_options()["populate_existing"] is True


def test_get_by_idempotency_key(
    repository,
    session,
    model,
    mapper,
):
    configure_payment(session, model)

    result = repository.get_by_idempotency_key(
        model.restaurant_id,
        model.idempotency_key,
    )

    assert result is mapper.to_domain.return_value
    assert "payments.idempotency_key" in sql(session)
    assert "payments.restaurant_id" in sql(session)


@pytest.mark.parametrize(
    "key",
    ["", " ", None, 123, "A" * 151],
)
def test_invalid_payment_key(
    repository,
    session,
    restaurant_id,
    key,
):
    with pytest.raises(ValidationError):
        repository.get_by_idempotency_key(
            restaurant_id,
            key,
        )

    session.scalars.assert_not_called()


def test_list_by_order_empty(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    result = repository.list_by_order(
        restaurant_id,
        uuid4(),
    )

    assert result == []
    session.scalars.assert_called_once()


def test_list_by_order(
    repository,
    session,
    model,
    mapper,
):
    session.scalars.side_effect = [
        scalar_result(rows=[model]),
        scalar_result(),
    ]

    result = repository.list_by_order(
        model.restaurant_id,
        model.order_id,
    )

    assert result == [mapper.to_domain.return_value]
    assert "payments.order_id" in sql(session)
    assert "payments.restaurant_id" in sql(session)


def test_list_by_order_with_lock(
    repository,
    session,
    model,
):
    session.scalars.side_effect = [
        scalar_result(rows=[model]),
        scalar_result(),
    ]

    repository.list_by_order(
        model.restaurant_id,
        model.order_id,
        for_update=True,
    )

    assert "FOR UPDATE" in sql(session)


def test_batch_hydration(
    repository,
    session,
    mapper,
    model,
):
    second = PaymentModel(
        id=uuid4(),
        restaurant_id=model.restaurant_id,
        order_id=model.order_id,
    )

    first_refund = PaymentRefundModel(
        id=uuid4(),
        restaurant_id=model.restaurant_id,
        payment_id=model.id,
    )

    second_refund = PaymentRefundModel(
        id=uuid4(),
        restaurant_id=model.restaurant_id,
        payment_id=second.id,
    )

    session.scalars.side_effect = [
        scalar_result(rows=[model, second]),
        scalar_result(
            rows=[first_refund, second_refund],
        ),
    ]

    result = repository.list_by_order(
        model.restaurant_id,
        model.order_id,
    )

    assert len(result) == 2
    assert session.scalars.call_count == 2

    mapper.to_domain.assert_any_call(
        model,
        refunds=[first_refund],
    )

    mapper.to_domain.assert_any_call(
        second,
        refunds=[second_refund],
    )

    assert "payment_refunds.restaurant_id" in sql(
        session,
        1,
    )


def test_load_refunds_empty(
    repository,
    session,
    restaurant_id,
):
    assert (
        repository._load_refunds(
            restaurant_id,
            [],
        )
        == []
    )

    session.scalars.assert_not_called()


def test_get_by_refund_key(
    repository,
    session,
    refund_mapper,
    restaurant_id,
):
    refund = PaymentRefundModel(
        id=uuid4(),
        restaurant_id=restaurant_id,
        payment_id=uuid4(),
        idempotency_key="refund-001",
    )

    session.scalars.return_value = scalar_result(
        one=refund,
    )

    result = repository.get_by_refund_key(
        restaurant_id,
        "refund-001",
    )

    assert result is refund_mapper.to_domain.return_value

    refund_mapper.to_domain.assert_called_once_with(
        refund,
    )

    assert "payment_refunds.idempotency_key" in sql(session)
    assert "payment_refunds.restaurant_id" in sql(session)


def test_refund_key_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_by_refund_key(
            restaurant_id,
            "refund-001",
        )
        is None
    )


def test_invalid_refund_key(
    repository,
    session,
    restaurant_id,
):
    with pytest.raises(ValidationError):
        repository.get_by_refund_key(
            restaurant_id,
            "",
        )

    session.scalars.assert_not_called()


def test_reads_do_not_modify_transaction(
    repository,
    session,
    model,
):
    configure_payment(session, model)

    repository.get_by_id(
        model.restaurant_id,
        model.id,
    )

    session.add.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.delete.assert_not_called()


@pytest.fixture
def payment_method(restaurant_id):
    from app.domain.entities.payment import PaymentMethod

    return PaymentMethod(
        id=uuid4(),
        restaurant_id=restaurant_id,
        code="cash",
        name="Efectivo",
        active=True,
    )


@pytest.fixture
def method_model(payment_method):
    from app.mappers.payment_mapper import PaymentMethodMapper

    return PaymentMethodMapper().to_model(
        payment_method,
    )


def test_get_payment_method(session, method_model):
    session.scalars.return_value = scalar_result(
        one=method_model,
    )

    repository = SQLAlchemyPaymentRepository(session)

    result = repository.get_payment_method(
        method_model.restaurant_id,
        method_model.id,
    )

    assert result.id == method_model.id
    assert result.code == "cash"
    assert result.name == "Efectivo"
    assert result.active is True

    assert "payment_methods.restaurant_id" in sql(session)


def test_get_payment_method_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_payment_method(
            restaurant_id,
            uuid4(),
        )
        is None
    )


def test_get_inactive_payment_method(
    session,
    method_model,
):
    method_model.active = False

    session.scalars.return_value = scalar_result(
        one=method_model,
    )

    repository = SQLAlchemyPaymentRepository(session)

    result = repository.get_payment_method(
        method_model.restaurant_id,
        method_model.id,
    )

    assert result.active is False


@pytest.mark.parametrize(
    "code",
    ["cash", "CASH", " Cash ", "  cash  "],
)
def test_get_method_by_code(
    session,
    method_model,
    code,
):
    session.scalars.return_value = scalar_result(
        one=method_model,
    )

    repository = SQLAlchemyPaymentRepository(session)

    result = repository.get_method_by_code(
        method_model.restaurant_id,
        code,
    )

    assert result.code == "cash"

    statement = session.scalars.call_args.args[0]

    params = statement.compile(
        dialect=postgresql.dialect(),
    ).params

    assert "cash" in params.values()


def test_get_method_by_code_not_found(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.get_method_by_code(
            restaurant_id,
            "nequi",
        )
        is None
    )


@pytest.mark.parametrize(
    "code",
    ["", " ", None, 123, "a" * 51],
)
def test_invalid_method_code(
    repository,
    session,
    restaurant_id,
    code,
):
    with pytest.raises(ValidationError):
        repository.get_method_by_code(
            restaurant_id,
            code,
        )

    session.scalars.assert_not_called()


def test_list_active_payment_methods(
    session,
    method_model,
):
    session.scalars.return_value = scalar_result(
        rows=[method_model],
    )

    repository = SQLAlchemyPaymentRepository(session)

    result = repository.list_payment_methods(
        method_model.restaurant_id,
    )

    assert len(result) == 1
    assert result[0].code == "cash"
    assert "active IS true" in sql(session)
    assert "ORDER BY" in sql(session)


def test_list_all_payment_methods(
    session,
    method_model,
):
    method_model.active = False

    session.scalars.return_value = scalar_result(
        rows=[method_model],
    )

    repository = SQLAlchemyPaymentRepository(session)

    result = repository.list_payment_methods(
        method_model.restaurant_id,
        active_only=False,
    )

    assert len(result) == 1
    assert result[0].active is False
    assert "active IS true" not in sql(session)


def test_list_payment_methods_empty(
    repository,
    session,
    restaurant_id,
):
    session.scalars.return_value = scalar_result()

    assert (
        repository.list_payment_methods(
            restaurant_id,
        )
        == []
    )


def test_add_payment_method(session, payment_method):
    repository = SQLAlchemyPaymentRepository(session)

    repository.add_payment_method(payment_method)

    model = session.add.call_args.args[0]

    assert model.id == payment_method.id
    assert model.restaurant_id == payment_method.restaurant_id
    assert model.code == "cash"
    assert model.name == "Efectivo"

    session.flush.assert_called_once()


def test_add_normalizes_method_code(
    session,
    payment_method,
):
    payment_method.code = " CASH "

    repository = SQLAlchemyPaymentRepository(session)

    repository.add_payment_method(payment_method)

    model = session.add.call_args.args[0]

    assert model.code == "cash"


def test_add_rejects_invalid_method_code(
    session,
    payment_method,
):
    payment_method.code = ""

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.add_payment_method(payment_method)

    session.add.assert_not_called()
    session.flush.assert_not_called()


def test_update_payment_method(
    session,
    payment_method,
    method_model,
):
    session.scalars.return_value = scalar_result(
        one=method_model,
    )

    payment_method.name = "Pago en efectivo"
    payment_method.instructions = "Pagar al recibir"

    repository = SQLAlchemyPaymentRepository(session)

    repository.update_payment_method(payment_method)

    assert method_model.name == "Pago en efectivo"
    assert method_model.instructions == "Pagar al recibir"
    assert "FOR UPDATE" in sql(session)

    session.flush.assert_called_once()


def test_deactivate_payment_method(
    session,
    payment_method,
    method_model,
):
    session.scalars.return_value = scalar_result(
        one=method_model,
    )

    payment_method.deactivate()

    repository = SQLAlchemyPaymentRepository(session)

    repository.update_payment_method(payment_method)

    assert method_model.active is False
    session.delete.assert_not_called()


def test_activate_payment_method(
    session,
    payment_method,
    method_model,
):
    method_model.active = False

    session.scalars.return_value = scalar_result(
        one=method_model,
    )

    payment_method.activate()

    repository = SQLAlchemyPaymentRepository(session)

    repository.update_payment_method(payment_method)

    assert method_model.active is True


def test_update_method_not_found(
    session,
    payment_method,
):
    from app.domain.exceptions import NotFoundError

    session.scalars.return_value = scalar_result()

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(NotFoundError):
        repository.update_payment_method(payment_method)

    session.flush.assert_not_called()


def test_update_rejects_method_code_change(
    session,
    payment_method,
    method_model,
):
    session.scalars.return_value = scalar_result(
        one=method_model,
    )

    payment_method.code = "nequi"

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update_payment_method(payment_method)

    assert method_model.code == "cash"
    session.flush.assert_not_called()


def test_method_writes_do_not_commit(
    session,
    payment_method,
    method_model,
):
    session.scalars.return_value = scalar_result(
        one=method_model,
    )

    repository = SQLAlchemyPaymentRepository(session)

    repository.add_payment_method(payment_method)
    repository.update_payment_method(payment_method)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.delete.assert_not_called()


def test_method_add_propagates_flush_error(
    session,
    payment_method,
):
    session.flush.side_effect = RuntimeError(
        "Database error",
    )

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(RuntimeError, match="Database error"):
        repository.add_payment_method(payment_method)

    session.rollback.assert_not_called()


def test_method_update_propagates_flush_error(
    session,
    payment_method,
    method_model,
):
    session.scalars.return_value = scalar_result(
        one=method_model,
    )

    session.flush.side_effect = RuntimeError(
        "Database error",
    )

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(RuntimeError, match="Database error"):
        repository.update_payment_method(payment_method)

    session.rollback.assert_not_called()


@pytest.fixture
def new_payment(payment_method):
    from app.domain.entities.payment import Payment
    from app.domain.value_objects import Money

    return Payment.create(
        restaurant_id=payment_method.restaurant_id,
        order_id=uuid4(),
        method=payment_method,
        amount=Money("35000"),
        idempotency_key="payment-test-001",
    )


def configure_payment_update(session, payment):
    data = PaymentMapper().to_model(payment)

    configure_payment(
        session,
        data.payment,
        data.refunds,
    )

    return data


def test_add_payment(session, new_payment):
    repository = SQLAlchemyPaymentRepository(session)

    repository.add(new_payment)

    model = session.add.call_args.args[0]

    assert model.id == new_payment.id
    assert model.restaurant_id == new_payment.restaurant_id
    assert model.order_id == new_payment.order_id
    assert model.payment_method_id == new_payment.payment_method_id
    assert model.amount == Decimal(35000)
    assert model.currency == "COP"
    assert model.status == PaymentStatus.PENDING
    assert model.idempotency_key == new_payment.idempotency_key

    session.flush.assert_called_once()


def test_add_payment_does_not_commit(session, new_payment):
    repository = SQLAlchemyPaymentRepository(session)

    repository.add(new_payment)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.delete.assert_not_called()


def test_add_rejects_confirmed_payment(
    session,
    new_payment,
    payment_method,
):
    from app.domain.value_objects import Money

    new_payment.confirm(
        method=payment_method,
        confirmed_by_user_id=uuid4(),
        received_amount=Money("50000"),
    )

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.add(new_payment)

    session.add.assert_not_called()
    session.flush.assert_not_called()


def test_add_rejects_payment_with_refunds(
    session,
    new_payment,
    payment_method,
):
    from app.domain.value_objects import Money

    new_payment.confirm(
        method=payment_method,
        confirmed_by_user_id=uuid4(),
        received_amount=Money("35000"),
    )

    new_payment.request_refund(
        amount=Money("5000"),
        reason="Devolucion de prueba",
        authorized_by_user_id=uuid4(),
        idempotency_key="refund-test-001",
    )

    new_payment.status = PaymentStatus.PENDING

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.add(new_payment)

    session.add.assert_not_called()


def test_add_rejects_invalid_payment_key(
    session,
    new_payment,
):
    new_payment.idempotency_key = ""

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.add(new_payment)

    session.add.assert_not_called()


def test_add_rejects_invalid_amount(
    session,
    new_payment,
):
    from app.domain.value_objects import Money

    new_payment.amount = Money.zero()

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.add(new_payment)

    session.add.assert_not_called()


def test_add_payment_flush_error(session, new_payment):
    session.flush.side_effect = RuntimeError(
        "Database error",
    )

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(RuntimeError, match="Database error"):
        repository.add(new_payment)

    session.rollback.assert_not_called()


def test_update_payment_not_found(session, new_payment):
    from app.domain.exceptions import NotFoundError

    session.scalars.return_value = scalar_result()

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(NotFoundError):
        repository.update(new_payment)

    session.flush.assert_not_called()


def test_update_pending_payment(session, new_payment):
    data = configure_payment_update(
        session,
        new_payment,
    )

    new_payment.notes = "Pago pendiente de verificacion"

    repository = SQLAlchemyPaymentRepository(session)

    repository.update(new_payment)

    assert data.payment.notes == new_payment.notes
    assert data.payment.status == PaymentStatus.PENDING
    assert "FOR UPDATE" in sql(session)

    session.flush.assert_called_once()


def test_update_confirms_cash_payment(
    session,
    new_payment,
    payment_method,
):
    from app.domain.value_objects import Money

    data = configure_payment_update(
        session,
        new_payment,
    )

    employee_id = uuid4()

    new_payment.confirm(
        method=payment_method,
        confirmed_by_user_id=employee_id,
        received_amount=Money("50000"),
    )

    repository = SQLAlchemyPaymentRepository(session)

    repository.update(new_payment)

    assert data.payment.status == PaymentStatus.CONFIRMED
    assert data.payment.received_amount == Decimal(50000)
    assert data.payment.change_amount == Decimal(15000)
    assert data.payment.amount == Decimal(35000)
    assert data.payment.confirmed_by_user_id == employee_id
    assert data.payment.confirmed_at == new_payment.confirmed_at


def test_update_failed_payment(session, new_payment):
    data = configure_payment_update(
        session,
        new_payment,
    )

    new_payment.fail("Pago no recibido")

    repository = SQLAlchemyPaymentRepository(session)

    repository.update(new_payment)

    assert data.payment.status == PaymentStatus.FAILED
    assert data.payment.failure_reason == "Pago no recibido"


def test_update_rejects_amount_change(session, new_payment):
    from app.domain.value_objects import Money

    configure_payment_update(session, new_payment)

    new_payment.amount = Money("50000")

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(new_payment)

    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "field",
    ["order_id", "payment_method_id"],
)
def test_update_rejects_identity_change(
    session,
    new_payment,
    field,
):
    configure_payment_update(session, new_payment)

    setattr(new_payment, field, uuid4())

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(new_payment)

    session.flush.assert_not_called()


def test_update_rejects_key_change(session, new_payment):
    configure_payment_update(session, new_payment)

    new_payment.idempotency_key = "another-payment"

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(new_payment)

    session.flush.assert_not_called()


def test_update_rejects_invalid_status(session, new_payment):
    configure_payment_update(session, new_payment)

    new_payment.status = "invalid"

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(new_payment)

    session.flush.assert_not_called()


def test_update_rejects_unverified_confirmation(
    session,
    new_payment,
):
    configure_payment_update(session, new_payment)

    new_payment.status = PaymentStatus.CONFIRMED

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(new_payment)

    session.flush.assert_not_called()


def test_update_rejects_confirmed_payment_change(
    session,
    new_payment,
    payment_method,
):
    from app.domain.value_objects import Money

    new_payment.confirm(
        method=payment_method,
        confirmed_by_user_id=uuid4(),
        received_amount=Money("50000"),
    )

    configure_payment_update(session, new_payment)

    new_payment.received_amount = Money("60000")
    new_payment.change_amount = Money("25000")

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(new_payment)

    session.flush.assert_not_called()


def test_update_payment_does_not_commit(session, new_payment):
    configure_payment_update(session, new_payment)

    repository = SQLAlchemyPaymentRepository(session)

    repository.update(new_payment)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.delete.assert_not_called()


def test_update_payment_flush_error(session, new_payment):
    configure_payment_update(session, new_payment)

    session.flush.side_effect = RuntimeError(
        "Database error",
    )

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(RuntimeError, match="Database error"):
        repository.update(new_payment)

    session.rollback.assert_not_called()


@pytest.fixture
def confirmed_payment(new_payment, payment_method):
    from app.domain.value_objects import Money

    new_payment.confirm(
        method=payment_method,
        confirmed_by_user_id=uuid4(),
        received_amount=Money("50000"),
    )

    return new_payment


def request_test_refund(
    payment,
    amount="5000",
    key="refund-test-001",
):
    from app.domain.value_objects import Money

    return payment.request_refund(
        amount=Money(amount),
        reason="Devolucion de prueba",
        authorized_by_user_id=uuid4(),
        idempotency_key=key,
    )


def test_update_adds_pending_refund(
    session,
    confirmed_payment,
):
    from app.domain.enums.refund_status import RefundStatus

    data = configure_payment_update(
        session,
        confirmed_payment,
    )

    refund = request_test_refund(confirmed_payment)

    repository = SQLAlchemyPaymentRepository(session)
    repository.update(confirmed_payment)

    records = session.add_all.call_args.args[0]

    assert len(records) == 1
    assert records[0].id == refund.id
    assert records[0].payment_id == confirmed_payment.id
    assert records[0].amount == Decimal(5000)
    assert records[0].status == RefundStatus.PENDING
    assert data.payment.status == PaymentStatus.CONFIRMED

    session.flush.assert_called_once()


def test_update_confirms_partial_refund(
    session,
    confirmed_payment,
):
    from app.domain.enums.refund_status import RefundStatus

    refund = request_test_refund(
        confirmed_payment,
        amount="10000",
    )

    data = configure_payment_update(
        session,
        confirmed_payment,
    )

    confirmed_payment.confirm_refund(
        refund.id,
        transaction_reference="REF-001",
    )

    repository = SQLAlchemyPaymentRepository(session)
    repository.update(confirmed_payment)

    assert data.payment.status == PaymentStatus.PARTIALLY_REFUNDED
    assert data.refunds[0].status == RefundStatus.CONFIRMED
    assert data.refunds[0].transaction_reference == "REF-001"
    assert data.refunds[0].confirmed_at is not None
    assert data.payment.amount == Decimal(35000)

    session.add_all.assert_not_called()


def test_update_confirms_total_refund(
    session,
    confirmed_payment,
):
    from app.domain.enums.refund_status import RefundStatus

    refund = request_test_refund(
        confirmed_payment,
        amount="35000",
    )

    data = configure_payment_update(
        session,
        confirmed_payment,
    )

    confirmed_payment.confirm_refund(refund.id)

    repository = SQLAlchemyPaymentRepository(session)
    repository.update(confirmed_payment)

    assert data.payment.status == PaymentStatus.REFUNDED
    assert data.refunds[0].status == RefundStatus.CONFIRMED


@pytest.mark.parametrize(
    "operation,expected",
    [
        ("fail_refund", "failed"),
        ("cancel_refund", "cancelled"),
    ],
)
def test_update_finalizes_pending_refund(
    session,
    confirmed_payment,
    operation,
    expected,
):
    refund = request_test_refund(confirmed_payment)

    data = configure_payment_update(
        session,
        confirmed_payment,
    )

    getattr(confirmed_payment, operation)(refund.id)

    repository = SQLAlchemyPaymentRepository(session)
    repository.update(confirmed_payment)

    assert data.refunds[0].status.value == expected
    assert data.payment.status == PaymentStatus.CONFIRMED


def test_update_preserves_existing_refund_ids(
    session,
    confirmed_payment,
):
    first = request_test_refund(confirmed_payment)

    data = configure_payment_update(
        session,
        confirmed_payment,
    )

    second = request_test_refund(
        confirmed_payment,
        amount="7000",
        key="refund-test-002",
    )

    repository = SQLAlchemyPaymentRepository(session)
    repository.update(confirmed_payment)

    records = session.add_all.call_args.args[0]

    assert len(records) == 1
    assert records[0].id == second.id
    assert data.refunds[0].id == first.id

    session.delete.assert_not_called()


def test_update_rejects_deleted_refund(
    session,
    confirmed_payment,
):
    from app.domain.exceptions import ConflictError

    request_test_refund(confirmed_payment)

    configure_payment_update(
        session,
        confirmed_payment,
    )

    confirmed_payment._refunds.clear()

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(confirmed_payment)

    assert error.value.code == "REFUND_HISTORY_CONFLICT"
    session.flush.assert_not_called()


def test_update_rejects_refund_amount_change(
    session,
    confirmed_payment,
):
    from app.domain.value_objects import Money

    refund = request_test_refund(confirmed_payment)

    configure_payment_update(
        session,
        confirmed_payment,
    )

    refund.amount = Money("7000")

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(confirmed_payment)

    session.flush.assert_not_called()


def test_update_rejects_refund_reason_change(
    session,
    confirmed_payment,
):
    refund = request_test_refund(confirmed_payment)

    configure_payment_update(
        session,
        confirmed_payment,
    )

    refund.reason = "Motivo modificado"

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(confirmed_payment)

    session.flush.assert_not_called()


def test_update_rejects_refund_authorizer_change(
    session,
    confirmed_payment,
):
    refund = request_test_refund(confirmed_payment)

    configure_payment_update(
        session,
        confirmed_payment,
    )

    refund.authorized_by_user_id = uuid4()

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(confirmed_payment)

    session.flush.assert_not_called()


def test_update_rejects_finalized_refund_change(
    session,
    confirmed_payment,
):
    refund = request_test_refund(confirmed_payment)

    confirmed_payment.confirm_refund(
        refund.id,
        transaction_reference="REF-001",
    )

    configure_payment_update(
        session,
        confirmed_payment,
    )

    refund.transaction_reference = "REF-MODIFIED"

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(confirmed_payment)

    session.flush.assert_not_called()


def test_update_rejects_excessive_refund(
    session,
    confirmed_payment,
):
    from app.domain.value_objects import Money

    refund = request_test_refund(confirmed_payment)

    configure_payment_update(
        session,
        confirmed_payment,
    )

    refund.amount = Money("40000")

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(confirmed_payment)

    session.flush.assert_not_called()


def test_update_rejects_duplicate_refunds(
    session,
    confirmed_payment,
):
    configure_payment_update(
        session,
        confirmed_payment,
    )

    refund = request_test_refund(confirmed_payment)

    confirmed_payment._refunds.append(refund)

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(confirmed_payment)

    session.flush.assert_not_called()


def test_update_rejects_invalid_refund_status(
    session,
    confirmed_payment,
):
    configure_payment_update(
        session,
        confirmed_payment,
    )

    refund = request_test_refund(confirmed_payment)
    refund.status = "invalid"

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(confirmed_payment)

    session.flush.assert_not_called()


def test_update_rejects_new_confirmed_refund(
    session,
    confirmed_payment,
):
    configure_payment_update(
        session,
        confirmed_payment,
    )

    refund = request_test_refund(confirmed_payment)

    confirmed_payment.confirm_refund(refund.id)

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ValidationError):
        repository.update(confirmed_payment)

    session.flush.assert_not_called()


def test_update_rejects_refund_before_confirmation(
    session,
    new_payment,
    payment_method,
):
    from app.domain.exceptions import ConflictError
    from app.domain.value_objects import Money

    configure_payment_update(session, new_payment)

    new_payment.confirm(
        method=payment_method,
        confirmed_by_user_id=uuid4(),
        received_amount=Money("35000"),
    )

    request_test_refund(new_payment)

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(new_payment)

    assert error.value.code == "PAYMENT_NOT_CONFIRMED"
    session.flush.assert_not_called()


def test_refund_update_does_not_commit(
    session,
    confirmed_payment,
):
    configure_payment_update(
        session,
        confirmed_payment,
    )

    request_test_refund(confirmed_payment)

    repository = SQLAlchemyPaymentRepository(session)
    repository.update(confirmed_payment)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.delete.assert_not_called()


def test_refund_update_propagates_flush_error(
    session,
    confirmed_payment,
):
    configure_payment_update(
        session,
        confirmed_payment,
    )

    request_test_refund(confirmed_payment)

    session.flush.side_effect = RuntimeError("Refund persistence error")

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(
        RuntimeError,
        match="Refund persistence error",
    ):
        repository.update(confirmed_payment)

    session.rollback.assert_not_called()


def test_prepare_refund_changes_rejects_duplicate_ids(
    session,
    confirmed_payment,
):
    refund = request_test_refund(confirmed_payment)

    confirmed_payment._refunds.append(refund)

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(
        ValidationError,
        match="Existen devoluciones duplicadas",
    ):
        repository._prepare_refund_changes(
            entity=confirmed_payment,
            current=confirmed_payment,
            existing_models=[],
        )

    session.add_all.assert_not_called()
    session.flush.assert_not_called()


def test_prepare_refund_changes_rejects_invalid_status(
    session,
    confirmed_payment,
):
    refund = request_test_refund(confirmed_payment)

    refund.status = "invalid"

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(
        ValidationError,
        match="Estado de devolucion invalido",
    ):
        repository._prepare_refund_changes(
            entity=confirmed_payment,
            current=confirmed_payment,
            existing_models=[],
        )

    session.add_all.assert_not_called()
    session.flush.assert_not_called()


def build_integrity_error(constraint):
    from types import SimpleNamespace

    from sqlalchemy.exc import IntegrityError

    original = Exception("Database integrity error")

    original.diag = SimpleNamespace(
        constraint_name=constraint,
    )

    return IntegrityError(
        "INSERT",
        {},
        original,
    )


@pytest.mark.parametrize(
    "constraint,expected_code",
    [
        (
            "uq_payments_idempotency_key",
            "PAYMENT_IDEMPOTENCY_CONFLICT",
        ),
        (
            "uq_payment_refunds_idempotency_key",
            "REFUND_IDEMPOTENCY_CONFLICT",
        ),
        (
            "uq_payment_methods_restaurant_code",
            "PAYMENT_METHOD_CODE_CONFLICT",
        ),
    ],
)
def test_flush_translates_unique_conflicts(
    session,
    constraint,
    expected_code,
):
    from app.domain.exceptions import ConflictError

    session.flush.side_effect = build_integrity_error(
        constraint,
    )

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ConflictError) as error:
        repository._flush()

    assert error.value.code == expected_code

    session.rollback.assert_not_called()
    session.commit.assert_not_called()


@pytest.mark.parametrize(
    "constraint",
    ["unknown_constraint", None],
)
def test_flush_preserves_unknown_integrity_errors(
    session,
    constraint,
):
    from sqlalchemy.exc import IntegrityError

    original = build_integrity_error(constraint)
    session.flush.side_effect = original

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(IntegrityError) as error:
        repository._flush()

    assert error.value is original


def test_add_duplicate_payment(session, new_payment):
    from app.domain.exceptions import ConflictError

    session.flush.side_effect = build_integrity_error(
        "uq_payments_idempotency_key",
    )

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.add(new_payment)

    assert error.value.code == "PAYMENT_IDEMPOTENCY_CONFLICT"

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_add_duplicate_payment_method(
    session,
    payment_method,
):
    from app.domain.exceptions import ConflictError

    session.flush.side_effect = build_integrity_error(
        "uq_payment_methods_restaurant_code",
    )

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.add_payment_method(payment_method)

    assert error.value.code == "PAYMENT_METHOD_CODE_CONFLICT"


def test_update_duplicate_refund(
    session,
    confirmed_payment,
):
    from app.domain.exceptions import ConflictError

    configure_payment_update(
        session,
        confirmed_payment,
    )

    request_test_refund(confirmed_payment)

    session.flush.side_effect = build_integrity_error(
        "uq_payment_refunds_idempotency_key",
    )

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(confirmed_payment)

    assert error.value.code == "REFUND_IDEMPOTENCY_CONFLICT"

    session.rollback.assert_not_called()


def test_lock_order(session, restaurant_id):
    order_id = uuid4()

    session.scalars.return_value = scalar_result(
        one=order_id,
    )

    repository = SQLAlchemyPaymentRepository(session)

    repository.lock_order(
        restaurant_id,
        order_id,
    )

    statement = sql(session)

    assert "FOR UPDATE" in statement
    assert "orders.restaurant_id" in statement
    assert "orders.id" in statement

    params = (
        session.scalars.call_args.args[0]
        .compile(
            dialect=postgresql.dialect(),
        )
        .params
    )

    assert restaurant_id in params.values()
    assert order_id in params.values()

    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_lock_order_not_found(session, restaurant_id):
    from app.domain.exceptions import NotFoundError

    session.scalars.return_value = scalar_result()

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(NotFoundError):
        repository.lock_order(
            restaurant_id,
            uuid4(),
        )

    session.flush.assert_not_called()


def test_update_rejects_stale_refund_snapshot(
    session,
    confirmed_payment,
):
    from copy import deepcopy

    from app.domain.exceptions import ConflictError

    stale_payment = deepcopy(confirmed_payment)

    request_test_refund(confirmed_payment)

    configure_payment_update(
        session,
        confirmed_payment,
    )

    repository = SQLAlchemyPaymentRepository(session)

    with pytest.raises(ConflictError) as error:
        repository.update(stale_payment)

    assert error.value.code == "REFUND_HISTORY_CONFLICT"

    session.flush.assert_not_called()
    session.add_all.assert_not_called()
