from collections.abc import Sequence
from dataclasses import asdict, dataclass

from app.domain.entities.payment import (
    Payment,
    PaymentMethod,
    PaymentMethodSnapshot,
    PaymentRefund,
)
from app.domain.enums.payment_status import PaymentStatus
from app.domain.enums.refund_status import RefundStatus
from app.domain.exceptions import ValidationError
from app.domain.value_objects import Money
from app.mappers.base_mapper import BaseMapper
from app.models.payment import Payment as PaymentModel
from app.models.payment import PaymentMethod as PaymentMethodModel
from app.models.payment import PaymentRefund as PaymentRefundModel


@dataclass(slots=True)
class PaymentPersistenceData:
    """Registros ORM del agregado de pagos."""

    payment: PaymentModel
    refunds: list[PaymentRefundModel]


class PaymentMethodMapper(BaseMapper[PaymentMethod, PaymentMethodModel]):
    """Transformacion de metodos de pago."""

    def to_domain(
        self,
        model: PaymentMethodModel,
    ) -> PaymentMethod:
        return PaymentMethod(
            id=model.id,
            restaurant_id=model.restaurant_id,
            code=model.code,
            name=model.name,
            description=model.description,
            instructions=model.instructions,
            requires_reference=model.requires_reference,
            requires_receipt=model.requires_receipt,
            active=model.active,
            account_number=model.account_number,
            payment_key=model.payment_key,
            qr_reference=model.qr_reference,
        )

    def to_model(
        self,
        entity: PaymentMethod,
    ) -> PaymentMethodModel:
        model = PaymentMethodModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
        )

        return self.update_model(entity, model)

    def update_model(
        self,
        entity: PaymentMethod,
        model: PaymentMethodModel,
    ) -> PaymentMethodModel:
        if entity.id != model.id or entity.restaurant_id != model.restaurant_id:
            raise ValidationError("La identidad del metodo de pago no coincide.")

        model.code = entity.code
        model.name = entity.name
        model.description = entity.description
        model.instructions = entity.instructions
        model.requires_reference = entity.requires_reference
        model.requires_receipt = entity.requires_receipt
        model.active = entity.active
        model.account_number = entity.account_number
        model.payment_key = entity.payment_key
        model.qr_reference = entity.qr_reference

        return model


class PaymentRefundMapper(BaseMapper[PaymentRefund, PaymentRefundModel]):
    """Transformacion de devoluciones financieras."""

    def to_domain(
        self,
        model: PaymentRefundModel,
    ) -> PaymentRefund:
        if not isinstance(model.status, RefundStatus):
            raise ValidationError("Estado de devolucion invalido.")

        return PaymentRefund(
            id=model.id,
            restaurant_id=model.restaurant_id,
            payment_id=model.payment_id,
            authorized_by_user_id=model.authorized_by_user_id,
            amount=Money(model.amount),
            reason=model.reason,
            idempotency_key=model.idempotency_key,
            status=model.status,
            transaction_reference=model.transaction_reference,
            confirmed_at=model.confirmed_at,
        )

    def to_model(
        self,
        entity: PaymentRefund,
    ) -> PaymentRefundModel:
        model = PaymentRefundModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
            payment_id=entity.payment_id,
            authorized_by_user_id=entity.authorized_by_user_id,
            amount=entity.amount.amount,
            reason=entity.reason,
            idempotency_key=entity.idempotency_key,
            status=entity.status,
            transaction_reference=entity.transaction_reference,
            confirmed_at=entity.confirmed_at,
        )

        return model

    def update_model(
        self,
        entity: PaymentRefund,
        model: PaymentRefundModel,
    ) -> PaymentRefundModel:
        if (
            entity.id != model.id
            or entity.restaurant_id != model.restaurant_id
            or entity.payment_id != model.payment_id
            or entity.authorized_by_user_id != model.authorized_by_user_id
            or entity.idempotency_key != model.idempotency_key
        ):
            raise ValidationError("La identidad de la devolucion no coincide.")

        if entity.amount.amount != model.amount or entity.reason != model.reason:
            raise ValidationError(
                "No se pueden modificar los datos historicos de la devolucion."
            )

        if model.status != RefundStatus.PENDING and (
            entity.status != model.status
            or entity.transaction_reference != model.transaction_reference
            or entity.confirmed_at != model.confirmed_at
        ):
            raise ValidationError("No se puede modificar una devolucion finalizada.")

        model.status = entity.status
        model.transaction_reference = entity.transaction_reference
        model.confirmed_at = entity.confirmed_at

        return model


class PaymentMapper:
    """Transformacion del agregado completo de pagos."""

    def __init__(self) -> None:
        self._refund_mapper = PaymentRefundMapper()

    def to_domain(
        self,
        model: PaymentModel,
        *,
        refunds: Sequence[PaymentRefundModel],
    ) -> Payment:
        if model.currency != "COP":
            raise ValidationError("La moneda del pago no es compatible.")

        if not isinstance(model.status, PaymentStatus):
            raise ValidationError("Estado de pago invalido.")

        domain_refunds = [self._refund_mapper.to_domain(refund) for refund in refunds]

        return Payment(
            id=model.id,
            restaurant_id=model.restaurant_id,
            order_id=model.order_id,
            payment_method_id=model.payment_method_id,
            amount=Money(model.amount),
            idempotency_key=model.idempotency_key,
            status=model.status,
            received_amount=(
                Money(model.received_amount)
                if model.received_amount is not None
                else None
            ),
            change_amount=Money(model.change_amount),
            transaction_reference=model.transaction_reference,
            receipt_reference=model.receipt_reference,
            confirmed_by_user_id=model.confirmed_by_user_id,
            confirmed_at=model.confirmed_at,
            failure_reason=model.failure_reason,
            notes=model.notes,
            _refunds=domain_refunds,
            payment_method_snapshot=(
                PaymentMethodSnapshot(**model.payment_method_snapshot)
                if model.payment_method_snapshot is not None
                else None
            ),
        )

    def to_model(
        self,
        entity: Payment,
    ) -> PaymentPersistenceData:
        model = PaymentModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
            order_id=entity.order_id,
            payment_method_id=entity.payment_method_id,
            amount=entity.amount.amount,
            currency=entity.amount.currency,
            idempotency_key=entity.idempotency_key,
            status=entity.status,
            received_amount=(
                entity.received_amount.amount
                if entity.received_amount is not None
                else None
            ),
            change_amount=entity.change_amount.amount,
            transaction_reference=entity.transaction_reference,
            receipt_reference=entity.receipt_reference,
            confirmed_by_user_id=entity.confirmed_by_user_id,
            confirmed_at=entity.confirmed_at,
            failure_reason=entity.failure_reason,
            notes=entity.notes,
            payment_method_snapshot=(
                asdict(entity.payment_method_snapshot)
                if entity.payment_method_snapshot is not None
                else None
            ),
        )

        return PaymentPersistenceData(
            payment=model,
            refunds=[self._refund_mapper.to_model(refund) for refund in entity.refunds],
        )

    def update_model(
        self,
        entity: Payment,
        model: PaymentModel,
    ) -> PaymentModel:
        if (
            entity.id != model.id
            or entity.restaurant_id != model.restaurant_id
            or entity.order_id != model.order_id
            or entity.payment_method_id != model.payment_method_id
            or entity.idempotency_key != model.idempotency_key
        ):
            raise ValidationError("La identidad del pago no coincide.")

        if (
            entity.amount.amount != model.amount
            or entity.amount.currency != model.currency
        ):
            raise ValidationError("No se puede modificar el importe original.")

        snapshot = (
            asdict(entity.payment_method_snapshot)
            if entity.payment_method_snapshot is not None
            else None
        )

        if snapshot != model.payment_method_snapshot:
            raise ValidationError(
                "No se pueden modificar las condiciones originales del pago."
            )

        received_amount = (
            entity.received_amount.amount
            if entity.received_amount is not None
            else None
        )

        if model.status != PaymentStatus.PENDING and (
            received_amount != model.received_amount
            or entity.change_amount.amount != model.change_amount
            or entity.transaction_reference != model.transaction_reference
            or entity.receipt_reference != model.receipt_reference
            or entity.confirmed_by_user_id != model.confirmed_by_user_id
            or entity.confirmed_at != model.confirmed_at
            or entity.failure_reason != model.failure_reason
        ):
            raise ValidationError(
                "No se pueden modificar los datos financieros finalizados."
            )

        allowed = {
            PaymentStatus.PENDING: {
                PaymentStatus.PENDING,
                PaymentStatus.CONFIRMED,
                PaymentStatus.FAILED,
            },
            PaymentStatus.CONFIRMED: {
                PaymentStatus.CONFIRMED,
                PaymentStatus.PARTIALLY_REFUNDED,
                PaymentStatus.REFUNDED,
            },
            PaymentStatus.PARTIALLY_REFUNDED: {
                PaymentStatus.PARTIALLY_REFUNDED,
                PaymentStatus.REFUNDED,
            },
            PaymentStatus.REFUNDED: {
                PaymentStatus.REFUNDED,
            },
            PaymentStatus.FAILED: {
                PaymentStatus.FAILED,
            },
        }

        if entity.status not in allowed[model.status]:
            raise ValidationError("Actualizacion de estado de pago invalida.")

        model.status = entity.status
        model.received_amount = received_amount
        model.change_amount = entity.change_amount.amount
        model.transaction_reference = entity.transaction_reference
        model.receipt_reference = entity.receipt_reference
        model.confirmed_by_user_id = entity.confirmed_by_user_id
        model.confirmed_at = entity.confirmed_at
        model.failure_reason = entity.failure_reason
        model.notes = entity.notes

        return model
